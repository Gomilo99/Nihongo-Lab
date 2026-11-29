"""Descarga ordenada y reutilización de los modelos offline de Nihongo Lab.

El modelo MarianMT no se incluye en los ejecutables (son cientos de MB). En su
lugar, el paquete lleva un manifiesto con la revisión exacta y la lista de
archivos; en el primer arranque de la build completa se descargan en orden, a
una carpeta escribible, con reintentos, ficheros temporales y un marcador de
integridad. Si no hay red, la aplicación sigue funcionando con los datos
locales y la caché de traducciones ya existente.

La versión cliente no descarga nada: ``en_modo_cliente()`` corta cualquier
intento antes de abrir una conexión.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.request
from pathlib import Path
from typing import Callable, Any

from app.entorno import (
    directorio_modelos,
    en_modo_cliente,
    ruta_manifiesto_modelos,
)

ID_MARIAN = "marian-en-es"
REVISION_MARIAN = "5bc4493d463cf000c1f0b50f8d56886a392ed4ab"
REPOSITORIO_MARIAN = "Helsinki-NLP/opus-mt-en-es"
ARCHIVOS_MARIAN = (
    "config.json",
    "generation_config.json",
    "pytorch_model.bin",
    "source.spm",
    "target.spm",
    "tokenizer_config.json",
    "vocab.json",
)

MANIFEST: dict[str, Any] = {
    "version": 1,
    "modelos": [
        {
            "id": ID_MARIAN,
            "tipo": "marian",
            "repositorio": REPOSITORIO_MARIAN,
            "revision": REVISION_MARIAN,
            "archivos": list(ARCHIVOS_MARIAN),
            "licencia": "apache-2.0",
            "tamano_aprox_mb": 300,
        }
    ],
}

Progreso = Callable[[str, int, int, str], None]
_INTENTO = "ultimo_intento.json"
_ESTADO = "estado.json"


# ── Manifiesto ────────────────────────────────────────────────────────────
def cargar_manifiesto() -> dict[str, Any]:
    """Usa el manifiesto empaquetado si existe; si no, el de esta versión."""
    ruta = ruta_manifiesto_modelos()
    if ruta.is_file():
        try:
            datos = json.loads(ruta.read_text(encoding="utf-8"))
            if isinstance(datos, dict) and datos.get("modelos"):
                return datos
        except (OSError, ValueError):
            pass
    return MANIFEST


def modelo_por_id(identificador: str) -> dict[str, Any] | None:
    for modelo in cargar_manifiesto().get("modelos", []):
        if modelo.get("id") == identificador:
            return modelo
    return None


# ── Estado local ──────────────────────────────────────────────────────────
def directorio_modelo(identificador: str = ID_MARIAN) -> Path:
    return directorio_modelos() / identificador


def _leer_estado(ruta: Path) -> dict[str, Any] | None:
    archivo = ruta / _ESTADO
    try:
        datos = json.loads(archivo.read_text(encoding="utf-8"))
        return datos if isinstance(datos, dict) else None
    except (OSError, ValueError):
        return None


def _sha256(ruta: Path) -> str:
    digest = hashlib.sha256()
    with open(ruta, "rb") as archivo:
        for bloque in iter(lambda: archivo.read(1024 * 1024), b""):
            digest.update(bloque)
    return digest.hexdigest()


def _rutas_cache_hf() -> list[Path]:
    """Posibles raíces de la caché de Hugging Face (transformers ya la usa)."""
    candidatos: list[Path] = []
    for variable in (
        "HF_HUB_CACHE",
        "HF_HOME",
        "HUGGINGFACE_HUB_CACHE",
        "TRANSFORMERS_CACHE",
    ):
        valor = os.environ.get(variable)
        if valor:
            candidatos.extend([Path(valor), Path(valor) / "hub"])
    candidatos.append(Path.home() / ".cache" / "huggingface" / "hub")
    vistos: list[Path] = []
    for candidato in candidatos:
        try:
            resuelto = candidato.resolve()
        except OSError:
            continue
        if resuelto not in vistos:
            vistos.append(resuelto)
    return vistos


def _snapshot_hf(modelo: dict[str, Any]) -> Path | None:
    """Busca un snapshot de Hugging Face que contenga todos los archivos del manifiesto."""
    repositorio = str(modelo.get("repositorio", "")).replace("/", "--")
    prefijo = f"models--{repositorio}"
    revision = str(modelo.get("revision", ""))
    for base in _rutas_cache_hf():
        raiz = base / prefijo / "snapshots"
        if not raiz.is_dir():
            continue
        preferidas: list[Path] = []
        if revision and (raiz / revision).is_dir():
            preferidas.append(raiz / revision)
        preferidas.extend(
            ruta for ruta in sorted(raiz.iterdir()) if ruta.is_dir() and ruta not in preferidas
        )
        for snapshot in preferidas:
            if all(
                (snapshot / nombre).is_file()
                and (snapshot / nombre).stat().st_size > 0
                for nombre in modelo.get("archivos", [])
            ):
                return snapshot
    return None


def adoptar_cache_hf(modelo: dict[str, Any]) -> tuple[bool, str]:
    """Reaprovecha el modelo ya descargado por Hugging Face sin copiar 300 MB."""
    if en_modo_cliente():
        return False, "La versión cliente no usa modelos."
    snapshot = _snapshot_hf(modelo)
    if snapshot is None:
        return False, "No hay una copia completa en la caché de Hugging Face."

    ruta = directorio_modelo(str(modelo.get("id", ID_MARIAN)))
    marcador: dict[str, Any] = {
        "id": modelo.get("id", ID_MARIAN),
        "revision": modelo.get("revision"),
        "origen": "hf_cache",
        "ruta": str(snapshot),
        "archivos": {},
    }
    for nombre in modelo.get("archivos", []):
        archivo = snapshot / nombre
        marcador["archivos"][nombre] = {
            "bytes": archivo.stat().st_size,
            "sha256": _sha256(archivo),
        }
    try:
        ruta.mkdir(parents=True, exist_ok=True)
        temporal = ruta / (_ESTADO + ".tmp")
        temporal.write_text(
            json.dumps(marcador, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporal.replace(ruta / _ESTADO)
    except OSError as exc:
        return False, f"No se pudo registrar la caché local: {exc}"
    return True, f"Modelo adoptado desde {snapshot}"


def esta_listo(modelo: dict[str, Any], verificar: bool = False) -> bool:
    """Comprueba que todos los archivos están y concuerdan con el marcador."""
    ruta = directorio_modelo(str(modelo.get("id", ID_MARIAN)))
    estado = _leer_estado(ruta)
    if not estado or estado.get("revision") != modelo.get("revision"):
        return False
    # Un modelo adoptado se lee desde la caché de Hugging Face, no desde `ruta`.
    base = ruta
    if estado.get("origen") == "hf_cache" and estado.get("ruta"):
        externa = Path(estado["ruta"])
        if externa.is_dir():
            base = externa
    registrar = estado.get("archivos") or {}
    for nombre in modelo.get("archivos", []):
        archivo = base / nombre
        if not archivo.is_file() or archivo.stat().st_size == 0:
            return False
        if verificar:
            datos = registrar.get(nombre) or {}
            if datos.get("bytes") not in (None, archivo.stat().st_size):
                return False
            if datos.get("sha256") and datos["sha256"] != _sha256(archivo):
                return False
    return True


def ruta_local_modelo(identificador: str = ID_MARIAN) -> str | None:
    """Devuelve la ruta del modelo local (propia o caché HF), o ``None``."""
    modelo = modelo_por_id(identificador)
    if modelo is None:
        return None
    if not esta_listo(modelo):
        adoptar_cache_hf(modelo)  # p. ej. transformers ya lo descargó antes
        if not esta_listo(modelo):
            return None
    estado = _leer_estado(directorio_modelo(identificador))
    if estado and estado.get("origen") == "hf_cache" and estado.get("ruta"):
        externa = Path(estado["ruta"])
        if externa.is_dir():
            return str(externa)
    return str(directorio_modelo(identificador))


def hay_pendientes() -> bool:
    """True si falta algún modelo de la build completa."""
    if en_modo_cliente():
        return False
    for modelo in cargar_manifiesto().get("modelos", []):
        if not esta_listo(modelo):
            adoptar_cache_hf(modelo)  # la app ya pudo descargarlo vía transformers
        if not esta_listo(modelo):
            return True
    return False


def registrar_intento() -> None:
    """Anota cuándo se intentó preparar los modelos (evita reintentos molestos)."""
    archivo = directorio_modelos() / _INTENTO
    temporal = archivo.with_suffix(".tmp")
    try:
        temporal.write_text(
            json.dumps({"timestamp": time.time()}), encoding="utf-8"
        )
        temporal.replace(archivo)
    except OSError:
        pass


def debe_intentar(horas: int = 24) -> bool:
    """Solo reintenta automáticamente pasado un tiempo si la descarga falló."""
    try:
        datos = json.loads(
            (directorio_modelos() / _INTENTO).read_text(encoding="utf-8")
        )
        ultimo = float(datos.get("timestamp", 0))
    except (OSError, ValueError, TypeError):
        return True
    return (time.time() - ultimo) >= horas * 3600


# ── Descarga ──────────────────────────────────────────────────────────────
def _url(modelo: dict[str, Any], archivo: str) -> str:
    return (
        f"https://huggingface.co/{modelo['repositorio']}/resolve/"
        f"{modelo['revision']}/{archivo}?download=true"
    )


def _descargar_archivo(
    modelo: dict[str, Any],
    archivo: str,
    ruta: Path,
    progreso: Progreso | None,
    reintentos: int,
    timeout: int,
) -> tuple[bool, str, dict[str, Any]]:
    identificador = str(modelo["id"])
    ultimo_error = ""
    for intento in range(1, reintentos + 1):
        temporal = ruta.with_name(archivo + ".part")
        try:
            peticion = urllib.request.Request(
                _url(modelo, archivo),
                headers={"User-Agent": "NihongoLab/1.0 (+modelos offline)"},
            )
            descargado = 0
            total = 0
            digest = hashlib.sha256()
            with urllib.request.urlopen(peticion, timeout=timeout) as respuesta:
                cabecera = respuesta.headers.get("Content-Length")
                total = int(cabecera) if cabecera and cabecera.isdigit() else 0
                with open(temporal, "wb") as salida:
                    while True:
                        bloque = respuesta.read(1024 * 1024)
                        if not bloque:
                            break
                        salida.write(bloque)
                        digest.update(bloque)
                        descargado += len(bloque)
                        if progreso:
                            progreso(
                                identificador, descargado, total,
                                f"{archivo} ({intento}/{reintentos})",
                            )
            if total and descargado != total:
                raise OSError(
                    f"descarga incompleta: {descargado} de {total} bytes"
                )
            os.replace(temporal, ruta / archivo)
            return True, "", {
                "bytes": descargado,
                "sha256": digest.hexdigest(),
            }
        except (OSError, ValueError) as exc:
            ultimo_error = f"{archivo}: {exc}"
            try:
                temporal.unlink(missing_ok=True)
            except OSError:
                pass
            if intento < reintentos:
                time.sleep(min(2 ** (intento - 1), 8))
    return False, ultimo_error, {}


def descargar_modelo(
    modelo: dict[str, Any],
    progreso: Progreso | None = None,
    permitir_red: bool = True,
    reintentos: int = 3,
    timeout: int = 30,
) -> tuple[bool, str]:
    """Descarga un modelo y escribe su marcador solo si todo salió bien."""
    identificador = str(modelo.get("id", ID_MARIAN))
    if en_modo_cliente():
        return False, "No disponible en la versión cliente (solo datos locales)."
    if esta_listo(modelo):
        return True, "Ya estaba descargado."
    adoptado, _ = adoptar_cache_hf(modelo)
    if adoptado and esta_listo(modelo, verificar=True):
        return True, "Ya estaba en la caché de Hugging Face (reutilizado)."
    if not permitir_red:
        return False, "Sin conexión: el modelo se descargará cuando haya red."

    ruta = directorio_modelo(identificador)
    try:
        ruta.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return False, f"No se pudo crear {ruta}: {exc}"

    marcador: dict[str, Any] = {
        "id": identificador,
        "revision": modelo.get("revision"),
        "archivos": {},
    }
    for archivo in modelo.get("archivos", []):
        ok, error, datos = _descargar_archivo(
            modelo, archivo, ruta, progreso, reintentos, timeout
        )
        if not ok:
            return False, error
        marcador["archivos"][archivo] = datos

    temporal = ruta / (_ESTADO + ".tmp")
    try:
        temporal.write_text(
            json.dumps(marcador, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporal.replace(ruta / _ESTADO)
    except OSError as exc:
        return False, f"No se pudo guardar el marcador: {exc}"
    return True, "Modelo listo."


def preparar_modelos(
    progreso: Progreso | None = None,
    permitir_red: bool = True,
) -> list[dict[str, Any]]:
    """Prepara todos los modelos del manifiesto, uno a uno y sin bloquear más de lo necesario."""
    registrar_intento()
    informe: list[dict[str, Any]] = []
    for modelo in cargar_manifiesto().get("modelos", []):
        ok, mensaje = descargar_modelo(
            modelo, progreso=progreso, permitir_red=permitir_red
        )
        informe.append(
            {"id": modelo.get("id"), "ok": ok, "mensaje": mensaje}
        )
    return informe

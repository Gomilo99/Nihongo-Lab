"""Utilidades de entorno para ejecutar la aplicación suelta o empaquetada.

Resuelve tres cosas que cambian entre desarrollo y un ejecutable generado por
PyInstaller o Nuitka:

* Dónde están los recursos *de solo lectura* que van dentro del paquete
  (esquema SQL, SVG de los controles, base de datos semilla, manifiesto de
  modelos).
* Dónde guardar los datos *escribibles* del usuario (base SQLite, ajustes y
  modelos descargados). Se prefiere una carpeta portable junto al ejecutable y,
  si esa ubicación no admite escritura, se recurre a ``%APPDATA%\\NihongoLab``.
* Si esta build es la versión cliente (sin red, sin Ollama y sin traducción).

Los empaquetadores escriben un marcador ``empaquetado.flag`` junto a los
recursos. Ese marcador es la forma fiable de detectar Nuitka, que no define
``sys.frozen`` como hace PyInstaller.
"""

from __future__ import annotations

import builtins
import os
import sys
from pathlib import Path

_DIRECCION_DATOS: Path | None = None
_MARCA_EMPAQUETADO = "empaquetado.flag"


def _es_nuitka() -> bool:
    """True si el intérprete es un binario compilado con Nuitka."""
    return bool(getattr(builtins, "__nuitka__", False)) or "__nuitka__" in globals()


def _candidatos_recursos() -> tuple[Path, ...]:
    """Directorios donde pueden estar los recursos de solo lectura."""
    candidatos: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidatos.append(Path(meipass))
    try:
        candidatos.append(Path(sys.executable).resolve().parent)
    except (OSError, RuntimeError):
        pass
    return tuple(dict.fromkeys(candidatos))


def es_frozen() -> bool:
    """True cuando el código corre dentro de un ejecutable empaquetado."""
    if getattr(sys, "frozen", False) or getattr(sys, "_MEIPASS", None):
        return True
    if _es_nuitka() or getattr(sys, "nihongo_frozen", False):
        return True
    return any(
        (candidato / _MARCA_EMPAQUETADO).is_file()
        for candidato in _candidatos_recursos()
    )


def directorio_recursos() -> Path:
    """Carpeta de solo lectura con los recursos empaquetados o del proyecto."""
    if es_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass and Path(meipass).is_dir():
            return Path(meipass)
        for candidato in _candidatos_recursos():
            if (candidato / _MARCA_EMPAQUETADO).is_file():
                return candidato
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _base_portable() -> Path:
    if es_frozen():
        return Path(sys.executable).resolve().parent
    return directorio_recursos()


def _es_escribible(carpeta: Path) -> bool:
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        prueba = carpeta / ".nihongo_escritura"
        prueba.write_text("", encoding="utf-8")
        prueba.unlink()
        return True
    except OSError:
        return False


def directorio_datos() -> Path:
    """Carpeta escribible para la base, los ajustes y los modelos (se calcula una vez)."""
    global _DIRECCION_DATOS
    if _DIRECCION_DATOS is not None:
        return _DIRECCION_DATOS

    forzado = os.environ.get("NIHONGO_DATOS")
    if forzado:
        _DIRECCION_DATOS = Path(forzado)
        _DIRECCION_DATOS.mkdir(parents=True, exist_ok=True)
        return _DIRECCION_DATOS

    portable = _base_portable()
    if _es_escribible(portable):
        _DIRECCION_DATOS = portable
        return _DIRECCION_DATOS

    respaldo = Path(os.environ.get("APPDATA", Path.home())) / "NihongoLab"
    respaldo.mkdir(parents=True, exist_ok=True)
    _DIRECCION_DATOS = respaldo
    return _DIRECCION_DATOS


def directorio_modelos() -> Path:
    """Carpeta escribible donde se guardan los modelos offline (primera carga)."""
    forzado = os.environ.get("NIHONGO_MODELOS")
    ruta = Path(forzado) if forzado else directorio_datos() / "modelos"
    ruta.mkdir(parents=True, exist_ok=True)
    return ruta


def ruta_manifiesto_modelos() -> Path:
    """Manifiesto de modelos incluido en el paquete (si el build lo trae)."""
    return directorio_recursos() / "modelos_manifest.json"


def ruta_logo() -> Path:
    """Logotipo de la app, tanto en el proyecto como en los builds.

    Los empaquetadores copian ``art/Logo_日本語.png`` dentro de la carpeta de
    recursos; en desarrollo esa misma ruta existe en la raíz del proyecto.
    """
    nombre = "Logo_日本語.png"
    base = directorio_recursos()
    candidatos = (base / "art" / nombre, base / nombre)
    for candidato in candidatos:
        if candidato.is_file():
            return candidato
    return candidatos[0]


def ruta_avisos() -> Path:
    """Avisos de licencias de terceros incluidos en el paquete."""
    return directorio_recursos() / "THIRD_PARTY_NOTICES.md"


def en_modo_cliente() -> bool:
    """True si esta build es la versión cliente (sin red ni Ollama)."""
    valor = os.environ.get("NIHONGO_CLIENTE", "").strip().lower()
    if valor in {"1", "true", "si", "sí", "yes"}:
        return True
    return (directorio_recursos() / "modo_cliente.flag").exists()

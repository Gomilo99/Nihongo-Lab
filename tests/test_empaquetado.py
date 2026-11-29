"""Pruebas del empaquetado: semilla, argumentos de build y detección de entorno."""

from __future__ import annotations

import gzip
import json
import sqlite3
import sys
from pathlib import Path

import pytest

from app import entorno
from app.services import modelos_offline
from scripts import construir_exe, verificar_paquete

RAIZ = Path(__file__).resolve().parent.parent


def _base_minima(ruta: Path) -> None:
    esquema = (RAIZ / "app" / "data" / "esquema.sql").read_text(encoding="utf-8")
    conn = sqlite3.connect(ruta)
    conn.executescript(esquema)
    conn.commit()
    conn.close()


def _recursos() -> dict[str, Path]:
    return {
        "marca": RAIZ / "build" / "empaquetado.flag",
        "cliente": RAIZ / "build" / "modo_cliente.flag",
        "modelos": RAIZ / "build" / "modelos_manifest.json",
    }


def test_preparar_semilla_comprime_base(tmp_path):
    base = tmp_path / "origen.db"
    destino = tmp_path / "semilla.db.gz"
    _base_minima(base)

    semilla = construir_exe.preparar_semilla(base, destino)

    assert semilla == destino
    with gzip.open(destino, "rb") as archivo:
        assert archivo.read() == base.read_bytes()


def test_argumentos_pyinstaller_incluyen_recursos_y_exclusiones(tmp_path):
    semilla = tmp_path / "nihongo_lab.db.gz"
    semilla.write_bytes(b"semilla")
    ctx = construir_exe.Contexto(perfil="desarrollo", backend="pyinstaller")
    argumentos = construir_exe.argumentos_pyinstaller(ctx, _recursos(), semilla)
    unidos = " ".join(argumentos)

    assert "--onedir" in argumentos
    assert "--windowed" in argumentos
    assert "--noupx" in argumentos  # mitigación de falsos positivos
    assert "nihongo_lab.db.gz" in unidos
    assert "empaquetado.flag" in unidos
    assert "modelos_manifest.json" in unidos
    assert "transformers" in argumentos
    assert "ajustes.json" not in unidos  # no filtrar la clave de la API


def test_argumentos_cliente_marcan_modo_sin_red(tmp_path):
    semilla = tmp_path / "nihongo_lab.db.gz"
    semilla.write_bytes(b"semilla")
    ctx = construir_exe.Contexto(perfil="cliente", backend="pyinstaller")
    argumentos = construir_exe.argumentos_pyinstaller(ctx, _recursos(), semilla)

    assert "modo_cliente.flag" in " ".join(argumentos)
    assert "requests" in argumentos
    assert "argostranslate" in argumentos


def test_argumentos_nuitka_usan_standalone_y_plugin_pyside6(tmp_path):
    semilla = tmp_path / "nihongo_lab.db.gz"
    semilla.write_bytes(b"semilla")
    ctx = construir_exe.Contexto(perfil="desarrollo", backend="nuitka")
    argumentos = construir_exe.argumentos_nuitka(ctx, _recursos(), semilla)

    assert "--mode=standalone" in argumentos
    assert "--enable-plugins=pyside6" in argumentos
    assert "--windows-console-mode=disable" in argumentos
    assert any(a.startswith("--nofollow-import-to=") for a in argumentos)
    assert any("nihongo_lab.db.gz=nihongo_lab.db.gz" in a for a in argumentos)
    assert all(not a.startswith("--include-data-file=") for a in argumentos)
    assert "--onefile" not in argumentos


def test_localizar_ejecutable_nuitka_prefiere_carpeta_dist(tmp_path, monkeypatch):
    nuitka = tmp_path / "dist" / "Nihongo Lab.dist" / "Nihongo Lab.exe"
    nuitka.parent.mkdir(parents=True)
    nuitka.write_bytes(b"nuitka")
    viejo = tmp_path / "dist" / "Nihongo Lab" / "Nihongo Lab.exe"
    viejo.parent.mkdir(parents=True)
    viejo.write_bytes(b"pyinstaller")
    monkeypatch.setattr(construir_exe, "RAIZ", tmp_path)

    ctx = construir_exe.Contexto(backend="nuitka")

    assert construir_exe.localizar_ejecutable(ctx) == nuitka


def test_manifiesto_registra_hash_y_notas_antivirus(tmp_path):
    semilla = tmp_path / "nihongo_lab.db.gz"
    semilla.write_bytes(b"semilla")
    ejecutable = tmp_path / "app.exe"
    ctx = construir_exe.Contexto(perfil="cliente", backend="pyinstaller", modo="onefile")

    ruta = construir_exe.escribir_manifiesto(ctx, ejecutable, semilla, False)
    datos = json.loads(ruta.read_text(encoding="utf-8"))

    assert datos["perfil"] == "cliente"
    assert datos["upx"] is False
    assert datos["firmado"] is False
    assert datos["semilla"]["sha256"] == construir_exe.hash_archivo(semilla)
    assert datos["notas_antivirus"]


def test_entorno_detecta_marca_de_paquete_nuitka(tmp_path, monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "Nihongo Lab.exe"))
    (tmp_path / "empaquetado.flag").write_text("", encoding="utf-8")

    assert entorno.es_frozen() is True
    assert entorno.directorio_recursos() == tmp_path

    (tmp_path / "modo_cliente.flag").write_text("", encoding="utf-8")
    assert entorno.en_modo_cliente() is True


def test_modelos_marcador_y_modo_cliente(tmp_path, monkeypatch):
    monkeypatch.setenv("NIHONGO_MODELOS", str(tmp_path / "modelos"))
    monkeypatch.setenv("NIHONGO_CLIENTE", "")
    modelo = {
        "id": "modelo-prueba",
        "revision": "abc123",
        "archivos": ["config.json"],
    }
    ruta = modelos_offline.directorio_modelo("modelo-prueba")
    ruta.mkdir(parents=True, exist_ok=True)
    (ruta / "config.json").write_text("{}", encoding="utf-8")
    (ruta / "estado.json").write_text(
        json.dumps({
            "id": "modelo-prueba",
            "revision": "abc123",
            "archivos": {"config.json": {
                "bytes": 2,
                "sha256": construir_exe.hash_archivo(ruta / "config.json"),
            }},
        }),
        encoding="utf-8",
    )

    assert modelos_offline.esta_listo(modelo, verificar=True) is True

    monkeypatch.setenv("NIHONGO_CLIENTE", "1")
    ok, mensaje = modelos_offline.descargar_modelo(modelo)
    assert ok is False
    assert "cliente" in mensaje
    assert modelos_offline.hay_pendientes() is False


def test_adopta_modelo_de_la_cache_de_huggingface(tmp_path, monkeypatch):
    monkeypatch.setenv("NIHONGO_MODELOS", str(tmp_path / "modelos"))
    monkeypatch.setenv("NIHONGO_CLIENTE", "")
    monkeypatch.setenv("HF_HOME", str(tmp_path / "hf"))
    modelo = modelos_offline.modelo_por_id(modelos_offline.ID_MARIAN)
    snapshot = (
        tmp_path / "hf" / "hub" / "models--Helsinki-NLP--opus-mt-en-es"
        / "snapshots" / modelo["revision"]
    )
    snapshot.mkdir(parents=True)
    for nombre in modelo["archivos"]:
        (snapshot / nombre).write_bytes(b"contenido de prueba")

    adoptado, _ = modelos_offline.adoptar_cache_hf(modelo)

    assert adoptado is True
    assert modelos_offline.esta_listo(modelo, verificar=True) is True
    assert modelos_offline.ruta_local_modelo() == str(snapshot)
    assert modelos_offline.hay_pendientes() is False


def test_parsear_informe_acepta_salida_del_ejecutable():
    salida = "aviso\n" + json.dumps({"ok": True, "frozen": True})
    assert verificar_paquete.parsear_informe(salida)["frozen"] is True
    assert verificar_paquete.parsear_informe("sin json") is None

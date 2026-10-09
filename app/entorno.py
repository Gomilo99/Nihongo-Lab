"""Utilidades de entorno para ejecutar la aplicación suelta o empaquetada.

Resuelve dos cosas que cambian entre desarrollo y un ``.exe`` de PyInstaller:

* Dónde están los recursos *de solo lectura* que van dentro del ejecutable
  (esquema SQL, SVG de los controles, base de datos semilla).
* Dónde guardar los datos *escribibles* del usuario (base SQLite y ajustes).
  Se prefiere una carpeta portable junto al ejecutable y, si esa ubicación no
  admite escritura, se recurre a ``%APPDATA%\\NihongoLab``.

También expone ``en_modo_cliente()``, que activa la versión sin red (sin Ollama
ni traducción automática) para la build empaquetada como cliente.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

_DIRECCION_DATOS: Path | None = None


def es_frozen() -> bool:
    """True cuando el código corre dentro de un ejecutable de PyInstaller."""
    return bool(getattr(sys, "frozen", False))


def directorio_recursos() -> Path:
    """Carpeta de solo lectura con los recursos empaquetados o del proyecto."""
    if es_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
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
    """Carpeta escribible para la base y los ajustes (se calcula una vez)."""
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


def en_modo_cliente() -> bool:
    """True si esta build es la versión cliente (sin red ni Ollama)."""
    valor = os.environ.get("NIHONGO_CLIENTE", "").strip().lower()
    if valor in {"1", "true", "si", "sí", "yes"}:
        return True
    return (directorio_recursos() / "modo_cliente.flag").exists()

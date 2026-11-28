"""Ajustes de la aplicación persistidos en un JSON pequeño y legible.

Se guardan junto a los datos del usuario (véase ``app.entorno``), de modo que
los cambios de tema o de traducción sobreviven al cierre y se conservan al
compartir una carpeta o build portable.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.entorno import directorio_datos

_POR_DEFECTO: dict = {
    "tema": "auto",
    "traduccion_masiva": False,
    "deepl_api_key": "",
    "modelos_autodescarga": True,
}


def ruta_ajustes() -> Path:
    return directorio_datos() / "ajustes.json"


def cargar_ajustes() -> dict:
    """Devuelve los ajustes actuales combinados con los valores por defecto."""
    datos = dict(_POR_DEFECTO)
    try:
        with open(ruta_ajustes(), "r", encoding="utf-8") as archivo:
            guardados = json.load(archivo)
        if isinstance(guardados, dict):
            datos.update(guardados)
    except (OSError, ValueError):
        pass
    return datos


def leer_ajuste(clave: str, por_defecto=None):
    return cargar_ajustes().get(clave, por_defecto)


def escribir_ajuste(clave: str, valor) -> None:
    """Actualiza una clave y la persiste de forma atómica; nunca lanza."""
    datos = cargar_ajustes()
    datos[clave] = valor
    ruta = ruta_ajustes()
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        temporal = ruta.with_suffix(".json.tmp")
        temporal.write_text(
            json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporal.replace(ruta)
    except OSError:
        pass

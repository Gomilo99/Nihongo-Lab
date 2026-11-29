"""Versión, autoría y enlaces oficiales de Nihongo Lab.

Un único sitio para los datos que aparecen en la ventana, el diálogo «Acerca
de», el informe ``--verificar`` y el manifiesto de cada build. Los ejecutables
incluyen un ``build_info.json`` generado por ``scripts/construir_exe.py`` con la
fecha y el commit; en desarrollo se usa el valor por defecto de abajo.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.entorno import directorio_recursos, en_modo_cliente

VERSION = "1.2.0"
NOMBRE = "Nihongo Lab"
AUTOR = "Jesús Hernández (Gomilo99)"
LICENCIA = "MIT"
REPOSITORIO = "https://github.com/Gomilo99/Nihongo-Lab"
ISSUES = f"{REPOSITORIO}/issues"
DOCUMENTACION = f"{REPOSITORIO}/blob/main/docs"
ARCHIVO_BUILD_INFO = "build_info.json"


def perfil() -> str:
    """Perfil de la build: ``cliente`` o ``desarrollo`` (build completa)."""
    return "cliente" if en_modo_cliente() else "desarrollo"


def nombre_perfil() -> str:
    return "versión cliente" if perfil() == "cliente" else "versión completa"


def ruta_build_info() -> Path:
    return directorio_recursos() / ARCHIVO_BUILD_INFO


def build_info() -> dict:
    """Datos de compilación; diccionario vacío si se ejecuta desde fuentes."""
    try:
        datos = json.loads(ruta_build_info().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return datos if isinstance(datos, dict) else {}


def etiqueta_version() -> str:
    """Texto corto para la barra lateral y el diálogo «Acerca de»."""
    fecha = str(build_info().get("generado_en", ""))[:10]
    partes = [f"v{VERSION}", nombre_perfil()]
    if fecha:
        partes.append(f"compilada el {fecha}")
    return " · ".join(partes)


def titulo_ventana() -> str:
    sufijo = " (cliente)" if perfil() == "cliente" else ""
    return f"{NOMBRE} v{VERSION}{sufijo}"

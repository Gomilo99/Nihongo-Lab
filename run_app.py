"""Punto de entrada para desarrollo, empaquetado y comprobación del paquete.

Uso en desarrollo:

    python run_app.py

Comprobación automática de un ejecutable ya empaquetado (sin abrir la GUI):

    Nihongo Lab.exe --verificar

El modo ``--verificar`` imprime un informe JSON y no importa la interfaz hasta
que comprueba explícitamente que PySide6 está disponible. Así se pueden detectar
dependencias faltantes en una máquina limpia antes de distribuir el build.
"""

from __future__ import annotations

import json
import platform
import sys
from pathlib import Path


def verificar() -> int:
    """Comprueba recursos, base de datos y dependencias; devuelve un código de salida."""
    from app.data.db import get_connection, get_db_path, init_db
    from app.entorno import (
        directorio_datos,
        directorio_recursos,
        en_modo_cliente,
        es_frozen,
        ruta_avisos,
        ruta_logo,
        ruta_manifiesto_modelos,
    )
    from app import version

    errores: list[str] = []
    recursos = directorio_recursos()
    datos = directorio_datos()
    base = get_db_path()
    base_existia = base.is_file() and base.stat().st_size > 0

    informe: dict = {
        "ok": False,
        "frozen": es_frozen(),
        "cliente": en_modo_cliente(),
        "version": version.VERSION,
        "perfil": version.perfil(),
        "python": platform.python_version(),
        "plataforma": platform.platform(),
        "ejecutable": sys.executable,
        "recursos": str(recursos),
        "datos": str(datos),
        "semilla_restaurada": False,
        "base_presente": False,
        "tablas": 0,
        "filas_word": 0,
        "errores": errores,
    }

    for nombre, ruta in (
        ("esquema.sql", recursos / "app" / "data" / "esquema.sql"),
        ("assets", recursos / "app" / "ui" / "assets"),
        ("logo", ruta_logo()),
        ("avisos", ruta_avisos()),
        ("build_info", version.ruta_build_info()),
        ("semilla comprimida", recursos / "nihongo_lab.db.gz"),
        ("manifiesto de modelos", ruta_manifiesto_modelos()),
    ):
        informe[nombre.replace(" ", "_").replace(".", "_")] = ruta.exists()

    try:
        init_db()
        conn = get_connection()
        informe["base_presente"] = base.is_file() and base.stat().st_size > 0
        informe["semilla_restaurada"] = (
            not base_existia and informe["base_presente"] and informe["semilla_comprimida"]
        )
        informe["tablas"] = conn.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table'"
        ).fetchone()[0]
        informe["filas_word"] = conn.execute(
            "SELECT COUNT(*) FROM word"
        ).fetchone()[0]
        conn.close()
        if not informe["base_presente"]:
            errores.append("no se creó nihongo_lab.db")
        if informe["tablas"] < 5:
            errores.append(f"esquema incompleto ({informe['tablas']} tablas)")
    except Exception as exc:
        errores.append(f"base de datos: {exc}")

    try:
        from PySide6 import QtCore, QtWidgets  # noqa: F401

        informe["pyside6"] = QtCore.__version__
    except Exception as exc:
        informe["pyside6"] = None
        errores.append(f"PySide6: {exc}")

    informe["ok"] = not errores
    texto = json.dumps(informe, ensure_ascii=False)
    # En builds sin consola sys.stdout es None: el informe se deja en un archivo.
    try:
        (datos / "verificacion.json").write_text(texto, encoding="utf-8")
    except OSError:
        pass
    if sys.stdout is not None:
        print(texto)
    return 0 if informe["ok"] else 1


if __name__ == "__main__":
    if "--verificar" in sys.argv[1:]:
        raise SystemExit(verificar())
    from app.main import main

    main()

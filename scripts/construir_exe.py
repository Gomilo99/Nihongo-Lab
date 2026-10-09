"""Empaqueta Nihongo Lab en un único ``.exe`` con PyInstaller.

El ejecutable resultante es portable: incluye el código, los recursos de la
interfaz, el esquema SQL y una copia comprimida de ``nihongo_lab.db``. En el
primer arranque esa base se restaura en la carpeta del ejecutable (o en
``%APPDATA%\\NihongoLab`` si la carpeta no admite escritura), de modo que los
cambios del usuario (tema, frases, listas...) persisten entre ejecuciones.

Ejemplos:

    python scripts\\construir_exe.py              # versión completa
    python scripts\\construir_exe.py --cliente    # versión cliente: sin red ni Ollama
    python scripts\\construir_exe.py --consola    # deja la consola visible (depuración)
    python scripts\\construir_exe.py --sin-db     # no incluye la base de datos

Salida: ``dist\\Nihongo Lab.exe`` o ``dist\\Nihongo Lab Cliente.exe``.
"""

from __future__ import annotations

import argparse
import gzip
import os
import shutil
import sqlite3
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SEP = ";"  # Separador de --add-data en Windows.

# Módulos que nunca se usan en tiempo de ejecución de la app.
EXCLUIR_COMUN = (
    "tkinter",
    "matplotlib",
    "IPython",
    "pytest",
    "sudachipy",
    "sudachidict_core",
    "sudachidict_full",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtQuick",
    "PySide6.QtQml",
    "PySide6.Qt3DCore",
    "PySide6.QtMultimedia",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "PySide6.QtDesigner",
)

# La versión cliente no lleva nada de red.
EXCLUIR_CLIENTE = EXCLUIR_COMUN + (
    "requests",
    "argostranslate",
    "deep_translator",
    "tqdm",
    "numpy",
)


def _comprobar_pyinstaller() -> None:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print(
            "Falta PyInstaller. Instálalo con:\n"
            "    python -m pip install -r requirements-build.txt"
        )
        raise SystemExit(1)


def preparar_semilla(origen: Path | None = None) -> Path | None:
    """Comprime la base indicada para empaquetarla como semilla restaurable.

    ``origen`` por defecto es ``nihongo_lab.db`` en la raíz del proyecto: la
    misma base que modificas desde ``python -m app.main`` o con los scripts de
    carga. Puedes pasar otra ruta con ``--db`` (por ejemplo, la base que dejó
    la versión completa en ``dist\\nihongo_lab.db``).
    """
    base = Path(origen) if origen is not None else (RAIZ / "nihongo_lab.db")
    if not base.exists() or base.stat().st_size == 0:
        print(f"Aviso: no se encontró la base {base}; se empaquetará sin base.")
        return None

    destino = RAIZ / "build_seed" / "nihongo_lab.db.gz"
    destino.parent.mkdir(parents=True, exist_ok=True)

    # Volcar el WAL para que el archivo .db esté completo antes de comprimirlo.
    try:
        conn = sqlite3.connect(str(base))
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.close()
    except sqlite3.Error:
        pass

    print(f"Comprimiendo base de datos ({base.stat().st_size / 1e6:.1f} MB)...")
    with open(base, "rb") as origen, gzip.open(destino, "wb", compresslevel=6) as salida:
        shutil.copyfileobj(origen, salida)
    print(f"Semilla lista ({destino.stat().st_size / 1e6:.1f} MB): {destino}")
    return destino


def construir(
    cliente: bool = False,
    consola: bool = False,
    sin_db: bool = False,
    db: Path | None = None,
) -> Path:
    _comprobar_pyinstaller()
    from PyInstaller.__main__ import run

    nombre = "Nihongo Lab Cliente" if cliente else "Nihongo Lab"
    mutar = RAIZ / "build"
    mutar.mkdir(parents=True, exist_ok=True)

    argumentos = [
        "--noconfirm",
        "--clean",
        "--onefile",
        "--name", nombre,
        "--paths", str(RAIZ),
        "--distpath", str(RAIZ / "dist"),
        "--workpath", str(mutar / "pyinstaller"),
        "--specpath", str(mutar),
        "--add-data", f"{RAIZ / 'app' / 'ui' / 'assets'}{SEP}app/ui/assets",
        "--add-data", f"{RAIZ / 'app' / 'data' / 'esquema.sql'}{SEP}app/data",
        "--hidden-import", "pykakasi",
        "--hidden-import", "jaconv",
    ]
    if not consola:
        argumentos.append("--windowed")

    if not sin_db:
        semilla = preparar_semilla(db)
        if semilla is not None:
            argumentos += ["--add-data", f"{semilla}{SEP}."]

    if cliente:
        marca = mutar / "modo_cliente.flag"
        marca.write_text("", encoding="utf-8")
        argumentos += ["--add-data", f"{marca}{SEP}."]

    excluidos = EXCLUIR_CLIENTE if cliente else EXCLUIR_COMUN
    for modulo in excluidos:
        argumentos += ["--exclude-module", modulo]

    argumentos.append(str(RAIZ / "run_app.py"))

    print("Ejecutando PyInstaller...")
    run(argumentos)

    salida = RAIZ / "dist" / f"{nombre}.exe"
    if salida.exists():
        print(f"\nListo: {salida} ({salida.stat().st_size / 1e6:.1f} MB)")
    else:
        print("\nPyInstaller terminó, pero no se encontró el ejecutable esperado.")
    return salida


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Empaqueta Nihongo Lab en un único ejecutable."
    )
    parser.add_argument(
        "--cliente", action="store_true",
        help="Versión cliente: sin Ollama, sin traducción y sin dependencias de red.",
    )
    parser.add_argument(
        "--consola", action="store_true",
        help="Mantiene la consola visible (útil para diagnosticar fallos).",
    )
    parser.add_argument(
        "--sin-db", action="store_true",
        help="No incluye la base de datos (el .exe se crea vacío).",
    )
    parser.add_argument(
        "--db", type=Path, default=None,
        help="Base de datos a empaquetar (por defecto: nihongo_lab.db de la raíz).",
    )
    args = parser.parse_args()
    construir(
        cliente=args.cliente,
        consola=args.consola,
        sin_db=args.sin_db,
        db=args.db,
    )


if __name__ == "__main__":
    main()

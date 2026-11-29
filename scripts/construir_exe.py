"""Empaqueta Nihongo Lab con PyInstaller o Nuitka (build desarrollo y cliente).

Dos perfiles, dos backends:

==================  =========================================================
Perfil ``desarrollo``   completa: Ollama/DeepL/MarianMT opcionales y descarga de
                        modelos en el primer arranque.
Perfil ``cliente``      solo datos locales: sin red, sin Ollama y sin modelos.
==================  =========================================================

El paquete incluye siempre código, recursos de la interfaz, esquema SQL, el
manifiesto de modelos y, salvo ``--sin-db``, una copia comprimida de
``nihongo_lab.db`` que se restaura en el primer arranque. El modelo MarianMT no
se empaqueta por defecto (cientos de MB): se descarga ordenadamente según el
manifiesto, salvo que se use ``--incluir-modelos``.

Por defecto se genera una carpeta (``--modo onedir``), no un archivo único:
evita la auto-extracción en %TEMP% que dispara muchos antivirus y hace que el
arranque sea mucho más rápido. ``--modo onefile`` sigue disponible si se
necesita un ejecutable portable.

Ejemplos:

    python scripts\\construir_exe.py                              # desarrollo
    python scripts\\construir_exe.py --cliente                    # cliente
    python scripts\\construir_exe.py --backend nuitka              # compilado C
    python scripts\\construir_exe.py --modo onefile --verificar    # portable + prueba
    python scripts\\construir_exe.py --dry-run --backend nuitka     # solo muestra el comando
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# El comando de empaquetado incluye la ruta del logo (日本語) y la consola de
# Windows usa cp1252 por defecto: sin esto el `print` del comando falla.
if sys.stdout is not None:
    try:
        if (getattr(sys.stdout, "encoding", "") or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

RAIZ = Path(__file__).resolve().parent.parent
SEP = ";" if os.name == "nt" else ":"
NOMBRES = {"desarrollo": "Nihongo Lab", "cliente": "Nihongo Lab Cliente"}

# Se importa desde scripts/ (raíz del proyecto en sys.path).
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))
from app.services.modelos_offline import MANIFEST as MANIFESTO_MODELOS  # noqa: E402
from app.version import VERSION  # noqa: E402

# Módulos que nunca se usan en tiempo de ejecución de la app.
EXCLUIR_COMUN = (
    "tkinter",
    "matplotlib",
    "IPython",
    "pytest",
    "sudachipy",
    "sudachidict_core",
    "sudachidict_full",
    "transformers",
    "torch",
    "huggingface_hub",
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

NOTAS_ANTIVIRUS = (
    "UPX desactivado por defecto (--upx para activarlo).",
    "Sin ofuscación ni carga de código remoto: solo módulos locales.",
    "Firma el ejecutable con un certificado (--firmar) para reducir avisos.",
    "Distribuye la carpeta onedir completada; no copies solo el .exe.",
)


@dataclass
class Contexto:
    perfil: str = "desarrollo"
    backend: str = "pyinstaller"
    modo: str = "onedir"
    consola: bool = False
    sin_db: bool = False
    db: Path | None = None
    incluir_modelos: bool = False
    upx: bool = False
    firmar: bool = False
    dry_run: bool = False
    verificar: bool = False

    @property
    def cliente(self) -> bool:
        return self.perfil == "cliente"

    @property
    def nombre(self) -> str:
        return NOMBRES[self.perfil]

    @property
    def exclusiones(self) -> tuple[str, ...]:
        return EXCLUIR_CLIENTE if self.cliente else EXCLUIR_COMUN

    @property
    def destino(self) -> Path:
        """Carpeta o archivo principal dentro de ``dist``."""
        sufijo = "" if self.modo == "onedir" else ".exe"
        return RAIZ / "dist" / f"{self.nombre}{sufijo}"



def localizar_ejecutable(ctx: Contexto) -> Path:
    """Busca el .exe generado (Nuitka nombra la carpeta de forma distinta)."""
    nombre_exe = f"{ctx.nombre}.exe"
    comun = [
        RAIZ / "dist" / nombre_exe,
        RAIZ / "dist" / "run_app.dist" / nombre_exe,
    ]
    if ctx.backend == "nuitka":
        # Nuitka deja el ejecutable en `<nombre>.dist`; el `<nombre>/` puede
        # ser de un build PyInstaller anterior con el mismo nombre.
        candidatos = [
            RAIZ / "dist" / f"{ctx.nombre}.dist" / nombre_exe,
            *comun,
            ctx.destino / nombre_exe,
        ]
    else:
        candidatos = [ctx.destino / nombre_exe, *comun]
    for candidato in candidatos:
        if candidato.is_file():
            return candidato
    if ctx.dry_run:
        return candidatos[0]
    return candidatos[0]


def hash_archivo(ruta: Path) -> str:
    digest = hashlib.sha256()
    with open(ruta, "rb") as archivo:
        for bloque in iter(lambda: archivo.read(1024 * 1024), b""):
            digest.update(bloque)
    return digest.hexdigest()


def _comprobar_backend(backend: str) -> None:
    modulo = "PyInstaller" if backend == "pyinstaller" else "nuitka"
    try:
        __import__(modulo)
    except ImportError:
        print(
            f"Falta {modulo} en el intérprete que ejecuta este script:\n"
            f"    {sys.executable}\n"
            f"Instálalo con ese mismo intérprete:\n"
            f'    "{sys.executable}" -m pip install -r requirements-build.txt\n'
            f"Si usas Nuitka, para instalar solo esa dependencia:\n"
            f'    "{sys.executable}" -m pip install nuitka\n'
            f"Nota: Nuitka también necesita un compilador C (MSVC en Windows)."
        )
        raise SystemExit(1)


def preparar_semilla(origen: Path | None = None, destino: Path | None = None) -> Path | None:
    """Comprime la base indicada para empaquetarla como semilla restaurable.

    ``origen`` por defecto es ``nihongo_lab.db`` en la raíz del proyecto; puede
    cambiarse con ``--db`` (por ejemplo, la base que dejó la build completa).
    """
    base = Path(origen) if origen is not None else (RAIZ / "nihongo_lab.db")
    if not base.exists() or base.stat().st_size == 0:
        print(f"Aviso: no se encontró la base {base}; se empaquetará sin base.")
        return None

    semilla = Path(destino) if destino is not None else (RAIZ / "build_seed" / "nihongo_lab.db.gz")
    semilla.parent.mkdir(parents=True, exist_ok=True)

    # Volcar el WAL para que el archivo .db esté completo antes de comprimirlo.
    try:
        conn = sqlite3.connect(str(base))
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.close()
    except sqlite3.Error:
        pass

    print(f"Comprimiendo base de datos ({base.stat().st_size / 1e6:.1f} MB)...")
    with open(base, "rb") as origen_fh, gzip.open(semilla, "wb", compresslevel=6) as salida:
        shutil.copyfileobj(origen_fh, salida)
    print(f"Semilla lista ({semilla.stat().st_size / 1e6:.1f} MB): {semilla}")
    return semilla


def preparar_recursos(ctx: Contexto) -> dict[str, Path]:
    """Genera los archivos de marcador y el manifiesto de modelos del paquete."""
    carpeta = RAIZ / "build"
    carpeta.mkdir(parents=True, exist_ok=True)
    recursos: dict[str, Path] = {}

    marca = carpeta / "empaquetado.flag"
    marca.write_text("", encoding="utf-8")
    recursos["marca"] = marca

    if ctx.cliente:
        cliente = carpeta / "modo_cliente.flag"
        cliente.write_text("", encoding="utf-8")
        recursos["cliente"] = cliente

    manifiesto_modelos = carpeta / "modelos_manifest.json"
    manifiesto_modelos.write_text(
        json.dumps(MANIFESTO_MODELOS, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    recursos["modelos"] = manifiesto_modelos

    # La app muestra estos datos en «Acerca de» y en el diagnóstico copiable.
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=RAIZ,
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        commit = "desconocido"
    build_info = carpeta / "build_info.json"
    build_info.write_text(
        json.dumps(
            {
                "version": VERSION,
                "perfil": ctx.perfil,
                "backend": ctx.backend,
                "generado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "commit": commit,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    recursos["build_info"] = build_info
    return recursos


def argumentos_pyinstaller(
    ctx: Contexto, recursos: dict[str, Path], semilla: Path | None
) -> list[str]:
    mutar = RAIZ / "build"
    argumentos = [
        "--noconfirm",
        "--clean",
        f"--{ctx.modo}",
        "--name", ctx.nombre,
        "--paths", str(RAIZ),
        "--distpath", str(RAIZ / "dist"),
        "--workpath", str(mutar / "pyinstaller"),
        "--specpath", str(mutar),
        "--add-data", f"{RAIZ / 'app' / 'ui' / 'assets'}{SEP}app/ui/assets",
        "--add-data", f"{RAIZ / 'art' / 'Logo_日本語.png'}{SEP}art",
        "--add-data", f"{RAIZ / 'app' / 'data' / 'esquema.sql'}{SEP}app/data",
        "--add-data", f"{RAIZ / 'THIRD_PARTY_NOTICES.md'}{SEP}.",
        "--add-data", f"{recursos['marca']}{SEP}.",
        "--add-data", f"{recursos.get('build_info', RAIZ / 'build' / 'build_info.json')}{SEP}.",
        "--add-data", f"{recursos['modelos']}{SEP}.",
        "--hidden-import", "pykakasi",
        "--hidden-import", "jaconv",
        "--hidden-import", "PySide6.QtCore",
        "--hidden-import", "PySide6.QtGui",
        "--hidden-import", "PySide6.QtWidgets",
    ]
    if ctx.upx is False:
        argumentos.append("--noupx")
    if not ctx.consola:
        argumentos.append("--windowed")
    if semilla is not None:
        argumentos += ["--add-data", f"{semilla}{SEP}."]
    if ctx.cliente:
        argumentos += ["--add-data", f"{recursos['cliente']}{SEP}."]
    if ctx.incluir_modelos:
        modelos = RAIZ / "build_seed" / "modelos"
        argumentos += ["--add-data", f"{modelos}{SEP}modelos"]
    for modulo in ctx.exclusiones:
        argumentos += ["--exclude-module", modulo]
    argumentos.append(str(RAIZ / "run_app.py"))
    return argumentos


def argumentos_nuitka(
    ctx: Contexto, recursos: dict[str, Path], semilla: Path | None
) -> list[str]:
    # Nuitka 4.x exige la forma --opcion=valor (no acepta valores separados).
    argumentos = [
        "--mode=standalone",
        "--assume-yes-for-downloads",
        "--enable-plugins=pyside6",
        f"--output-dir={RAIZ / 'dist'}",
        f"--output-filename={ctx.nombre}.exe",
        f"--output-folder-name={ctx.nombre}",
        f"--include-data-dir={RAIZ / 'app' / 'ui' / 'assets'}=app/ui/assets",
        f"--include-data-files={RAIZ / 'art' / 'Logo_日本語.png'}=art/Logo_日本語.png",
        f"--include-data-files={RAIZ / 'app' / 'data' / 'esquema.sql'}=app/data/esquema.sql",
        f"--include-data-files={RAIZ / 'THIRD_PARTY_NOTICES.md'}=THIRD_PARTY_NOTICES.md",
        f"--include-data-files={recursos['marca']}=empaquetado.flag",
        f"--include-data-files={recursos.get('build_info', RAIZ / 'build' / 'build_info.json')}=build_info.json",
        f"--include-data-files={recursos['modelos']}=modelos_manifest.json",
    ]
    if not ctx.consola:
        argumentos.append("--windows-console-mode=disable")
    if semilla is not None:
        argumentos.append(f"--include-data-files={semilla}=nihongo_lab.db.gz")
    if ctx.cliente:
        argumentos.append(f"--include-data-files={recursos['cliente']}=modo_cliente.flag")
    if ctx.incluir_modelos:
        modelos = RAIZ / "build_seed" / "modelos"
        argumentos.append(f"--include-data-dir={modelos}=modelos")
    for modulo in ctx.exclusiones:
        argumentos.append(f"--nofollow-import-to={modulo}")
    argumentos.append(str(RAIZ / "run_app.py"))
    return argumentos


def firmar_ejecutable(ctx: Contexto, ejecutable: Path) -> bool:
    """Firma con signtool si hay certificado configurado; nunca bloquea el build."""
    if not ctx.firmar:
        return False
    herramienta = os.environ.get("NIHONGO_SIGNTOOL", "signtool")
    sha1 = os.environ.get("NIHONGO_CERT_SHA1", "")
    if not sha1 or shutil.which(herramienta) is None:
        print(
            "Aviso: --firmar necesita NIHONGO_CERT_SHA1 y signtool en PATH; "
            "se entrega sin firmar."
        )
        return False
    comando = [
        herramienta, "sign", "/sha1", sha1,
        "/tr", "http://timestamp.digicert.com", "/td", "sha256",
        "/fd", "sha256", str(ejecutable),
    ]
    try:
        subprocess.run(comando, check=True)
        return True
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"Aviso: no se pudo firmar el ejecutable: {exc}")
        return False


def escribir_manifiesto(
    ctx: Contexto,
    ejecutable: Path,
    semilla: Path | None,
    firmado: bool,
) -> Path:
    """Escribe el inventario del build junto al ejecutable (auditoría y AV)."""
    datos: dict[str, Any] = {
        "producto": "Nihongo Lab",
        "version": VERSION,
        "perfil": ctx.perfil,
        "backend": ctx.backend,
        "modo": ctx.modo,
        "consola": ctx.consola,
        "python": platform.python_version(),
        "plataforma": platform.platform(),
        "generado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "semilla": None,
        "modelos": MANIFESTO_MODELOS if not ctx.cliente else {"version": 1, "modelos": []},
        "recursos": [
            "app/ui/assets",
            "art/Logo_日本語.png",
            "app/data/esquema.sql",
            "THIRD_PARTY_NOTICES.md",
            "empaquetado.flag",
            "build_info.json",
            "modelos_manifest.json",
        ],
        "exclusiones": list(ctx.exclusiones),
        "upx": ctx.upx,
        "firmado": firmado,
        "notas_antivirus": list(NOTAS_ANTIVIRUS),
    }
    if semilla is not None and semilla.is_file() and not ctx.dry_run:
        datos["semilla"] = {
            "archivo": semilla.name,
            "bytes": semilla.stat().st_size,
            "sha256": hash_archivo(semilla),
        }
    if ctx.incluir_modelos:
        datos["recursos"].append("modelos")

    ruta = ejecutable.parent / f"manifiesto_{ctx.perfil}.json"
    if not ctx.dry_run:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    return ruta


def construir(
    cliente: bool = False,
    consola: bool = False,
    sin_db: bool = False,
    db: Path | None = None,
    *,
    perfil: str | None = None,
    backend: str = "pyinstaller",
    modo: str = "onedir",
    incluir_modelos: bool = False,
    upx: bool = False,
    firmar: bool = False,
    dry_run: bool = False,
    verificar: bool = False,
) -> Path:
    perfil_efectivo = "cliente" if cliente else (perfil or "desarrollo")
    ctx = Contexto(
        perfil=perfil_efectivo,
        backend=backend,
        modo=modo,
        consola=consola,
        sin_db=sin_db,
        db=db,
        incluir_modelos=incluir_modelos,
        upx=upx,
        firmar=firmar,
        dry_run=dry_run,
        verificar=verificar,
    )
    if ctx.perfil not in NOMBRES:
        raise SystemExit(f"Perfil desconocido: {ctx.perfil}")
    if ctx.backend not in {"pyinstaller", "nuitka"}:
        raise SystemExit(f"Backend desconocido: {ctx.backend}")
    if ctx.backend == "nuitka" and ctx.modo != "onedir":
        raise SystemExit(
            "Nuitka solo admite --modo onedir en este proyecto: en onefile los "
            "recursos se extraen a una ruta temporal y no se pueden localizar."
        )
    if not ctx.dry_run:
        _comprobar_backend(ctx.backend)

    recursos = preparar_recursos(ctx)
    semilla = None
    if not ctx.sin_db:
        semilla = (
            preparar_semilla(ctx.db) if not ctx.dry_run
            else (RAIZ / "build_seed" / "nihongo_lab.db.gz")
        )
    if ctx.incluir_modelos and not (RAIZ / "build_seed" / "modelos").is_dir():
        print(
            "Aviso: --incluir-modelos no encontró build_seed/modelos; "
            "ejecuta primero scripts\\preparar_modelos.py."
        )

    if ctx.backend == "pyinstaller":
        argumentos = argumentos_pyinstaller(ctx, recursos, semilla)
        comando = [sys.executable, "-m", "PyInstaller", *argumentos]
    else:
        argumentos = argumentos_nuitka(ctx, recursos, semilla)
        comando = [sys.executable, "-m", "nuitka", *argumentos]

    print(f"Backend: {ctx.backend} | perfil: {ctx.perfil} | modo: {ctx.modo}")
    print("Comando:", subprocess.list2cmdline(comando))
    if ctx.dry_run:
        print("--dry-run: no se ejecuta el empaquetado.")
        ejecutable = localizar_ejecutable(ctx)
        escribir_manifiesto(ctx, ejecutable, semilla, False)
        return ejecutable

    try:
        subprocess.run(comando, check=True, cwd=str(RAIZ))
    except subprocess.CalledProcessError as exc:
        raise SystemExit(f"El empaquetado falló (código {exc.returncode}).") from exc

    ejecutable = localizar_ejecutable(ctx)
    if not ejecutable.is_file():
        raise SystemExit(
            f"El empaquetado terminó pero no se encontró {ejecutable}."
        )
    firmado = firmar_ejecutable(ctx, ejecutable)
    manifiesto = escribir_manifiesto(ctx, ejecutable, semilla, firmado)
    print(f"\nListo: {ejecutable}")
    print(f"Inventario: {manifiesto}")

    if ctx.verificar:
        verificador = Path(__file__).resolve().parent / "verificar_paquete.py"
        verificacion = subprocess.run(
            [sys.executable, str(verificador), "--exe", str(ejecutable),
             "--perfil", ctx.perfil, "--modo", ctx.modo,
             *(["--sin-db"] if ctx.sin_db else [])],
            cwd=str(RAIZ),
            check=False,
        )
        if verificacion.returncode != 0:
            raise SystemExit("La verificación del paquete falló.")
    return ejecutable


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Empaqueta Nihongo Lab (desarrollo o cliente) con PyInstaller/Nuitka."
    )
    parser.add_argument(
        "--perfil", choices=sorted(NOMBRES), default="desarrollo",
        help="desarrollo (por defecto) o cliente (solo datos locales).",
    )
    parser.add_argument(
        "--cliente", action="store_true",
        help="Alias de --perfil cliente (compatibilidad con versiones anteriores).",
    )
    parser.add_argument(
        "--backend", choices=("pyinstaller", "nuitka"), default="pyinstaller",
        help="PyInstaller (por defecto) o Nuitka (compilación a C).",
    )
    parser.add_argument(
        "--modo", choices=("onedir", "onefile"), default="onedir",
        help="onedir por defecto (mejor para antivirus); onefile da un único .exe.",
    )
    parser.add_argument(
        "--consola", action="store_true", help="Mantiene la consola visible (depuración)."
    )
    parser.add_argument(
        "--sin-db", action="store_true", help="No incluye la base de datos."
    )
    parser.add_argument(
        "--db", type=Path, default=None,
        help="Base a empaquetar (por defecto: nihongo_lab.db de la raíz).",
    )
    parser.add_argument(
        "--incluir-modelos", action="store_true",
        help="Incluye build_seed/modelos en el paquete (si no, se descargan).",
    )
    parser.add_argument(
        "--upx", action="store_true",
        help="Activa UPX (desactivado por defecto para evitar falsos positivos).",
    )
    parser.add_argument(
        "--firmar", action="store_true",
        help="Firma el ejecutable con signtool si hay certificado configurado.",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Muestra los comandos sin ejecutarlos."
    )
    parser.add_argument(
        "--verificar", action="store_true",
        help="Tras construir, ejecuta la comprobación en una carpeta limpia.",
    )
    args = parser.parse_args()
    construir(
        perfil=args.perfil,
        cliente=args.cliente,
        backend=args.backend,
        modo=args.modo,
        consola=args.consola,
        sin_db=args.sin_db,
        db=args.db,
        incluir_modelos=args.incluir_modelos,
        upx=args.upx,
        firmar=args.firmar,
        dry_run=args.dry_run,
        verificar=args.verificar,
    )


if __name__ == "__main__":
    main()

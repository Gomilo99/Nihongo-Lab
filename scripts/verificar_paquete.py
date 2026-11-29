"""Comprueba un paquete ya construido como si llegara a una máquina limpia.

Ejecuta ``<exe> --verificar`` con una carpeta de datos temporal y sin variables
de entorno de la aplicación, de modo que se validan de verdad la semilla, los
recursos y las dependencias incluidas (no las del equipo de compilación).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

_SCRIPTS = str(Path(__file__).resolve().parent)
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)
from construir_exe import Contexto, localizar_ejecutable  # noqa: E402

VARIABLES_APP = (
    "NIHONGO_", "DEEPL_", "OLLAMA_", "HF_", "HUGGINGFACE_", "TRANSFORMERS_"
)


def entorno_limpio(destino: Path, conservar: bool) -> dict[str, str]:
    entorno = dict(os.environ)
    if not conservar:
        for clave in list(entorno):
            if clave.startswith(VARIABLES_APP):
                entorno.pop(clave, None)
    entorno["NIHONGO_DATOS"] = str(destino)
    return entorno


def parsear_informe(salida: str) -> dict | None:
    for linea in reversed(salida.splitlines()):
        linea = linea.strip()
        if linea.startswith("{") and linea.endswith("}"):
            try:
                datos = json.loads(linea)
                if isinstance(datos, dict) and "ok" in datos:
                    return datos
            except ValueError:
                continue
    return None


def verificar(
    ejecutable: Path,
    perfil: str = "desarrollo",
    sin_db: bool = False,
    timeout: int = 180,
    conservar_entorno: bool = False,
) -> tuple[bool, dict]:
    ruta_informe: Path | None = None
    with tempfile.TemporaryDirectory(prefix="nihongo_lab_verificar_") as temporal:
        datos = Path(temporal)
        ruta_informe = datos / "verificacion.json"
        try:
            proceso = subprocess.run(
                [str(ejecutable), "--verificar"],
                cwd=str(datos),
                env=entorno_limpio(datos, conservar_entorno),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, {"error": str(exc), "salida": "", "comprobaciones": {}}

    informe = parsear_informe(proceso.stdout)
    if informe is None and ruta_informe is not None and ruta_informe.is_file():
        try:
            guardado = json.loads(ruta_informe.read_text(encoding="utf-8"))
            if isinstance(guardado, dict):
                informe = guardado
        except (OSError, ValueError):
            pass
    informe = informe or {}
    comprobaciones = {
        "informe_json": bool(informe),
        "codigo_salida": proceso.returncode == 0,
        "entorno_empaquetado": informe.get("frozen") is True,
        "perfil_cliente": informe.get("cliente") is True
        if perfil == "cliente" else informe.get("cliente") is False,
        "base_creada": informe.get("base_presente") is True,
        "esquema_sql": informe.get("esquema_sql") is True,
        "tablas": int(informe.get("tablas") or 0) >= 5,
        "recursos_ui": informe.get("assets") is True,
        "logo": informe.get("logo") is True,
        "avisos": informe.get("avisos") is True,
        "build_info": informe.get("build_info") is True,
        "manifiesto_modelos": informe.get("manifiesto_de_modelos") is True,
        "pyside6": bool(informe.get("pyside6")),
        "semilla_restaurada": (
            informe.get("semilla_restaurada") is True
            if not sin_db
            else informe.get("semilla_comprimida") is False
        ),
        "datos_semilla": (
            int(informe.get("filas_word") or 0) > 0 if not sin_db else True
        ),
        "sin_errores": not informe.get("errores"),
    }
    resultado = {
        "ejecutable": str(ejecutable),
        "informe": informe,
        "stdout": proceso.stdout.strip(),
        "stderr": proceso.stderr.strip(),
        "comprobaciones": comprobaciones,
    }
    return all(comprobaciones.values()), resultado


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, help="Ruta directa al ejecutable.")
    parser.add_argument("--perfil", choices=("desarrollo", "cliente"), default="desarrollo")
    parser.add_argument("--backend", choices=("pyinstaller", "nuitka"), default="pyinstaller")
    parser.add_argument("--modo", choices=("onedir", "onefile"), default="onedir")
    parser.add_argument("--sin-db", action="store_true")
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument(
        "--conservar-entorno", action="store_true",
        help="No limpia las variables NIHONGO_/DEEPL_/OLLAMA_/HF_ (depuración).",
    )
    args = parser.parse_args()

    if args.exe is not None:
        ejecutable = args.exe.resolve()
    else:
        ctx = Contexto(perfil=args.perfil, backend=args.backend, modo=args.modo)
        ejecutable = localizar_ejecutable(ctx)
        if not ejecutable.is_file() and args.modo == "onedir":
            # El build se hizo con --modo onefile: buscar también ahí.
            ejecutable = localizar_ejecutable(
                Contexto(perfil=args.perfil, backend=args.backend, modo="onefile")
            )

    if not ejecutable.is_file():
        print(f"No se encontró el ejecutable: {ejecutable}")
        raise SystemExit(2)

    print(f"Verificando {ejecutable} en una carpeta de datos limpia...")
    ok, resultado = verificar(
        ejecutable,
        perfil=args.perfil,
        sin_db=args.sin_db,
        timeout=args.timeout,
        conservar_entorno=args.conservar_entorno,
    )
    for nombre, valor in resultado["comprobaciones"].items():
        print(f"  [{'OK ' if valor else 'NO '}] {nombre}")
    if resultado["stderr"]:
        print("\nstderr:\n" + resultado["stderr"][-2000:])
    if not ok:
        informe = resultado["informe"]
        if informe:
            print("\nInforme del ejecutable:")
            print(json.dumps(informe, ensure_ascii=False, indent=2))
        print("\nVERIFICACIÓN FALLIDA")
        raise SystemExit(1)
    print("\nVERIFICACIÓN CORRECTA: el paquete arranca sin dependencias del equipo de compilación.")


if __name__ == "__main__":
    main()

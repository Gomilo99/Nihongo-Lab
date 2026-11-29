"""Descarga los modelos offline para empaquetarlos o para el primer arranque.

Por defecto deja los archivos en ``build_seed\\modelos``, listos para
``python scripts\\construir_exe.py --incluir-modelos``. Si se usa ``--destino``
apuntando a la carpeta de datos de la app, el ejecutable los encontrará ya
preparados y no intentará descargarlos.

Ejemplos:

    python scripts\\preparar_modelos.py
    python scripts\\preparar_modelos.py --verificar
    python scripts\\preparar_modelos.py --ollama
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from app.services import modelos_offline  # noqa: E402


def preparar_ollama(modelo: str, host: str, timeout: int = 30) -> bool:
    """Pide a un servidor Ollama local que descargue el modelo (opcional)."""
    url = f"{host.rstrip('/')}/api/pull"
    datos = json.dumps({"name": modelo, "stream": True}).encode("utf-8")
    peticion = urllib.request.Request(
        url, data=datos, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(peticion, timeout=timeout) as respuesta:
            for linea in respuesta:
                try:
                    estado = json.loads(linea)
                except ValueError:
                    continue
                if estado.get("status"):
                    print(f"  Ollama: {estado['status']}")
        return True
    except (urllib.error.URLError, OSError) as exc:
        print(f"  Ollama no disponible en {host}: {exc}")
        print("  Instala Ollama y ejecuta 'ollama pull qwen2.5:7b' cuando quieras usarlo.")
        return False


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--destino", type=Path, default=RAIZ / "build_seed" / "modelos",
        help="Carpeta donde se guardan los modelos.",
    )
    parser.add_argument(
        "--solo", default=None, help="Descarga solo un id del manifiesto."
    )
    parser.add_argument("--sin-red", action="store_true", help="No descarga nada.")
    parser.add_argument(
        "--verificar", action="store_true",
        help="Solo comprueba integridad (no descarga).",
    )
    parser.add_argument(
        "--ollama", action="store_true",
        help="Pide también a Ollama que descargue su modelo (requiere servidor local).",
    )
    parser.add_argument(
        "--host", default=os.environ.get("OLLAMA_HOST", "http://localhost:11434"),
        help="URL del servidor Ollama.",
    )
    args = parser.parse_args()

    # Este script es una herramienta de compilación: no aplica el modo cliente.
    os.environ.pop("NIHONGO_CLIENTE", None)
    os.environ["NIHONGO_MODELOS"] = str(args.destino.resolve())
    args.destino.mkdir(parents=True, exist_ok=True)

    modelos = [
        modelo for modelo in modelos_offline.cargar_manifiesto().get("modelos", [])
        if args.solo is None or modelo.get("id") == args.solo
    ]
    if not modelos:
        print(f"No hay modelos con id '{args.solo}' en el manifiesto.")
        raise SystemExit(2)

    def progreso(identificador: str, hecho: int, total: int, mensaje: str) -> None:
        porcentaje = f"{100 * hecho / total:.1f}%" if total else f"{hecho} B"
        print(f"\r  {identificador}: {porcentaje} {mensaje}", end="", flush=True)

    try:
        for modelo in modelos:
            print(f"Modelo {modelo['id']} (revisión {modelo['revision']}):")
            if args.verificar:
                if not modelos_offline.esta_listo(modelo):
                    adoptado, _ = modelos_offline.adoptar_cache_hf(modelo)
                    if adoptado:
                        print("  Encontrado en la caché de Hugging Face: se reutiliza.")
                listo = modelos_offline.esta_listo(modelo, verificar=True)
                print(f"  {'Listo y verificado' if listo else 'Falta o no es íntegro'}")
            else:
                ok, mensaje = modelos_offline.descargar_modelo(
                    modelo,
                    progreso=None if args.sin_red else progreso,
                    permitir_red=not args.sin_red,
                )
                print(f"\n  {'OK' if ok else 'PENDIENTE'}: {mensaje}")
    finally:
        print()

    if args.ollama:
        preparar_ollama("qwen2.5:7b", args.host)


if __name__ == "__main__":
    main()

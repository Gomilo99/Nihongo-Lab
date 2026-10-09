"""Rellena `significado_es` desde un volcado local de Wikcionario (Fase 1).

Uso:
    python scripts\\ingerir_wiktionary.py --dump "C:\\ruta\\dump.jsonl" --limit 1000
    python scripts\\ingerir_wiktionary.py --solo-gairaigo

El volcado debe ser JSONL (o JSONL.gz) en formato wiktextract/kaikki.org.
El script no descarga nada: trabaja solo con el archivo indicado.
"""

import argparse
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))

from app.data.db import get_connection, init_db
from app.services.ingesta_wiktionary import IngestaWiktionary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Ingesta de Wikcionario y resolución de gairaigo"
    )
    parser.add_argument("--dump", type=Path, help="Volcado JSONL/JSONL.gz de Wikcionario")
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Máximo de entradas japonesas a leer (0 = todas)",
    )
    parser.add_argument(
        "--solo-gairaigo",
        action="store_true",
        help="No lee el volcado; solo resuelve palabras en katakana",
    )
    args = parser.parse_args()

    if not args.dump and not args.solo_gairaigo:
        parser.error("Indica --dump o usa --solo-gairaigo")

    init_db()
    conn = get_connection()
    try:
        servicio = IngestaWiktionary(conn)
        if args.dump:
            actualizadas = servicio.ingerir(args.dump, args.limit)
            print(f"Wikcionario: {actualizadas} palabras actualizadas.")
        gairaigo = servicio.resolver_gairaigo()
        print(f"Gairaigo: {gairaigo} palabras actualizadas.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()

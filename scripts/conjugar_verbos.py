"""Conjuga verbos de forma determinista (sin Ollama) y los guarda en SQLite.

Ejemplos:

    python scripts\\conjugar_verbos.py 書く
    python scripts\\conjugar_verbos.py 書く --lectura かく --significado escribir
    python scripts\\conjugar_verbos.py 書く --json
    python scripts\\conjugar_verbos.py --todos
    python scripts\\conjugar_verbos.py --todos --limite 500 --refrescar

Solo usa el motor determinista (`ConjugadorVerbal`). El respaldo con IA
(Ollama) no se invoca nunca desde aquí.
"""

from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
sys.path.append(str(Path(__file__).parent.parent))

from app.data.db import get_connection
from app.services.conjugaciones import es_verbo
from app.services.servicio_conjugacion import ServicioConjugacionVerbal


def _buscar_word(conn, verbo: str):
    """Busca el verbo en la base para completar lectura, tipo y significado."""
    return conn.execute(
        """
        SELECT id, texto, lectura_kana, tipo, significado_es, significado_en
        FROM word
        WHERE texto = ? OR lectura_kana = ? OR romaji = ?
        ORDER BY (texto = ?) DESC
        LIMIT 1
        """,
        (verbo, verbo, verbo, verbo),
    ).fetchone()


def _imprimir_legible(datos: dict) -> None:
    print(
        f"{datos['verbo']} ({datos.get('lectura') or '—'}) · "
        f"grupo {datos.get('grupo')} ({datos.get('clase')}) · "
        f"origen {datos.get('generado_por')}"
    )
    if datos.get("nota"):
        print(f"Nota: {datos['nota']}")
    print("-" * 72)
    for forma in datos.get("conjugaciones", []):
        etiqueta = (forma.get("etiqueta") or forma.get("clave") or "").ljust(30)
        japones = f"{forma.get('escritura') or ''} ({forma.get('lectura') or ''})"
        print(f"{etiqueta} {japones:<26} {forma.get('espanol') or ''}")


def conjugar_uno(args) -> int:
    conn = get_connection()
    try:
        fila = _buscar_word(conn, args.verbo)
        word_id = fila["id"] if fila else None
        lectura = args.lectura or (fila["lectura_kana"] if fila else None)
        tipo = args.tipo or (fila["tipo"] if fila else None)
        significado = args.significado or (
            fila["significado_es"] if fila and fila["significado_es"]
            else (fila["significado_en"] if fila else None)
        )
        if not args.sin_guardar and word_id is None:
            print(
                f"Aviso: '{args.verbo}' no está en la base; se muestra sin guardar.",
                file=sys.stderr,
            )

        servicio = ServicioConjugacionVerbal()
        datos = servicio.obtener(
            conn,
            None if args.sin_guardar else word_id,
            args.verbo,
            lectura,
            significado,
            tipo,
            refrescar=args.refrescar,
            usar_ollama=False,
        )
        if args.json:
            print(json.dumps(datos, ensure_ascii=False, indent=2))
        else:
            _imprimir_legible(datos)
        return 0
    finally:
        conn.close()


def conjugar_todos(args) -> int:
    conn = get_connection()
    servicio = ServicioConjugacionVerbal()
    try:
        filas = conn.execute(
            """
            SELECT id, texto, lectura_kana, tipo, significado_es, significado_en
            FROM word
            WHERE tipo IS NOT NULL AND tipo != ''
            ORDER BY id
            """
        ).fetchall()
        total = 0
        for fila in filas:
            if not es_verbo(fila["tipo"]):
                continue
            significado = fila["significado_es"] or fila["significado_en"]
            servicio.obtener(
                conn,
                fila["id"],
                fila["texto"],
                fila["lectura_kana"],
                significado,
                fila["tipo"],
                refrescar=args.refrescar,
                usar_ollama=False,
            )
            total += 1
            if total % 500 == 0:
                print(f"  … {total} verbos conjugados")
            if args.limite and total >= args.limite:
                break
        print(f"Conjugación terminada: {total} verbos guardados en la base.")
        return 0
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Conjuga verbos japoneses de forma determinista (sin Ollama)."
    )
    parser.add_argument("verbo", nargs="?", help="Verbo a conjugar, p. ej. 書く")
    parser.add_argument("--lectura", help="Lectura en kana (si no se pasa, se busca).")
    parser.add_argument("--tipo", help="Tipo gramatical de JMdict, p. ej. 'Ichidan verb'.")
    parser.add_argument("--significado", help="Infinitivo en español para los matices.")
    parser.add_argument("--json", action="store_true", help="Imprime el JSON completo.")
    parser.add_argument("--todos", action="store_true", help="Conjuga todos los verbos de la base.")
    parser.add_argument("--limite", type=int, default=0, help="Máximo de verbos con --todos.")
    parser.add_argument("--refrescar", action="store_true", help="Regenera aunque haya caché.")
    parser.add_argument("--sin-guardar", action="store_true", help="No escribe en la base.")
    args = parser.parse_args()

    if args.todos:
        return conjugar_todos(args)
    if not args.verbo:
        parser.error("indica un verbo o usa --todos")
    return conjugar_uno(args)


if __name__ == "__main__":
    raise SystemExit(main())

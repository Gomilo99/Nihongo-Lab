from __future__ import annotations

import csv
import sqlite3
from pathlib import Path


def exportar_tsv(
    conn: sqlite3.Connection,
    ruta: str,
    tipo: str,
    ids: list[int] | dict,
) -> int:
    """Exporta una baraja Anki-compatible mediante TSV de texto."""
    conjuntos = (
        {"word": ids, "kanji": []}
        if tipo != "mixed" and isinstance(ids, list)
        else ids if isinstance(ids, dict)
        else {"word": [], "kanji": []}
    )
    if tipo != "mixed":
        conjuntos = {"word": ids if tipo == "word" else [], "kanji": ids if tipo == "kanji" else []}

    total = 0
    with open(ruta, "w", encoding="utf-8", newline="") as archivo:
        escritor = csv.writer(archivo, delimiter="\t", lineterminator="\n")
        escritor.writerow(["frente", "dorso", "tipo", "nivel"])
        word_ids = conjuntos["word"]
        if word_ids:
            marcadores = ",".join("?" for _ in word_ids)
            filas = conn.execute(
                f"""
                SELECT texto, lectura_kana, romaji, significado_es, significado_en
                FROM word WHERE id IN ({marcadores})
                """,
                tuple(word_ids),
            ).fetchall()
            for fila in filas:
                frente = f"{fila['texto']}\\n{fila['lectura_kana'] or ''}"
                dorso = " / ".join(
                    parte for parte in (
                        fila["romaji"], fila["significado_es"], fila["significado_en"]
                    ) if parte
                )
                escritor.writerow([frente, dorso, "word", ""])
                total += 1
        kanji_ids = conjuntos["kanji"]
        if kanji_ids:
            marcadores = ",".join("?" for _ in kanji_ids)
            filas = conn.execute(
                f"""
                SELECT caracter, onyomi, kunyomi, significado_es, significado_en
                FROM kanji WHERE id IN ({marcadores})
                """,
                tuple(kanji_ids),
            ).fetchall()
            for fila in filas:
                frente = fila["caracter"]
                dorso = " / ".join(
                    parte for parte in (
                        fila["onyomi"], fila["kunyomi"],
                        fila["significado_es"], fila["significado_en"],
                    ) if parte
                )
                escritor.writerow([frente, dorso, "kanji", ""])
                total += 1
    return total


def importar_tsv(conn: sqlite3.Connection, ruta: str) -> dict:
    """Previsualiza/importa TSV simple; devuelve coincidencias y duplicados."""
    coincidencias = []
    duplicados = []
    sin_coincidencia = []
    with open(ruta, "r", encoding="utf-8-sig", newline="") as archivo:
        lector = csv.DictReader(archivo, delimiter="\t")
        for fila in lector:
            tipo = (fila.get("tipo") or "word").strip()
            frente = (fila.get("frente") or "").strip().replace("\\n", "\n")
            texto = frente.splitlines()[0].strip()
            if tipo == "kanji":
                encontrada = conn.execute(
                    "SELECT id, caracter FROM kanji WHERE caracter = ?", (texto,)
                ).fetchone()
            else:
                encontrada = conn.execute(
                    "SELECT id, texto FROM word WHERE texto = ?", (texto,)
                ).fetchone()
            item = dict(fila)
            item["_tipo"] = tipo
            item["_frente"] = texto
            if encontrada:
                item["_id"] = encontrada["id"]
                coincidencias.append(item)
            else:
                sin_coincidencia.append(item)
    return {
        "coincidencias": coincidencias,
        "duplicados": duplicados,
        "sin_coincidencia": sin_coincidencia,
        "total": len(coincidencias) + len(sin_coincidencia),
    }

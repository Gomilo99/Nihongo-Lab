from __future__ import annotations

import sqlite3


def verificar_objetivos(
    conn: sqlite3.Connection,
    texto: str,
    palabra_ids: list[int],
) -> dict[int, bool]:
    """Comprueba objetivos por texto exacto o lectura kana; resultado orientativo."""
    if not texto:
        return {word_id: False for word_id in palabra_ids}
    if not palabra_ids:
        return {}
    marcadores = ",".join("?" for _ in palabra_ids)
    filas = conn.execute(
        f"""
        SELECT id, texto, lectura_kana, romaji
        FROM word
        WHERE id IN ({marcadores})
        """,
        tuple(palabra_ids),
    ).fetchall()

    resultado = {}
    normalizado = texto.strip()
    for fila in filas:
        candidatos = [
            fila["texto"],
            fila["lectura_kana"],
            fila["romaji"],
        ]
        for candidato in tuple(candidatos):
            if not candidato:
                continue
            if candidato.endswith("る"):
                candidatos.append(candidato[:-1])
            sufijos = {
                "く": "き", "ぐ": "ぎ", "す": "し", "つ": "ち",
                "ぬ": "に", "ぶ": "び", "む": "み", "う": "い",
            }
            if candidato[-1:] in sufijos:
                candidatos.append(candidato[:-1] + sufijos[candidato[-1]])
        resultado[fila["id"]] = any(
            candidato and candidato.lower() in normalizado.lower()
            for candidato in candidatos
        )
    for word_id in palabra_ids:
        resultado.setdefault(word_id, False)
    return resultado


def guardar_oracion_practica(
    conn: sqlite3.Connection,
    texto_ja: str,
    traduccion_es: str = "",
    traduccion_en: str = "",
) -> int:
    """Guarda una oración y devuelve su ID."""
    cursor = conn.execute(
        """
        INSERT INTO oracion (texto_ja, traduccion_es, traduccion_en, origen)
        VALUES (?, ?, ?, 'mia')
        """,
        (texto_ja.strip(), traduccion_es.strip(), traduccion_en.strip()),
    )
    oracion_id = cursor.lastrowid
    conn.commit()
    return int(oracion_id)

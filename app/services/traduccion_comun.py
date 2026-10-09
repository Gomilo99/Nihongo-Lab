"""Utilidades compartidas por los servicios de traducción híbrida.

Centraliza la regla de prioridad entre fuentes para que ningún pipeline pise
una traducción manual o revisada, ni degrade una fuente de mayor calidad.
"""

from __future__ import annotations

import sqlite3

# A mayor número, mayor autoridad. `manual` nunca se sobrescribe.
PRIORIDAD_FUENTES: dict[str, int] = {
    "manual": 100,
    "deepl": 80,
    "ollama": 60,
    "jmdict": 50,
    "wiktionary": 40,
    "katakana_en": 30,
    "marianmt": 20,
    "traduccion_auto": 10,
}


def prioridad_fuente(fuente: str | None) -> int:
    """Devuelve la prioridad asociada a una fuente (0 si es desconocida)."""
    return PRIORIDAD_FUENTES.get((fuente or "").strip().lower(), 0)


def guardar_traduccion(
    conn: sqlite3.Connection,
    word_id: int,
    significado_es: str,
    fuente: str,
    matices: str | None = None,
    solo_vacio: bool = False,
) -> bool:
    """Escribe ``significado_es`` respetando manuales, revisadas y prioridad.

    Con ``solo_vacio=True`` únicamente rellena filas sin traducción, sin
    importar la prioridad de la fuente. Devuelve True si actualizó la fila.
    """
    fila = conn.execute(
        "SELECT significado_es, fuente_es, revisada FROM word WHERE id = ?",
        (word_id,),
    ).fetchone()
    if fila is None:
        return False

    actual_es, actual_fuente, revisada = fila[0], fila[1], fila[2]
    if revisada:
        return False
    if (actual_fuente or "").strip().lower() == "manual":
        return False
    if actual_es:
        if solo_vacio:
            return False
        if prioridad_fuente(fuente) < prioridad_fuente(actual_fuente):
            return False

    if matices is not None:
        conn.execute(
            "UPDATE word SET significado_es = ?, fuente_es = ?, matices = ?, "
            "actualizado_en = CURRENT_TIMESTAMP WHERE id = ?",
            (significado_es, fuente, matices, word_id),
        )
    else:
        conn.execute(
            "UPDATE word SET significado_es = ?, fuente_es = ?, "
            "actualizado_en = CURRENT_TIMESTAMP WHERE id = ?",
            (significado_es, fuente, word_id),
        )
    return True


def guardar_matices(conn: sqlite3.Connection, word_id: int, matices: str) -> bool:
    """Actualiza solo ``matices`` cuando no hay nueva definición en español."""
    cursor = conn.execute(
        "UPDATE word SET matices = ?, actualizado_en = CURRENT_TIMESTAMP "
        "WHERE id = ? AND COALESCE(revisada, 0) = 0",
        (matices, word_id),
    )
    return cursor.rowcount > 0

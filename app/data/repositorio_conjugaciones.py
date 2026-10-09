"""Persistencia de conjugaciones verbales en SQLite.

Guarda la cabecera del verbo en `conjugacion_verbo` y cada forma en
`conjugacion_forma`. La estructura cargada es idéntica al JSON que produce el
motor determinista (`app.services.conjugaciones`) o el respaldo con Ollama
(`app.services.conjugador_ollama`), de modo que la interfaz no distingue el
origen.
"""

from __future__ import annotations

import sqlite3
from typing import Optional


def guardar_conjugaciones(
    conn: sqlite3.Connection, word_id: int, datos: dict
) -> None:
    """Inserta o reemplaza las conjugaciones de una palabra (idempotente)."""
    if word_id is None or not datos:
        return
    cab = conn.execute(
        "SELECT id FROM conjugacion_verbo WHERE word_id = ?", (word_id,)
    ).fetchone()
    valores = (
        datos.get("verbo"),
        datos.get("lectura"),
        datos.get("romaji"),
        datos.get("clase") or "desconocida",
        datos.get("grupo"),
        datos.get("generado_por") or "determinista",
        datos.get("confianza"),
        1 if datos.get("requiere_ia") else 0,
        datos.get("nota"),
    )
    if cab:
        conjugacion_id = cab[0]
        conn.execute(
            """
            UPDATE conjugacion_verbo
               SET verbo = ?, lectura = ?, romaji = ?, clase = ?, grupo = ?,
                   generado_por = ?, confianza = ?, requiere_ia = ?, nota = ?,
                   actualizado_en = CURRENT_TIMESTAMP
             WHERE id = ?
            """,
            (*valores, conjugacion_id),
        )
        conn.execute(
            "DELETE FROM conjugacion_forma WHERE conjugacion_id = ?",
            (conjugacion_id,),
        )
    else:
        cursor = conn.execute(
            """
            INSERT INTO conjugacion_verbo
                (word_id, verbo, lectura, romaji, clase, grupo,
                 generado_por, confianza, requiere_ia, nota)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (word_id, *valores),
        )
        conjugacion_id = cursor.lastrowid

    filas = []
    for orden, forma in enumerate(datos.get("conjugaciones", [])):
        filas.append(
            (
                conjugacion_id,
                forma.get("clave"),
                forma.get("etiqueta"),
                forma.get("categoria"),
                forma.get("nivel"),
                forma.get("escritura"),
                forma.get("lectura"),
                forma.get("romaji"),
                forma.get("raiz"),
                forma.get("sufijo"),
                forma.get("espanol"),
                orden,
            )
        )
    if filas:
        conn.executemany(
            """
            INSERT INTO conjugacion_forma
                (conjugacion_id, clave, etiqueta, categoria, nivel, escritura,
                 lectura, romaji, raiz, sufijo, espanol, orden)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            filas,
        )
    conn.commit()


def cargar_conjugaciones(conn: sqlite3.Connection, word_id: int) -> Optional[dict]:
    """Devuelve el JSON de conjugaciones guardado, o None si no existe."""
    cab = conn.execute(
        "SELECT * FROM conjugacion_verbo WHERE word_id = ?", (word_id,)
    ).fetchone()
    if cab is None:
        return None
    formas = conn.execute(
        "SELECT * FROM conjugacion_forma WHERE conjugacion_id = ? ORDER BY orden",
        (cab["id"],),
    ).fetchall()
    return {
        "version": 1,
        "verbo": cab["verbo"],
        "lectura": cab["lectura"],
        "romaji": cab["romaji"],
        "clase": cab["clase"],
        "grupo": cab["grupo"],
        "generado_por": cab["generado_por"],
        "confianza": cab["confianza"],
        "requiere_ia": bool(cab["requiere_ia"]),
        "nota": cab["nota"],
        "conjugaciones": [
            {
                "clave": f["clave"],
                "etiqueta": f["etiqueta"],
                "categoria": f["categoria"],
                "nivel": f["nivel"],
                "escritura": f["escritura"],
                "lectura": f["lectura"],
                "romaji": f["romaji"],
                "raiz": f["raiz"],
                "sufijo": f["sufijo"],
                "espanol": f["espanol"],
            }
            for f in formas
        ],
    }


def eliminar_conjugaciones(conn: sqlite3.Connection, word_id: int) -> None:
    """Borra las conjugaciones de una palabra y sus formas."""
    conn.execute(
        "DELETE FROM conjugacion_forma WHERE conjugacion_id IN "
        "(SELECT id FROM conjugacion_verbo WHERE word_id = ?)",
        (word_id,),
    )
    conn.execute("DELETE FROM conjugacion_verbo WHERE word_id = ?", (word_id,))
    conn.commit()

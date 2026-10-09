"""Pruebas de las migraciones idempotentes de `app.data.db`."""

import sqlite3

from app.data.db import _migrate

# Esquema reducido de una versión previa, sin las columnas del módulo híbrido.
ESQUEMA_ANTIGUO = """
CREATE TABLE word (
    id INTEGER PRIMARY KEY,
    texto TEXT NOT NULL,
    lectura_kana TEXT,
    romaji TEXT,
    tipo TEXT,
    jlpt INTEGER,
    significado_en TEXT,
    significado_es TEXT,
    fuente_es TEXT,
    usually_kana BOOLEAN,
    nota TEXT,
    fecha_creacion DATETIME DEFAULT CURRENT_TIMESTAMP
);
"""


def _columnas(conn: sqlite3.Connection, tabla: str) -> set[str]:
    return {fila[1] for fila in conn.execute(f"PRAGMA table_info({tabla})")}


def _tablas(conn: sqlite3.Connection) -> set[str]:
    return {
        fila[0]
        for fila in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }


def test_migracion_agrega_columnas_y_es_idempotente(tmp_path):
    conn = sqlite3.connect(tmp_path / "test.db")
    conn.executescript(ESQUEMA_ANTIGUO)

    _migrate(conn)
    _migrate(conn)  # Una segunda pasada no debe fallar ni duplicar nada.

    columnas = _columnas(conn, "word")
    assert {"matices", "revisada", "actualizado_en"} <= columnas
    assert "deepl_uso" in _tablas(conn)
    conn.close()

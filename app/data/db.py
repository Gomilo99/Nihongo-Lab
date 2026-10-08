import sqlite3
import os
from pathlib import Path

def get_db_path():
    # Base de datos en la carpeta del proyecto por ahora (luego se puede mover a appdata)
    base_dir = Path(__file__).parent.parent.parent
    return base_dir / "nihongo_lab.db"

def init_db():
    db_path = get_db_path()
    schema_path = Path(__file__).parent / "esquema.sql"
    
    conn = sqlite3.connect(db_path)
    with open(schema_path, "r", encoding="utf-8") as f:
        conn.executescript(f.read())
        conn.executemany(
            "INSERT OR IGNORE INTO tag (nombre, color, es_sistema) VALUES (?, ?, 1)",
            [("JLPT N5", "#4f9d69"), ("JLPT N4", "#4385c5"),
             ("JLPT N3", "#c69a2b"), ("JLPT N2", "#d97732"),
             ("JLPT N1", "#b94b65")],
        )
    conn.commit()
    return conn

def get_connection():
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    return conn

def get_random_words(level: int, limit: int = 5):
    conn = get_connection()
    cursor = conn.cursor()
    
    query = """
    SELECT id, texto, lectura_kana, romaji, significado_es, jlpt
    FROM word
    WHERE jlpt = ?
    ORDER BY RANDOM()
    LIMIT ?
    """
    
    cursor.execute(query, (level, limit))
    return cursor.fetchall()


def registrar_palabra_consultada(conn, word_id: int) -> None:
    conn.execute(
        """
        INSERT INTO historial_busqueda (word_id, ultima_vez, veces)
        VALUES (?, CURRENT_TIMESTAMP, 1)
        ON CONFLICT(word_id) DO UPDATE SET
            ultima_vez = CURRENT_TIMESTAMP,
            veces = historial_busqueda.veces + 1
        """,
        (word_id,),
    )
    conn.commit()

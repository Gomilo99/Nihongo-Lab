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

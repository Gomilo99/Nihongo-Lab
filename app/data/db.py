import sqlite3
from pathlib import Path

PRAGMAS = (
    ("journal_mode", "WAL"),
    ("synchronous", "NORMAL"),
    ("busy_timeout", "10000"),
    ("foreign_keys", "ON"),
    ("temp_store", "MEMORY"),
)

# Tablas con fila dependiente de `word` y su columna foránea.
_WORD_DEPENDENTS = {
    "word_kanji": "word_id",
    "word_tag": "word_id",
    "lista_word": "word_id",
    "oracion_word": "word_id",
    "historial_busqueda": "word_id",
    "progreso": "word_id",
    "word_part": "word_id",
}


def get_db_path() -> Path:
    # Base de datos en la carpeta del proyecto por ahora (luego se puede mover a appdata)
    return Path(__file__).resolve().parent.parent.parent / "nihongo_lab.db"


def _apply_pragmas(conn):
    for pragma, value in PRAGMAS:
        try:
            conn.execute(f"PRAGMA {pragma}={value}")
        except sqlite3.Error:
            pass


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(get_db_path(), timeout=10)
    conn.row_factory = sqlite3.Row
    _apply_pragmas(conn)
    return conn


def _table_exists(conn, name: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def _column_exists(conn, table: str, column: str) -> bool:
    return any(
        row[1] == column for row in conn.execute(f"PRAGMA table_info({table})")
    )


def _migrate(conn):
    """Migraciones idempotentes sobre bases de datos creadas con versiones previas."""
    # Índice para el filtro por tipo de palabra.
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_word_tipo ON word(tipo)"
    )

    # `lista` originalmente no tenía UNIQUE en `nombre`, así que el
    # INSERT OR IGNORE no evitaba duplicados. Se reúnen los duplicados en la
    # lista más antigua antes de crear el índice único.
    if _table_exists(conn, "lista") and _column_exists(conn, "lista", "nombre"):
        if not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='index' AND name='uq_lista_nombre'"
        ).fetchone():
            _dedupe_listas(conn)

    # Filas huérfanas de borrados antiguos: con foreign_keys activo impedirían
    # borrar palabras, así que se limpian una sola vez.
    for table, column in _WORD_DEPENDENTS.items():
        if _table_exists(conn, table):
            conn.execute(
                f"DELETE FROM {table} WHERE {column} IS NOT NULL "
                f"AND {column} NOT IN (SELECT id FROM word)"
            )
    if _table_exists(conn, "lista_word") and _table_exists(conn, "lista"):
        conn.execute(
            "DELETE FROM lista_word WHERE lista_id NOT IN (SELECT id FROM lista)"
        )
    if _table_exists(conn, "oracion_tag") and _table_exists(conn, "oracion"):
        conn.execute(
            "DELETE FROM oracion_tag WHERE oracion_id NOT IN (SELECT id FROM oracion)"
        )
        conn.execute(
            "DELETE FROM oracion_tag WHERE tag_id NOT IN (SELECT id FROM tag)"
        )
    if _table_exists(conn, "word_tag"):
        conn.execute(
            "DELETE FROM word_tag WHERE tag_id NOT IN (SELECT id FROM tag)"
        )


def _dedupe_listas(conn):
    duplicadas = conn.execute(
        "SELECT nombre FROM lista GROUP BY nombre HAVING COUNT(*) > 1"
    ).fetchall()
    for (nombre,) in duplicadas:
        ids = [
            row[0]
            for row in conn.execute(
                "SELECT id FROM lista WHERE nombre = ? ORDER BY id", (nombre,)
            )
        ]
        keep, drop = ids[0], ids[1:]
        for lista_id in drop:
            conn.execute(
                "INSERT OR IGNORE INTO lista_word (lista_id, word_id) "
                "SELECT ?, word_id FROM lista_word WHERE lista_id = ?",
                (keep, lista_id),
            )
            conn.execute("DELETE FROM lista_word WHERE lista_id = ?", (lista_id,))
            if _table_exists(conn, "oracion_lista"):
                conn.execute(
                    "INSERT OR IGNORE INTO oracion_lista (oracion_id, lista_id) "
                    "SELECT oracion_id, ? FROM oracion_lista WHERE lista_id = ?",
                    (keep, lista_id),
                )
                conn.execute(
                    "DELETE FROM oracion_lista WHERE lista_id = ?", (lista_id,)
                )
            conn.execute("DELETE FROM lista WHERE id = ?", (lista_id,))
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_lista_nombre ON lista(nombre)")


def init_db() -> None:
    """Crea el esquema si hace falta, aplica migraciones y cierra la conexión."""
    db_path = get_db_path()
    schema_path = Path(__file__).parent / "esquema.sql"

    conn = sqlite3.connect(db_path, timeout=10)
    try:
        with open(schema_path, "r", encoding="utf-8") as f:
            conn.executescript(f.read())
        conn.executemany(
            "INSERT OR IGNORE INTO tag (nombre, color, es_sistema) VALUES (?, ?, 1)",
            [("JLPT N5", "#4f9d69"), ("JLPT N4", "#4385c5"),
             ("JLPT N3", "#c69a2b"), ("JLPT N2", "#d97732"),
             ("JLPT N1", "#b94b65")],
        )
        _migrate(conn)
        conn.commit()
    finally:
        conn.close()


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

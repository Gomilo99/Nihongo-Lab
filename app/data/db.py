import gzip
import shutil
import sqlite3
from pathlib import Path

from app.entorno import directorio_datos, directorio_recursos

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
    "conjugacion_verbo": "word_id",
}


def get_db_path() -> Path:
    """Ruta de la base escribible (portable junto al .exe o %APPDATA%)."""
    return directorio_datos() / "nihongo_lab.db"


def _copia_semilla(destino: Path) -> bool:
    """Restaura la base empaquetada si aún no existe la del usuario."""
    recursos = directorio_recursos()
    if destino.exists() and destino.stat().st_size > 0:
        return False
    temporal = destino.with_suffix(destino.suffix + ".tmp")
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        semilla_gz = recursos / "nihongo_lab.db.gz"
        if semilla_gz.exists() and semilla_gz.stat().st_size > 0:
            with gzip.open(semilla_gz, "rb") as origen, open(temporal, "wb") as salida:
                shutil.copyfileobj(origen, salida)
            temporal.replace(destino)
            return True
        semilla = recursos / "nihongo_lab.db"
        if semilla.exists() and semilla.resolve() != destino.resolve():
            shutil.copy2(semilla, temporal)
            temporal.replace(destino)
            return True
    except OSError:
        try:
            temporal.unlink(missing_ok=True)
        except OSError:
            pass
    return False


def _apply_pragmas(conn):
    for pragma, value in PRAGMAS:
        try:
            conn.execute(f"PRAGMA {pragma}={value}")
        except sqlite3.Error:
            pass


def get_connection(db_path: str | None = None) -> sqlite3.Connection:
    path = db_path or get_db_path()
    conn = sqlite3.connect(path, timeout=10)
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
    # Progreso SRS para palabras y kanji. Se mantiene separado del historial
    # antiguo `progreso` para evitar colisiones entre IDs de ambas tablas.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS estudio_progreso (
            tipo TEXT NOT NULL,
            elemento_id INTEGER NOT NULL,
            repasos INTEGER NOT NULL DEFAULT 0,
            aciertos INTEGER NOT NULL DEFAULT 0,
            fallos INTEGER NOT NULL DEFAULT 0,
            racha INTEGER NOT NULL DEFAULT 0,
            nivel_dominio INTEGER NOT NULL DEFAULT 0,
            intervalo_dias INTEGER NOT NULL DEFAULT 0,
            facilidad REAL NOT NULL DEFAULT 2.5,
            proximo_repaso TEXT,
            ultimo_repaso TEXT,
            PRIMARY KEY (tipo, elemento_id)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS repaso_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tipo TEXT NOT NULL,
            elemento_id INTEGER NOT NULL,
            fecha TEXT NOT NULL,
            calificacion INTEGER NOT NULL,
            intervalo_dias INTEGER,
            facilidad REAL,
            estado_anterior TEXT
        )
        """
    )
    if _table_exists(conn, "repaso_log") and not _column_exists(conn, "repaso_log", "estado_anterior"):
        conn.execute("ALTER TABLE repaso_log ADD COLUMN estado_anterior TEXT")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_estudio_progreso_repaso "
        "ON estudio_progreso(tipo, proximo_repaso)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_repaso_log_elemento "
        "ON repaso_log(tipo, elemento_id, fecha)"
    )
    # Índice para el filtro por tipo de palabra.
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_word_tipo ON word(tipo)"
    )

    # Columnas del módulo de traducción híbrida (se añaden solo si faltan).
    if _table_exists(conn, "word"):
        for columna, definicion in (
            ("matices", "TEXT"),
            ("revisada", "BOOLEAN DEFAULT 0"),
            ("actualizado_en", "DATETIME"),
        ):
            if not _column_exists(conn, "word", columna):
                conn.execute(f"ALTER TABLE word ADD COLUMN {columna} {definicion}")

    if _table_exists(conn, "oracion") and not _column_exists(conn, "oracion", "traduccion_en"):
        conn.execute("ALTER TABLE oracion ADD COLUMN traduccion_en TEXT")

    # Índice para seleccionar pendientes por fuente en los pipelines.
    if _table_exists(conn, "word"):
        conn.execute("CREATE INDEX IF NOT EXISTS idx_word_fuente_es ON word(fuente_es)")

    # Consumo mensual de la API de DeepL.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS deepl_uso (
            fecha TEXT PRIMARY KEY,
            caracteres INTEGER NOT NULL DEFAULT 0
        )
        """
    )

    # Tablas de conjugaciones verbales (bases anteriores a este módulo).
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS conjugacion_verbo (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            word_id INTEGER NOT NULL UNIQUE,
            verbo TEXT NOT NULL,
            lectura TEXT,
            romaji TEXT,
            clase TEXT NOT NULL,
            grupo INTEGER,
            generado_por TEXT NOT NULL DEFAULT 'determinista',
            confianza TEXT,
            requiere_ia BOOLEAN DEFAULT 0,
            nota TEXT,
            actualizado_en DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (word_id) REFERENCES word(id) ON DELETE CASCADE
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS conjugacion_forma (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conjugacion_id INTEGER NOT NULL,
            clave TEXT NOT NULL,
            etiqueta TEXT,
            categoria TEXT,
            nivel TEXT,
            escritura TEXT,
            lectura TEXT,
            romaji TEXT,
            raiz TEXT,
            sufijo TEXT,
            espanol TEXT,
            orden INTEGER DEFAULT 0,
            FOREIGN KEY (conjugacion_id) REFERENCES conjugacion_verbo(id)
                ON DELETE CASCADE
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_conjugacion_verbo_word_id "
        "ON conjugacion_verbo(word_id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_conjugacion_forma_conjugacion_id "
        "ON conjugacion_forma(conjugacion_id)"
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

    # Formas de conjugación huérfanas tras borrar su cabecera.
    if _table_exists(conn, "conjugacion_forma"):
        conn.execute(
            "DELETE FROM conjugacion_forma WHERE conjugacion_id NOT IN "
            "(SELECT id FROM conjugacion_verbo)"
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
    _copia_semilla(db_path)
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
    if word_id is None:
        return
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

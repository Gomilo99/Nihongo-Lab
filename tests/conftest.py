"""Configuración común de pytest: raíz del proyecto en sys.path."""

import sqlite3
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))


def crear_base_temporal(ruta: Path) -> sqlite3.Connection:
    """Crea una base SQLite temporal con el esquema completo del proyecto."""
    from app.data import db as db_mod

    conn = sqlite3.connect(ruta)
    esquema = (Path(db_mod.__file__).parent / "esquema.sql").read_text(encoding="utf-8")
    conn.executescript(esquema)
    conn.row_factory = sqlite3.Row
    return conn

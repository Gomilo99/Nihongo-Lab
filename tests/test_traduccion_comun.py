"""Pruebas de la regla de prioridad en `app.services.traduccion_comun`."""

from app.services.traduccion_comun import guardar_traduccion
from tests.conftest import crear_base_temporal


def test_prioridad_no_degrada_fuente_superior(tmp_path):
    conn = crear_base_temporal(tmp_path / "test.db")
    conn.execute(
        "INSERT INTO word (id, texto, significado_es, fuente_es) "
        "VALUES (1, '学校', 'escuela', 'deepl')"
    )

    # marianmt (20) y ollama (60) no pueden pisar deepl (80).
    assert guardar_traduccion(conn, 1, "colegio", "marianmt") is False
    assert guardar_traduccion(conn, 1, "colegio", "ollama") is False
    assert conn.execute(
        "SELECT significado_es FROM word WHERE id = 1"
    ).fetchone()[0] == "escuela"

    # deepl sí puede reescribir deepl.
    assert guardar_traduccion(conn, 1, "colegio", "deepl") is True
    assert conn.execute(
        "SELECT significado_es FROM word WHERE id = 1"
    ).fetchone()[0] == "colegio"


def test_no_pisa_manual_ni_revisada(tmp_path):
    conn = crear_base_temporal(tmp_path / "test.db")
    conn.executemany(
        "INSERT INTO word (id, texto, significado_es, fuente_es, revisada) "
        "VALUES (?, ?, ?, ?, ?)",
        [
            (1, "学校", "manual", "manual", 0),
            (2, "先生", "revisado", "marianmt", 1),
        ],
    )

    assert guardar_traduccion(conn, 1, "deepl", "deepl") is False
    assert guardar_traduccion(conn, 2, "deepl", "deepl") is False
    assert conn.execute(
        "SELECT significado_es FROM word WHERE id = 1"
    ).fetchone()[0] == "manual"
    assert conn.execute(
        "SELECT significado_es FROM word WHERE id = 2"
    ).fetchone()[0] == "revisado"


def test_solo_vacio_rellena_pero_no_sobrescribe(tmp_path):
    conn = crear_base_temporal(tmp_path / "test.db")
    conn.executemany(
        "INSERT INTO word (id, texto, significado_es, fuente_es) VALUES (?, ?, ?, ?)",
        [(1, "学校", None, None), (2, "先生", "maestro", "deepl")],
    )

    assert guardar_traduccion(conn, 1, "escuela", "wiktionary", solo_vacio=True) is True
    assert guardar_traduccion(conn, 2, "profesor", "wiktionary", solo_vacio=True) is False

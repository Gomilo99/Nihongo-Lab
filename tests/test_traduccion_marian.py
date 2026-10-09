"""Pruebas de `app.services.traduccion_marian` con traductor inyectado."""

from app.services.traduccion_marian import TraductorMarian
from tests.conftest import crear_base_temporal


def test_marian_traduce_pendientes_y_respeta_manuales(tmp_path):
    conn = crear_base_temporal(tmp_path / "test.db")
    conn.executemany(
        "INSERT INTO word (id, texto, significado_en, significado_es, fuente_es, "
        "revisada) VALUES (?, ?, ?, ?, ?, ?)",
        [
            (1, "学校", "school", None, None, 0),
            (2, "先生", "teacher", "maestro", "manual", 0),
            (3, "本", "book", "libro", "deepl", 1),
            (4, "山", "mountain", None, None, 0),
        ],
    )
    llamadas = []

    def traducir(textos):
        llamadas.append(list(textos))
        return [f"ES:{texto}" for texto in textos]

    marian = TraductorMarian(conn, traducir_fn=traducir)
    assert marian.disponible()

    assert marian.traducir_pendientes(limite=100, tamano_lote=10) == 2
    assert conn.execute(
        "SELECT significado_es FROM word WHERE id = 1"
    ).fetchone()[0] == "ES:school"
    assert conn.execute(
        "SELECT significado_es FROM word WHERE id = 2"
    ).fetchone()[0] == "maestro"
    assert conn.execute(
        "SELECT significado_es FROM word WHERE id = 3"
    ).fetchone()[0] == "libro"
    # Las dos glosas distintas se traducen en una sola llamada por lote.
    assert len(llamadas) == 1
    assert sorted(llamadas[0]) == ["mountain", "school"]
    # Segunda pasada: ya no queda nada pendiente.
    assert marian.traducir_pendientes() == 0


def test_marian_usa_cache_sin_recalcular(tmp_path):
    conn = crear_base_temporal(tmp_path / "test.db")
    conn.execute(
        "INSERT INTO traduccion_cache (texto_en, texto_es, fuente) "
        "VALUES ('school', 'escuela', 'marianmt')"
    )
    conn.execute(
        "INSERT INTO word (id, texto, significado_en) VALUES (1, '学校', 'school')"
    )
    llamadas = []

    def traducir(textos):
        llamadas.append(list(textos))
        return ["X" for _ in textos]

    marian = TraductorMarian(conn, traducir_fn=traducir)
    assert marian.traducir_pendientes() == 1
    assert llamadas == []  # todo salió de la caché
    assert conn.execute(
        "SELECT significado_es FROM word WHERE id = 1"
    ).fetchone()[0] == "escuela"

"""Pruebas de `app.services.traduccion_deepl` con traductor inyectado."""

from app.services.traduccion_deepl import TraductorDeepL
from tests.conftest import crear_base_temporal


def test_deepl_bloquea_al_agotar_cuota(tmp_path):
    conn = crear_base_temporal(tmp_path / "test.db")
    conn.execute(
        "INSERT INTO word (id, texto, significado_en) VALUES (1, '学校', 'school')"
    )
    llamadas = []
    deepl = TraductorDeepL(
        conn, traducir_fn=lambda texto: (llamadas.append(texto) or "escuela"),
        limite_mensual=3,
    )

    # 'school' (6 caracteres) supera las 3 disponibles: no debe llamar a la API.
    assert deepl.retraducir_palabra(1) is False
    assert llamadas == []
    assert "Cuota" in deepl.ultimo_error
    assert deepl.caracteres_usados() == 0


def test_deepl_registra_consumo_y_guarda(tmp_path):
    conn = crear_base_temporal(tmp_path / "test.db")
    conn.execute(
        "INSERT INTO word (id, texto, significado_en) VALUES (1, '学校', 'school')"
    )
    deepl = TraductorDeepL(conn, traducir_fn=lambda _texto: "escuela")

    assert deepl.retraducir_palabra(1) is True
    assert conn.execute(
        "SELECT significado_es, fuente_es FROM word WHERE id = 1"
    ).fetchone()[0] == "escuela"
    assert deepl.caracteres_usados() == len("school")
    assert deepl.caracteres_restantes() == deepl.limite_mensual - len("school")


def test_deepl_no_pisa_manual_pero_consume(tmp_path):
    conn = crear_base_temporal(tmp_path / "test.db")
    conn.execute(
        "INSERT INTO word (id, texto, significado_en, significado_es, fuente_es) "
        "VALUES (1, '学校', 'school', 'escuela manual', 'manual')"
    )
    deepl = TraductorDeepL(conn, traducir_fn=lambda _texto: "escuela deepl")

    # No se guarda por ser manual, pero la API sí se llamó y consume cuota.
    assert deepl.retraducir_palabra(1) is False
    assert conn.execute(
        "SELECT significado_es FROM word WHERE id = 1"
    ).fetchone()[0] == "escuela manual"
    assert deepl.caracteres_usados() == len("school")

from datetime import date

from tests.conftest import crear_base_temporal
from app.services.practica import guardar_oracion_practica, verificar_objetivos
from app.services.practice_anki import exportar_tsv, importar_tsv
from app.services.srs import calificar, deshacer_ultima


def test_verificar_objetivos_y_guardar_oracion(tmp_path):
    conn = crear_base_temporal(tmp_path / "practica.db")
    conn.execute(
        "INSERT INTO word (id, texto, lectura_kana, romaji, significado_es) "
        "VALUES (1, '行く', 'いく', 'iku', 'ir')"
    )
    conn.execute(
        "INSERT INTO word (id, texto, lectura_kana, romaji, significado_es) "
        "VALUES (2, '見る', 'みる', 'miru', 'ver')"
    )
    conn.commit()

    resultado = verificar_objetivos(conn, "私は毎日学校に行きました。", [1, 2])
    assert resultado == {1: True, 2: False}

    oracion_id = guardar_oracion_practica(
        conn, "私は毎日学校に行きました。", "Voy al colegio cada día.", "I go..."
    )
    fila = conn.execute(
        "SELECT traduccion_es, traduccion_en FROM oracion WHERE id = ?",
        (oracion_id,),
    ).fetchone()
    assert fila["traduccion_es"] == "Voy al colegio cada día."
    assert fila["traduccion_en"] == "I go..."


def test_srs_califica_persiste_y_deshace(tmp_path):
    conn = crear_base_temporal(tmp_path / "srs.db")
    conn.execute(
        "INSERT INTO word (id, texto, lectura_kana, significado_es) "
        "VALUES (1, '食べる', 'たべる', 'comer')"
    )
    conn.commit()

    resultado = calificar(conn, "word", 1, 2, hoy=date(2026, 12, 15))
    assert resultado["intervalo_dias"] == 1

    progreso = conn.execute(
        "SELECT repasos, aciertos, nivel_dominio, proximo_repaso "
        "FROM estudio_progreso WHERE tipo='word' AND elemento_id=1"
    ).fetchone()
    assert progreso["repasos"] == 1
    assert progreso["aciertos"] == 1
    assert progreso["nivel_dominio"] == 1
    assert progreso["proximo_repaso"] == "2026-12-16"
    assert conn.execute("SELECT COUNT(*) FROM repaso_log").fetchone()[0] == 1

    assert deshacer_ultima(conn, "word", 1)
    assert conn.execute(
        "SELECT COUNT(*) FROM repaso_log WHERE tipo='word' AND elemento_id=1"
    ).fetchone()[0] == 0


def test_srs_deshace_restaurando_estado_anterior(tmp_path):
    conn = crear_base_temporal(tmp_path / "srs-undo.db")
    conn.execute(
        "INSERT INTO word (id, texto, lectura_kana, significado_es) "
        "VALUES (1, '食べる', 'たべる', 'comer')"
    )
    conn.commit()

    calificar(conn, "word", 1, 0, hoy=date(2026, 12, 15))
    calificar(conn, "word", 1, 0, hoy=date(2026, 12, 15))
    assert deshacer_ultima(conn, "word", 1)

    progreso = conn.execute(
        "SELECT repasos, aciertos, fallos, racha, nivel_dominio, "
        "intervalo_dias, facilidad, proximo_repaso "
        "FROM estudio_progreso WHERE tipo='word' AND elemento_id=1"
    ).fetchone()
    assert progreso["repasos"] == 1
    assert progreso["aciertos"] == 0
    assert progreso["fallos"] == 1
    assert progreso["racha"] == 0
    assert progreso["nivel_dominio"] == 0
    assert progreso["intervalo_dias"] == 1
    assert progreso["facilidad"] == 2.3


def test_anki_tsv_mixed_export_import(tmp_path):
    conn = crear_base_temporal(tmp_path / "anki.db")
    conn.execute(
        "INSERT INTO word (id, texto, lectura_kana, romaji, significado_es, significado_en) "
        "VALUES (1, '猫', 'ねこ', 'neko', 'gato', 'cat')"
    )
    conn.execute(
        "INSERT INTO kanji (id, caracter, onyomi, kunyomi, significado_es, significado_en) "
        "VALUES (1, '猫', 'ビョウ', 'ねこ', 'gato', 'cat')"
    )
    conn.commit()

    ruta = tmp_path / "baraja.tsv"
    assert exportar_tsv(
        conn, str(ruta), "mixed",
        {"word": [1], "kanji": [1]},
    ) == 2

    resultado = importar_tsv(conn, str(ruta))
    assert len(resultado["coincidencias"]) == 2
    assert resultado["sin_coincidencia"] == []

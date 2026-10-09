"""Pruebas de `app.services.ingesta_wiktionary` sin red ni LLM."""

import json

from app.services.ingesta_wiktionary import (
    IngestaWiktionary,
    es_katakana,
    resolver_gairaigo,
)
from tests.conftest import crear_base_temporal


def _escribir_dump(tmp_path, entradas):
    dump = tmp_path / "wiktionary_ja.jsonl"
    dump.write_text(
        "\n".join(json.dumps(entrada, ensure_ascii=False) for entrada in entradas),
        encoding="utf-8",
    )
    return dump


def test_ingerir_rellena_vacias_y_no_pisa_manuales(tmp_path):
    conn = crear_base_temporal(tmp_path / "test.db")
    conn.executemany(
        "INSERT INTO word (id, texto, lectura_kana, significado_en, significado_es, "
        "fuente_es, revisada) VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (1, "学校", "がっこう", "school", None, None, 0),
            (2, "先生", "せんせい", "teacher", "maestro (manual)", "manual", 0),
            (3, "本", "ほん", "book", "libro revisado", "deepl", 1),
        ],
    )
    dump = _escribir_dump(
        tmp_path,
        [
            {"word": "学校", "lang_code": "ja",
             "senses": [{"glosses": ["escuela", "colegio"]}]},
            {"word": "先生", "lang_code": "ja",
             "senses": [{"glosses": ["profesor"]}]},
            {"word": "本", "lang_code": "ja", "senses": [{"glosses": ["libro"]}]},
            {"word": "computer", "lang_code": "en",
             "senses": [{"glosses": ["computadora"]}]},
        ],
    )

    actualizadas = IngestaWiktionary(conn).ingerir(dump)
    assert actualizadas == 1

    fila = conn.execute(
        "SELECT significado_es, fuente_es FROM word WHERE id = 1"
    ).fetchone()
    assert tuple(fila) == ("escuela; colegio", "wiktionary")
    assert conn.execute(
        "SELECT significado_es FROM word WHERE id = 2"
    ).fetchone()[0] == "maestro (manual)"
    assert conn.execute(
        "SELECT significado_es FROM word WHERE id = 3"
    ).fetchone()[0] == "libro revisado"

    # Reingerir no vuelve a tocar las filas ya escritas.
    assert IngestaWiktionary(conn).ingerir(dump) == 0
    conn.close()


def test_resolver_gairaigo_traduce_katakana(tmp_path):
    conn = crear_base_temporal(tmp_path / "test.db")
    conn.executemany(
        "INSERT INTO word (id, texto, significado_en, significado_es) "
        "VALUES (?, ?, ?, ?)",
        [
            (1, "コンピューター", "computer", None),
            (2, "テレビ", "television; TV", None),
            (3, "学校", "school", None),
            (4, "ラーメン", "ramen", None),
        ],
    )

    assert resolver_gairaigo(conn) == 2
    assert conn.execute(
        "SELECT significado_es FROM word WHERE id = 1"
    ).fetchone()[0] == "computadora"
    assert conn.execute(
        "SELECT significado_es FROM word WHERE id = 2"
    ).fetchone()[0] == "televisión"
    assert conn.execute(
        "SELECT significado_es FROM word WHERE id = 3"
    ).fetchone()[0] is None
    assert conn.execute(
        "SELECT significado_es FROM word WHERE id = 4"
    ).fetchone()[0] is None
    conn.close()


def test_es_katakana_detecta_gairaigo():
    assert es_katakana("コンピューター")
    assert es_katakana("コーヒー")
    assert not es_katakana("学校")
    assert not es_katakana("computer")

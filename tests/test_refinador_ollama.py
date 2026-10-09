"""Pruebas de `app.services.refinador_ollama` sin red."""

import json
import re

import pytest

from app.services.refinador_ollama import (
    ErrorJsonRespuesta,
    RefinadorOllama,
    construir_prompt,
    parsear_respuesta_json,
)
from tests.conftest import crear_base_temporal


def test_parsear_respuesta_json_con_bloques_y_ruido():
    crudo = (
        "Aquí tienes el resultado:\n```json\n"
        '[{"id": 1, "significado_es": "escuela", "matices": ""}]\n```'
    )
    datos = parsear_respuesta_json(crudo)
    assert datos == [{"id": 1, "significado_es": "escuela", "matices": ""}]


def test_parsear_respuesta_json_invalida():
    with pytest.raises(ErrorJsonRespuesta):
        parsear_respuesta_json("no hay json aquí")


def test_construir_prompt_incluye_categoria():
    prompt = construir_prompt("verbos", [(1, "行く", "いく", "to go")])
    assert "transitividad" in prompt
    assert '"id": 1' in prompt


def test_refinar_lote_divide_a_la_mitad_al_fallar_json(tmp_path):
    conn = crear_base_temporal(tmp_path / "test.db")
    conn.executemany(
        "INSERT INTO word (id, texto, lectura_kana, significado_en, tipo) "
        "VALUES (?, ?, ?, ?, ?)",
        [
            (1, "行く", "いく", "to go", "v5k"),
            (2, "食べる", "たべる", "to eat", "v1"),
            (3, "見る", "みる", "to see", "v1"),
            (4, "来る", "くる", "to come", "vk"),
        ],
    )
    llamadas = []

    def llamar(prompt):
        ids = [int(x) for x in re.findall(r'"id": (\d+)', prompt)]
        llamadas.append(ids)
        if len(ids) > 2:
            return "respuesta inválida sin JSON"
        return json.dumps(
            [
                {"id": i, "significado_es": f"verbo-{i}", "matices": "godan"}
                for i in ids
            ],
            ensure_ascii=False,
        )

    refinador = RefinadorOllama(conn, llamar=llamar)
    assert refinador.refinar_lote("verbos", tamano_lote=4) == 4
    # Primera llamada con 4 elementos y, al fallar el JSON, dos de 2.
    assert len(llamadas) == 3
    assert len(llamadas[0]) == 4
    assert conn.execute(
        "SELECT significado_es FROM word WHERE id = 1"
    ).fetchone()[0] == "verbo-1"
    assert conn.execute(
        "SELECT matices FROM word WHERE id = 4"
    ).fetchone()[0] == "godan"


def test_refinar_palabra_individual(tmp_path):
    conn = crear_base_temporal(tmp_path / "test.db")
    conn.execute(
        "INSERT INTO word (id, texto, lectura_kana, significado_en, tipo) "
        "VALUES (1, '行く', 'いく', 'to go', 'v5k')"
    )

    def llamar(_prompt):
        return json.dumps(
            [{"id": 1, "significado_es": "ir", "matices": "godan, intransitivo"}],
            ensure_ascii=False,
        )

    refinador = RefinadorOllama(conn, llamar=llamar)
    assert refinador.refinar_palabra(1, "verbos") is True
    assert conn.execute(
        "SELECT significado_es, matices FROM word WHERE id = 1"
    ).fetchone()[0] == "ir"

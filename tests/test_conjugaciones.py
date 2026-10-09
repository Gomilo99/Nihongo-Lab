"""Pruebas del motor determinista de conjugación y su persistencia.

Ejecutar con:  python -m pytest tests/test_conjugaciones.py
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from app.data.repositorio_conjugaciones import (
    cargar_conjugaciones,
    eliminar_conjugaciones,
    guardar_conjugaciones,
)
from app.services.conjugaciones import (
    ClaseVerbal,
    ConjugadorVerbal,
    VerbConjugationService,
    clasificar_verbo,
    es_verbo,
)
from app.services.conjugador_ollama import ConjugadorOllama
from app.services.servicio_conjugacion import ServicioConjugacionVerbal

MOTOR = ConjugadorVerbal()


def _formas(verbo, lectura, tipo, significado="hacer"):
    resultado = MOTOR.conjugar(verbo, lectura, tipo, significado)
    return resultado, {f.clave: f.escritura for f in resultado.conjugaciones}


@pytest.mark.parametrize(
    "verbo,lectura,tipo,esperado",
    [
        ("書く", "かく", "Godan verb with 'ku' ending",
         {"masu": "書きます", "nai": "書かない", "te": "書いて", "ta": "書いた",
          "potencial": "書ける", "pasiva": "書かれる", "causativa": "書かせる"}),
        ("話す", "はなす", "Godan verb with 'su' ending",
         {"masu": "話します", "te": "話して", "ta": "話した", "nai": "話さない"}),
        ("食べる", "たべる", "Ichidan verb",
         {"masu": "食べます", "nai": "食べない", "te": "食べて", "ta": "食べた",
          "potencial": "食べられる", "causativa": "食べさせる"}),
        ("する", "する", "suru verb - special class",
         {"masu": "します", "nai": "しない", "te": "して", "potencial": "できる",
          "pasiva": "される", "causativa": "させる"}),
        ("勉強する", "べんきょうする", "suru verb - included",
         {"masu": "勉強します", "nai": "勉強しない", "te": "勉強して",
          "potencial": "勉強できる"}),
        ("来る", "くる", "Kuru verb - special class",
         {"masu": "来ます", "nai": "来ない", "te": "来て", "ta": "来た",
          "imperativa": "来い"}),
        ("行く", "いく", "Godan verb - Iku/Yuku special class",
         {"te": "行って", "ta": "行った"}),
    ],
)
def test_conjugaciones_deterministas(verbo, lectura, tipo, esperado):
    _, formas = _formas(verbo, lectura, tipo)
    for clave, valor in esperado.items():
        assert formas[clave] == valor, f"{verbo}: {clave}"


def test_ar_u_supletivo():
    resultado = MOTOR.conjugar("ある", "ある", "Godan verb with 'ru' ending")
    formas = {f.clave: f.escritura for f in resultado.conjugaciones}
    assert formas["nai"] == "ない"
    assert formas["nakatta"] == "なかった"
    assert formas["masu"] == "あります"


def test_lectura_kuru_distingue_raices():
    resultado = MOTOR.conjugar("来る", "くる", "Kuru verb - special class")
    lecturas = {f.clave: f.lectura for f in resultado.conjugaciones}
    assert lecturas["masu"] == "きます"
    assert lecturas["nai"] == "こない"


def test_clasificacion_por_tipo_y_heuristica():
    assert clasificar_verbo("書く", "かく", "Godan verb")[0] is ClaseVerbal.GODAN
    assert clasificar_verbo("食べる", "たべる", "Ichidan verb")[0] is ClaseVerbal.ICHIDAN
    assert clasificar_verbo("する", "する", "suru verb")[0] is ClaseVerbal.SURU
    # Sin etiqueta, un -iru/-eru es ambiguo y pide IA.
    clase, confianza, requiere_ia = clasificar_verbo("帰る", "かえる")
    assert clase is ClaseVerbal.ICHIDAN and requiere_ia
    assert es_verbo("Godan verb with 'ru' ending")
    assert not es_verbo("adverb (fukushi)")
    assert not es_verbo("noun or verb acting prenominally")


def test_alias_servicio():
    assert VerbConjugationService is ConjugadorVerbal


def test_espanol_conjugado_y_primer_sentido():
    resultado = MOTOR.conjugar("書く", "かく", "Godan verb", "escribir")
    espanol = {f.clave: f.espanol for f in resultado.conjugaciones}
    assert espanol["ta"].startswith("escribí")
    assert espanol["mashita"].startswith("escribí")
    assert espanol["nakatta"].startswith("no escribí")
    assert espanol["masen_deshita"].startswith("no escribí")
    assert espanol["nai"].startswith("no escribo")
    # Glosa compuesta de JMdict: solo se conjuga el primer sentido.
    suru = MOTOR.conjugar("する", "する", "suru verb", "hacer; intentar; ejecutar")
    formas = {f.clave: f.espanol for f in suru.conjugaciones}
    assert formas["ta"].startswith("hice")
    assert formas["imperativa"].startswith("¡haz!")


def test_todas_las_formas_tienen_romaji_y_espanol():
    resultado = MOTOR.conjugar("書く", "かく", "Godan verb", "escribir")
    assert len(resultado.conjugaciones) == 17
    for forma in resultado.conjugaciones:
        assert forma.escritura and forma.lectura
        assert forma.espanol
        assert forma.raiz + forma.sufijo == forma.escritura


# ── Persistencia ──────────────────────────────────────────────────────────────

@pytest.fixture()
def conn():
    esquema = Path(__file__).resolve().parents[1] / "app" / "data" / "esquema.sql"
    conexion = sqlite3.connect(":memory:")
    conexion.row_factory = sqlite3.Row
    conexion.executescript(esquema.read_text(encoding="utf-8"))
    conexion.execute(
        "INSERT INTO word (id, texto, lectura_kana, tipo) VALUES "
        "(1, '書く', 'かく', \"Godan verb with 'ku' ending\")"
    )
    conexion.commit()
    yield conexion
    conexion.close()


def test_cache_no_duplica(conn):
    servicio = ServicioConjugacionVerbal()
    datos = servicio.obtener(
        conn, 1, "書く", "かく", "escribir", "Godan verb with 'ku' ending"
    )
    servicio.obtener(conn, 1, "書く", "かく", "escribir")
    assert conn.execute("SELECT COUNT(*) FROM conjugacion_verbo").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM conjugacion_forma").fetchone()[0] == 17
    recuperado = cargar_conjugaciones(conn, 1)
    assert recuperado["conjugaciones"] == datos["conjugaciones"]


def test_guardar_es_idempotente(conn):
    datos = MOTOR.conjugar("書く", "かく", "Godan verb").como_diccionario()
    guardar_conjugaciones(conn, 1, datos)
    guardar_conjugaciones(conn, 1, datos)
    assert conn.execute("SELECT COUNT(*) FROM conjugacion_forma").fetchone()[0] == 17


def test_eliminar_conjugaciones(conn):
    datos = MOTOR.conjugar("書く", "かく", "Godan verb").como_diccionario()
    guardar_conjugaciones(conn, 1, datos)
    eliminar_conjugaciones(conn, 1)
    assert cargar_conjugaciones(conn, 1) is None
    assert conn.execute("SELECT COUNT(*) FROM conjugacion_forma").fetchone()[0] == 0


def test_normalizacion_ollama_sin_red():
    # No llama a la red: valida el parseo/normalización de una respuesta simulada.
    respuesta = {
        "clase": "godan",
        "grupo": 1,
        "conjugaciones": [
            {"clave": "diccionario", "escritura": "書く", "lectura": "かく",
             "espanol": "escribir"},
            {"clave": "masu", "escritura": "書きます", "lectura": "かきます",
             "espanol": "escribo (cortés)"},
        ],
    }
    normalizado = ConjugadorOllama._normalizar(respuesta, "書く", "かく")
    assert normalizado["generado_por"] == "ollama"
    claves = [f["clave"] for f in normalizado["conjugaciones"]]
    assert claves == ["diccionario", "masu"]

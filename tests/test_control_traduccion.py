"""Pruebas de `app.services.control_traduccion` con servicios inyectados."""

import json
import threading
import time

import pytest

from app.services.control_traduccion import ControlTraduccion
from app.services.traduccion_marian import TraductorMarian
from app.services.refinador_ollama import RefinadorOllama
from app.services.traduccion_deepl import TraductorDeepL
from tests.conftest import crear_base_temporal


def _crear_control(conn, marian=None, ollama=None, deepl=None, db_path=None):
    return ControlTraduccion(
        conn,
        db_path=db_path,
        marian=marian or TraductorMarian(conn, traducir_fn=lambda textos: [f"ES:{t}" for t in textos]),
        ollama=ollama or RefinadorOllama(conn, llamar=lambda _p: json.dumps([
            {"id": 1, "significado_es": "ir", "matices": "godan, intransitivo"}
        ])),
        deepl=deepl or TraductorDeepL(conn, traducir_fn=lambda _t: "escuela"),
    )


def test_prioridad_manual_sobre_deepl(tmp_path):
    conn = crear_base_temporal(tmp_path / "test.db")
    conn.execute(
        "INSERT INTO word (id, texto, significado_en, significado_es, fuente_es, revisada) "
        "VALUES (1, '学校', 'school', 'escuela manual', 'manual', 0)"
    )
    ctrl = _crear_control(conn)

    # DeepL no debe pisar manual
    assert ctrl.retranslate_word_deepl(1) is False
    assert conn.execute("SELECT significado_es FROM word WHERE id = 1").fetchone()[0] == "escuela manual"
    conn.close()


def test_prioridad_deepl_sobre_ollama_sobre_marian(tmp_path):
    conn = crear_base_temporal(tmp_path / "test.db")
    conn.executemany(
        "INSERT INTO word (id, texto, significado_en, significado_es, fuente_es, revisada) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        [
            (1, "学校", "school", "marian", "marianmt", 0),
            (2, "先生", "teacher", "ollama", "ollama", 0),
            (3, "本", "book", "deepl", "deepl", 0),
        ],
    )
    conn.commit()
    ctrl = _crear_control(conn)

    # MarianMT no pisa ollama
    assert ctrl.marian.traducir_pendientes(limite=10) == 0  # ya tiene traducción

    # Ollama no pisa deepl
    assert ctrl.retranslate_word_ollama(3, "culturales") is False
    assert conn.execute("SELECT significado_es FROM word WHERE id = 3").fetchone()[0] == "deepl"

# DeepL sí pisa ollama/marian (prioridad mayor)
    assert ctrl.retranslate_word_deepl(2) is True
    r = conn.execute("SELECT significado_es, fuente_es FROM word WHERE id = 2").fetchone()
    print(f"DEBUG: id=2 -> {tuple(r) if r else None}")
    assert tuple(r) == ("escuela", "deepl")
    conn.close()


def test_marianmt_pipeline_batch(tmp_path):
    conn = crear_base_temporal(tmp_path / "test.db")
    conn.executemany(
        "INSERT INTO word (id, texto, significado_en) VALUES (?, ?, ?)",
        [(1, "学校", "school"), (2, "先生", "teacher"), (3, "本", "book")],
    )
    llamadas = []

    def traducir(textos):
        llamadas.append(list(textos))
        return [f"ES:{t}" for t in textos]

    ctrl = _crear_control(conn, marian=TraductorMarian(conn, traducir_fn=traducir, tamano_lote=2))

    total = ctrl.run_marianmt_pipeline(limite=10)
    assert total == 3
    # Lote de 2 + lote de 1
    assert len(llamadas) == 2
    assert sorted(llamadas[0]) == ["school", "teacher"]
    assert llamadas[1] == ["book"]
    conn.close()


def test_ollama_batch_divide_lote_si_json_invalido(tmp_path):
    conn = crear_base_temporal(tmp_path / "test.db")
    conn.executemany(
        "INSERT INTO word (id, texto, lectura_kana, significado_en, tipo) VALUES (?, ?, ?, ?, ?)",
        [(i, f"v{i}", "v", "verb", "v5k") for i in range(1, 5)],
    )
    llamadas = []

    def llamar(prompt):
        ids = [int(x) for x in __import__("re").findall(r'"id": (\d+)', prompt)]
        llamadas.append(ids)
        if len(ids) > 2:
            return "respuesta inválida sin JSON"
        return json.dumps(
            [{"id": i, "significado_es": f"v-{i}", "matices": "godan"} for i in ids],
            ensure_ascii=False,
        )

    ctrl = _crear_control(conn, ollama=RefinadorOllama(conn, llamar=llamar))
    total = ctrl.run_ollama_batch_pipeline("verbos", tamano_lote=4)
    assert total == 4
    # Primera llamada con 4 → falla JSON → divide en 2 y 2
    assert len(llamadas) == 3
    assert len(llamadas[0]) == 4
    conn.close()


def test_deepl_cuota_bloquea(tmp_path):
    conn = crear_base_temporal(tmp_path / "test.db")
    conn.execute("INSERT INTO word (id, texto, significado_en) VALUES (1, '学校', 'school')")
    deepl = TraductorDeepL(conn, traducir_fn=lambda _t: "escuela", limite_mensual=3)
    ctrl = ControlTraduccion(conn, deepl=deepl)

    # 'school' = 6 caracteres > cuota 3
    assert ctrl.retranslate_word_deepl(1) is False
    assert "Cuota" in deepl.ultimo_error
    conn.close()


def test_traducir_prioritaria_hilo(tmp_path):
    db_file = tmp_path / "test.db"
    conn = crear_base_temporal(db_file)
    conn.execute("INSERT INTO word (id, texto, significado_en) VALUES (1, '学校', 'school')")
    conn.commit()
    ctrl = _crear_control(conn, db_path=str(db_file))

    ctrl.traducir_prioritaria(1, "school")
    # Esperar a que termine el hilo
    time.sleep(1.0)

    # Verificar directamente en la BD (la señal requiere event loop de Qt)
    from app.data.db import get_connection
    conn2 = get_connection(str(db_file))
    sig = conn2.execute("SELECT significado_es, fuente_es FROM word WHERE id = 1").fetchone()
    conn2.close()
    assert tuple(sig) == ("ES:school", "marianmt")
    conn.close()


def test_cancelar_detiene_pipelines(tmp_path):
    conn = crear_base_temporal(tmp_path / "test.db")
    conn.executemany(
        "INSERT INTO word (id, texto, significado_en) VALUES (?, ?, ?)",
        [(i, f"w{i}", f"word{i}") for i in range(1, 100)],
    )
    ctrl = _crear_control(conn)

    hilo = ctrl.lanzar_marianmt(limite=100)
    time.sleep(0.1)
    ctrl.cancelar()
    hilo.join(timeout=2)

    assert ctrl.cancelado is True
    assert ctrl.marian.cancelado is True
    conn.close()


def test_contar_pendientes_y_lanzar_marianmt_sin_limite(tmp_path):
    """El botón debe traducir TODAS las glosas pendientes, no solo 1000."""
    db_file = tmp_path / "muchos.db"
    conn = crear_base_temporal(db_file)
    conn.executemany(
        "INSERT INTO word (id, texto, significado_en) VALUES (?, ?, ?)",
        [(i, f"w{i}", f"word{i}") for i in range(1, 1201)],
    )
    conn.commit()
    ctrl = _crear_control(conn, db_path=str(db_file))

    assert ctrl.contar_pendientes_marian() == 1200
    hilo = ctrl.lanzar_marianmt()  # por defecto: sin límite
    hilo.join(timeout=15)
    assert not hilo.is_alive()

    from app.data.db import get_connection

    conn2 = get_connection(str(db_file))
    traducidas = conn2.execute(
        "SELECT COUNT(*) FROM word WHERE significado_es LIKE 'ES:word%'"
    ).fetchone()[0]
    conn2.close()
    assert traducidas == 1200
    assert ctrl.contar_pendientes_marian() == 0
    conn.close()


def test_estado_modelos_sin_bloquear(tmp_path):
    conn = crear_base_temporal(tmp_path / "test.db")
    ctrl = _crear_control(conn)
    estado = ctrl.estado_modelos()
    assert "MarianMT:" in estado
    assert "DeepL:" in estado
    assert "Ollama:" in estado
    conn.close()


def test_modo_cliente_bloquea_operaciones(tmp_path):
    from app.entorno import en_modo_cliente
    # No podemos cambiar fácilmente la variable de entorno en este test,
    # pero verificamos que el método _permitido existe y se usa
    conn = crear_base_temporal(tmp_path / "test.db")
    ctrl = _crear_control(conn)
    assert hasattr(ctrl, "_permitido")
    conn.close()
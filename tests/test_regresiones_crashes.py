"""Pruebas de regresión para bugs de estabilidad, hilos y UI."""

from __future__ import annotations

import json
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

from app.data.db import registrar_palabra_consultada
from app.services.conjugaciones import ConjugadorVerbal
from app.services.control_traduccion import ControlTraduccion
from app.services.refinador_ollama import RefinadorOllama
from app.services.traduccion_deepl import TraductorDeepL
from app.services.traduccion_marian import TraductorMarian
from tests.conftest import crear_base_temporal

_app = None


def _qapp():
    global _app
    if _app is None:
        _app = QApplication.instance() or QApplication([])
    return _app


def test_detail_card_sin_palabra_no_falla_al_editar(tmp_path):
    from app.ui.widgets.detail_card import DetailCardView

    _qapp()
    conn = crear_base_temporal(tmp_path / "t.db")
    vista = DetailCardView(conn)
    emitidos = []
    vista.edit_requested.connect(emitidos.append)

    assert vista.btn_editar.isEnabled() is False
    vista._emitir_editar()
    assert emitidos == []

    conn.execute(
        "INSERT INTO word (id, texto, lectura_kana, significado_en) "
        "VALUES (1, '行く', 'いく', 'to go')"
    )
    conn.commit()
    vista.show_word(1)
    assert vista.btn_editar.isEnabled() is True
    assert vista.lbl_significado_es.text() == "Traducción pendiente"
    vista.close()
    conn.close()


def test_randomizer_card_emite_clic_sobre_etiquetas(tmp_path):
    from app.ui.widgets.randomizer import RandomizerView

    _qapp()
    conn = crear_base_temporal(tmp_path / "t.db")
    conn.execute(
        "INSERT INTO word (id, texto, lectura_kana, significado_en, significado_es) "
        "VALUES (1, '猫', 'ねこ', 'cat', 'gato')"
    )
    conn.commit()

    vista = RandomizerView(conn)
    vista.show()
    vista.sacar_palabras()
    tarjeta = vista.flow_layout.itemAt(0).widget()
    clics = []
    vista.word_selected.connect(clics.append)

    etiqueta = tarjeta.findChild(QLabel)
    assert etiqueta is not None
    QTest.mouseClick(etiqueta, Qt.LeftButton)
    assert clics == [1]

    vista.close()
    conn.close()


def test_dictionary_view_maneja_none_y_sin_resultados(tmp_path):
    from app.ui.widgets.dictionary_view import DictionaryView

    _qapp()
    conn = crear_base_temporal(tmp_path / "t.db")
    conn.execute(
        "INSERT INTO word (id, texto, lectura_kana, significado_en, jlpt, tipo) "
        "VALUES (1, '本', 'ほん', 'book', 5, 'n')"
    )
    conn.commit()

    vista = DictionaryView(conn)
    assert vista.btn_editar_palabra.isEnabled() is True

    vista._show_selected(None)
    vista._open_selected(None)
    assert vista.btn_editar_palabra.isEnabled() is False

    vista.refresh("zzzz_inexistente")
    assert vista.btn_editar_palabra.isEnabled() is False
    vista.close()
    conn.close()


def test_add_word_dialog_preserva_nota_y_fuente_wiktionary(tmp_path):
    from app.ui.widgets.add_word_dialog import AddWordDialog

    _qapp()
    conn = crear_base_temporal(tmp_path / "t.db")
    conn.execute(
        "INSERT INTO word (id, texto, lectura_kana, significado_en, significado_es, "
        "fuente_es, nota) VALUES (1, '猫', 'ねこ', 'cat', 'gato', 'wiktionary', 'nota importante')"
    )
    conn.commit()

    dlg = AddWordDialog(conn)
    dlg.cargar_para_editar(1)
    assert dlg.txt_nota.toPlainText() == "nota importante"
    assert dlg.combo_fuente_es.currentText() == "wiktionary"

    dlg.btn_ok.click()
    fila = conn.execute("SELECT fuente_es, nota FROM word WHERE id = 1").fetchone()
    assert tuple(fila) == ("wiktionary", "nota importante")
    dlg.close()
    conn.close()


def test_lanzar_marianmt_y_ollama_usan_conexion_propia(tmp_path):
    _qapp()
    db_file = tmp_path / "t.db"
    conn = crear_base_temporal(db_file)
    conn.executemany(
        "INSERT INTO word (id, texto, lectura_kana, significado_en, tipo) VALUES (?, ?, ?, ?, ?)",
        [
            (1, "学校", "がっこう", "school", "n"),
            (2, "行く", "いく", "to go", "v5k"),
        ],
    )
    conn.commit()

    ctrl = ControlTraduccion(
        conn,
        db_path=str(db_file),
        marian=TraductorMarian(conn, traducir_fn=lambda ts: [f"ES:{t}" for t in ts]),
        ollama=RefinadorOllama(
            conn,
            llamar=lambda _p: json.dumps(
                [{"id": 2, "significado_es": "ir", "matices": "godan"}]
            ),
        ),
    )
    errores = []
    ctrl.error.connect(errores.append)

    hilo_m = ctrl.lanzar_marianmt(limite=10)
    hilo_m.join(timeout=5)
    for _ in range(10):
        _qapp().processEvents()
        time.sleep(0.01)

    assert errores == []
    assert conn.execute("SELECT significado_es FROM word WHERE id = 1").fetchone()[0] == "ES:school"

    # Limpiar para probar lote Ollama en hilo
    conn.execute("UPDATE word SET significado_es = NULL, fuente_es = NULL WHERE id = 2")
    conn.commit()

    hilo_o = ctrl.lanzar_ollama_batch("verbos", tamano_lote=10)
    hilo_o.join(timeout=5)
    for _ in range(10):
        _qapp().processEvents()
        time.sleep(0.01)

    assert errores == []
    assert conn.execute("SELECT significado_es FROM word WHERE id = 2").fetchone()[0] == "ir"
    conn.close()


def test_error_traduccion_restaura_significado_previo_en_ui(tmp_path):
    from app.ui.main_window import MainWindow

    _qapp()
    db_file = tmp_path / "t.db"
    conn = crear_base_temporal(db_file)
    conn.execute(
        "INSERT INTO word (id, texto, lectura_kana, significado_en, significado_es, fuente_es) "
        "VALUES (1, '学校', 'がっこう', 'school', 'escuela previa', 'manual')"
    )
    conn.commit()

    def deepl_falla(_t):
        raise RuntimeError("sin red")

    ctrl = ControlTraduccion(
        conn,
        db_path=str(db_file),
        deepl=TraductorDeepL(conn, traducir_fn=deepl_falla, reintentos=1),
    )
    ventana = MainWindow(conn, ctrl)
    ventana.show_word_detail(1)
    ventana.detail_view.btn_retraducir_deepl.click()

    for _ in range(100):
        _qapp().processEvents()
        if ventana.detail_view.lbl_significado_es.text() == "escuela previa":
            break
        time.sleep(0.02)

    assert ventana.detail_view.lbl_significado_es.text() == "escuela previa"
    assert ventana.detail_view.lista_status.text() != ""
    ventana.close()
    conn.close()


def test_panel_conjugacion_no_guarda_ia_en_otro_verbo(tmp_path):
    from app.ui.widgets.conjugation_panel import PanelConjugacion

    _qapp()
    conn = crear_base_temporal(tmp_path / "t.db")
    conn.executemany(
        "INSERT INTO word (id, texto, lectura_kana, tipo, significado_es) VALUES (?, ?, ?, ?, ?)",
        [
            (1, "行く", "いく", "Godan verb", "ir"),
            (2, "食べる", "たべる", "Ichidan verb", "comer"),
        ],
    )
    conn.commit()

    panel = PanelConjugacion(conn)
    panel.mostrar_para(2, "食べる", "たべる", "comer", "Ichidan verb")
    datos_verbo_1 = ConjugadorVerbal().conjugar("行く", "いく", "Godan verb", "ir").como_diccionario()
    datos_verbo_1["generado_por"] = "ollama"

    # Simula respuesta tardía del verbo 1 cuando ya está cargado el verbo 2.
    panel._ia_completada(1, datos_verbo_1)
    assert panel._word_id == 2
    assert panel._datos["verbo"] == "食べる"
    assert conn.execute("SELECT verbo FROM conjugacion_verbo WHERE word_id = 1").fetchone()[0] == "行く"
    assert conn.execute("SELECT verbo FROM conjugacion_verbo WHERE word_id = 2").fetchone()[0] == "食べる"
    panel.close()
    conn.close()


def test_conjugar_kuru_en_kana():
    resultado = ConjugadorVerbal().conjugar("くる", "くる", "Kuru verb - special class", "venir")
    formas = {f.clave: f.escritura for f in resultado.conjugaciones}
    assert formas["diccionario"] == "くる"
    assert formas["masu"] == "きます"
    assert formas["nai"] == "こない"


def test_registrar_palabra_consultada_ignora_none(tmp_path):
    conn = crear_base_temporal(tmp_path / "t.db")
    registrar_palabra_consultada(conn, None)
    assert conn.execute("SELECT COUNT(*) FROM historial_busqueda").fetchone()[0] == 0
    conn.close()


def test_ollama_no_asigna_id_ajeno_en_mapeo(tmp_path):
    conn = crear_base_temporal(tmp_path / "t.db")
    ref = RefinadorOllama(conn)
    mapeo = ref._mapear_resultados(
        [(1, "行く", "いく", "go"), (2, "来る", "くる", "come")],
        [{"id": 2, "significado_es": "venir", "matices": ""}],
    )
    assert 1 not in mapeo
    assert mapeo[2]["significado_es"] == "venir"
    conn.close()

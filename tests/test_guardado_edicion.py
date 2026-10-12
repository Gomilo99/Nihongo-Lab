"""Pruebas de guardado real (clic en botón) y de integración de la ventana."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import time

from PySide6.QtWidgets import QApplication

from tests.conftest import crear_base_temporal

_app = None


def _qapp():
    global _app
    if _app is None:
        _app = QApplication.instance() or QApplication([])
    return _app


def test_validar_formulario_devuelve_bool(tmp_path):
    """_validar_formulario debe devolver un booleano utilizable."""
    from app.ui.widgets.add_word_dialog import AddWordDialog

    _qapp()
    conn = crear_base_temporal(tmp_path / "t.db")
    dlg = AddWordDialog(conn)

    assert dlg._validar_formulario() is False
    assert dlg.btn_ok.isEnabled() is False

    dlg.txt_texto.setText("最幸")
    dlg.txt_significado_en.setPlainText("super happy")
    assert dlg._validar_formulario() is True
    assert dlg.btn_ok.isEnabled() is True
    conn.close()


def test_clic_guardar_palabra_actualiza_bd(tmp_path):
    """El clic real en Guardar debe escribir en la BD (modo editar)."""
    from app.ui.widgets.add_word_dialog import AddWordDialog

    _qapp()
    conn = crear_base_temporal(tmp_path / "t.db")
    conn.execute(
        "INSERT INTO word (id, texto, lectura_kana, significado_en, tipo) "
        "VALUES (1, '最幸', 'さいこう', 'super happy', 'n')"
    )
    conn.commit()

    dlg = AddWordDialog(conn)
    dlg.cargar_para_editar(1)
    dlg.txt_significado_es.setPlainText("supervariable")
    assert dlg.btn_ok.isEnabled() is True

    dlg.btn_ok.click()  # clic real, como el usuario

    fila = conn.execute("SELECT significado_es FROM word WHERE id = 1").fetchone()
    assert fila[0] == "supervariable"
    conn.close()


def test_clic_guardar_kanji_actualiza_bd(tmp_path):
    """El clic real en Guardar debe escribir en la BD del kanji."""
    from app.ui.widgets.kanji_edit_dialog import KanjiEditDialog

    _qapp()
    conn = crear_base_temporal(tmp_path / "t.db")
    conn.execute(
        "INSERT INTO kanji (id, caracter, onyomi, significado_es) "
        "VALUES (1, '最', 'サイ', 'lo más')"
    )
    conn.commit()

    dlg = KanjiEditDialog(conn, 1)
    dlg.txt_significado_es.setPlainText("el mejor / más")
    dlg.btn_ok.click()  # clic real

    fila = conn.execute("SELECT significado_es FROM kanji WHERE id = 1").fetchone()
    assert fila[0] == "el mejor / más"
    conn.close()


def test_retraducir_deepl_en_hilo_no_falla(tmp_path):
    """Regresión: el worker de DeepL debe usar conexión propia.

    Antesshareaba la conexión del hilo principal y SQLite lanzaba
    'SQLite objects created in a thread can only be used in that same thread'.
    """
    from app.services.control_traduccion import ControlTraduccion
    from app.services.traduccion_deepl import TraductorDeepL

    _qapp()
    conn = crear_base_temporal(tmp_path / "t.db")
    conn.execute(
        "INSERT INTO word (id, texto, lectura_kana, significado_en, tipo) "
        "VALUES (1, '最幸', 'さいこう', 'super happy', 'n')"
    )
    conn.commit()

    ctrl = ControlTraduccion(
        conn,
        db_path=str(tmp_path / "t.db"),
        deepl=TraductorDeepL(
            conn, traducir_fn=lambda t: "supervariable", limite_mensual=100_000
        ),
    )
    errores = []
    ctrl.error.connect(lambda m: errores.append(m))
    recibidos = []
    ctrl.traduccion_actualizada.connect(lambda w, t: recibidos.append((w, t)))

    hilo = ctrl.lanzar_retranslate_deepl(1)
    for _ in range(100):
        _qapp().processEvents()
        if not hilo.is_alive():
            break
        time.sleep(0.02)
    hilo.join(timeout=10)
    for _ in range(20):
        _qapp().processEvents()
        time.sleep(0.02)

    assert errores == []
    assert recibidos, "la señal de traducción no se emitió"
    assert recibidos[0][1] == "supervariable"
    assert conn.execute(
        "SELECT fuente_es FROM word WHERE id = 1"
    ).fetchone()[0] == "deepl"
    conn.close()


def test_retraducir_ollama_en_hilo_no_falla(tmp_path):
    """Regresión: el worker de Ollama también abre conexión propia."""
    import json

    from app.services.control_traduccion import ControlTraduccion
    from app.services.refinador_ollama import RefinadorOllama

    _qapp()
    conn = crear_base_temporal(tmp_path / "t.db")
    conn.execute(
        "INSERT INTO word (id, texto, lectura_kana, significado_en, tipo) "
        "VALUES (1, '最幸', 'さいこう', 'super happy', 'n')"
    )
    conn.commit()

    ctrl = ControlTraduccion(
        conn,
        db_path=str(tmp_path / "t.db"),
        ollama=RefinadorOllama(
            conn,
            llamar=lambda _p: json.dumps(
                [{"id": 1, "significado_es": "supervariable", "matices": ""}]
            ),
        ),
    )
    errores = []
    ctrl.error.connect(lambda m: errores.append(m))

    hilo = ctrl.lanzar_retranslate_ollama(1, "culturales")
    for _ in range(100):
        _qapp().processEvents()
        if not hilo.is_alive():
            break
        time.sleep(0.02)
    hilo.join(timeout=10)
    for _ in range(20):
        _qapp().processEvents()
        time.sleep(0.02)

    assert errores == []
    assert conn.execute(
        "SELECT fuente_es FROM word WHERE id = 1"
    ).fetchone()[0] == "ollama"
    conn.close()


def test_ventana_recibe_control_traduccion(tmp_path):
    """MainWindow debe usar control_traduccion (no un servicio inexistente)."""
    from app.ui.main_window import MainWindow

    _qapp()
    conn = crear_base_temporal(tmp_path / "t.db")
    conn.execute(
        "INSERT INTO word (id, texto, lectura_kana, significado_en, jlpt, tipo) "
        "VALUES (1, '最幸', 'さいこう', 'super happy', 5, 'n')"
    )
    conn.commit()

    ventana = MainWindow(conn, None)
    # La firma antigua guardaba el servicio en translator_service y dejaba
    # control_traduccion a None, ocultando los botones de re-traducción.
    assert ventana.control_traduccion is None
    assert not hasattr(ventana, "translator_service")
    ventana.close()
    conn.close()


def test_boton_deepl_del_diccionario_llama_al_control(tmp_path):
    """El botón DeepL del diccionario debe delegar en ControlTraduccion."""
    from app.services.control_traduccion import ControlTraduccion
    from app.ui.widgets.dictionary_view import DictionaryView

    _qapp()
    conn = crear_base_temporal(tmp_path / "t.db")
    conn.execute(
        "INSERT INTO word (id, texto, lectura_kana, significado_en, jlpt, tipo) "
        "VALUES (1, '最幸', 'さいこう', 'super happy', 5, 'n')"
    )
    conn.commit()

    ctrl = ControlTraduccion(conn)
    llamadas = []
    ctrl.lanzar_retranslate_deepl = lambda word_id: llamadas.append(("deepl", word_id))
    ctrl.lanzar_retranslate_ollama = lambda word_id, cat: llamadas.append(("ollama", word_id, cat))

    vista = DictionaryView(conn, ctrl)
    vista.results.setCurrentRow(0)
    detalle = vista.detail
    assert detalle.control_traduccion is ctrl
    assert detalle._word_id == 1

    detalle.btn_retraducir_deepl.click()
    detalle.btn_refinar_ollama.click()

    assert ("deepl", 1) in llamadas
    assert any(c[0] == "ollama" and c[1] == 1 for c in llamadas)
    vista.close()
    conn.close()


def test_actualizacion_traduccion_refleja_en_diccionario(tmp_path):
    """La señal de traducción debe actualizar el panel del diccionario."""
    from app.services.control_traduccion import ControlTraduccion
    from app.ui.widgets.dictionary_view import DictionaryView

    _qapp()
    conn = crear_base_temporal(tmp_path / "t.db")
    conn.execute(
        "INSERT INTO word (id, texto, lectura_kana, significado_en, jlpt, tipo) "
        "VALUES (1, '最幸', 'さいこう', 'super happy', 5, 'n')"
    )
    conn.commit()

    ctrl = ControlTraduccion(conn)
    ctrl.lanzar_retranslate_deepl = lambda word_id: None
    vista = DictionaryView(conn, ctrl)
    vista.results.setCurrentRow(0)

    vista.detail.update_translation(1, "supervariable")
    assert vista.detail.meaning_es.toPlainText() == "supervariable"
    vista.close()
    conn.close()
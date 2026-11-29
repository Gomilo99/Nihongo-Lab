"""Pruebas de los créditos completos y el diagnóstico de la build."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import json

from PySide6.QtWidgets import QApplication

from app import version
from app.ui.widgets import about_dialog
from app.ui.widgets.about_dialog import AboutDialog
from tests.conftest import crear_base_temporal


def _dialogo(tmp_path, monkeypatch=None):
    app = QApplication.instance() or QApplication([])
    db_file = tmp_path / "creditos.db"
    conn = crear_base_temporal(db_file)
    conn.execute(
        "INSERT INTO word (id, texto, significado_en) VALUES (1, '学校', 'school')"
    )
    conn.commit()
    dlg = AboutDialog(conn, None)
    return app, conn, dlg


def test_creditos_incluyen_fuentes_licencias_ia_y_privacidad(tmp_path):
    _app, conn, dlg = _dialogo(tmp_path)

    assert [dlg.tabs.tabText(i) for i in range(dlg.tabs.count())] == [
        "Resumen", "Datos y licencias", "Traducción e IA", "Privacidad", "Avisos"
    ]
    assert version.VERSION in dlg.lbl_version.text()
    resumen = dlg.tabs.widget(0).toPlainText()
    assert "Hecho por" in resumen and "Gomilo99" in resumen
    assert "Palabras: 1" in resumen

    fuentes = dlg.tabs.widget(1).toPlainText()
    for nombre in ("JMdict", "KANJIDIC2", "JmdictFurigana", "Tatoeba", "KanjiVG"):
        assert nombre in fuentes
    assert "no son oficiales" in fuentes

    ia = dlg.tabs.widget(2).toPlainText()
    assert "opus-mt-en-es" in ia
    for fuente in ("manual", "deepl", "marianmt"):
        assert fuente in ia

    privacidad = dlg.tabs.widget(3).toPlainText()
    assert "No hay telemetría" in privacidad
    assert "ajustes.json" in privacidad
    assert "EDRDG" in dlg.tabs.widget(4).toPlainText()
    dlg.close()
    conn.close()


def test_diagnostico_no_revela_la_clave_deepl(tmp_path, monkeypatch):
    _app, conn, dlg = _dialogo(tmp_path)
    monkeypatch.setattr(
        about_dialog, "leer_ajuste", lambda clave, *args: "CLAVE-SECRETA-123"
    )

    texto = dlg.diagnostico()

    assert version.VERSION in texto
    assert "Palabras: 1" in texto
    assert "DeepL: clave configurada" in texto
    assert "CLAVE-SECRETA-123" not in texto
    assert "Ollama" in texto and "MarianMT" in texto
    dlg.close()
    conn.close()


def test_dialogo_cliente_no_muestra_conexiones(tmp_path, monkeypatch):
    monkeypatch.setenv("NIHONGO_CLIENTE", "1")
    _app, conn, dlg = _dialogo(tmp_path)

    assert "versión cliente" in dlg.lbl_version.text()
    assert "Ninguna." in dlg.tabs.widget(3).toPlainText()
    assert "no incluido en la versión cliente" in dlg.tabs.widget(2).toPlainText()
    dlg.close()
    conn.close()


def test_ventana_abre_creditos_desde_ajustes(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    from app.ui.main_window import MainWindow

    db_file = tmp_path / "ventana.db"
    conn = crear_base_temporal(db_file)
    abierto = []
    monkeypatch.setattr(AboutDialog, "exec", lambda self: abierto.append(True))
    ventana = MainWindow(conn, None)

    assert ventana.btn_creditos.text() == "Ver créditos completos…"
    ventana.btn_creditos.click()

    assert abierto == [True]
    assert version.VERSION in ventana.windowTitle()
    ventana.close()
    conn.close()


def test_etiqueta_version_usa_build_info(tmp_path, monkeypatch):
    archivo = tmp_path / "build_info.json"
    archivo.write_text(
        json.dumps({"generado_en": "2026-11-28T10:20:30+00:00", "commit": "abc1234"}),
        encoding="utf-8",
    )
    monkeypatch.setattr(version, "ruta_build_info", lambda: archivo)

    assert version.build_info()["commit"] == "abc1234"
    assert "compilada el 2026-11-28" in version.etiqueta_version()

"""Prueba de la barra «Traducir pendientes» del Diccionario."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import time

from PySide6.QtWidgets import QApplication

from app.services.control_traduccion import ControlTraduccion
from app.services.traduccion_marian import TraductorMarian
from app.ui.widgets.traduccion_pendiente import TraduccionPendienteBar
from tests.conftest import crear_base_temporal


def test_barra_traduce_todos_y_actualiza_contador(tmp_path):
    app = QApplication.instance() or QApplication([])
    db_file = tmp_path / "barra.db"
    conn = crear_base_temporal(db_file)
    conn.executemany(
        "INSERT INTO word (id, texto, significado_en) VALUES (?, ?, ?)",
        [(1, "学校", "school"), (2, "先生", "teacher"), (3, "本", "book")],
    )
    conn.commit()
    control = ControlTraduccion(
        conn,
        db_path=str(db_file),
        marian=TraductorMarian(
            conn, traducir_fn=lambda textos: [f"ES:{t}" for t in textos]
        ),
    )
    barra = TraduccionPendienteBar(conn, control)

    assert "3 pendientes" in barra.lbl_pendientes.text()
    assert barra.btn_traducir.isEnabled()

    barra.traducir()
    assert barra.btn_detener.isEnabled()

    limite = time.time() + 5
    while time.time() < limite and barra._en_curso:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()

    assert barra._en_curso is False
    assert "Traducción terminada" in barra.estado.text()
    assert "0 pendientes" in barra.lbl_pendientes.text()
    assert not barra.btn_traducir.isEnabled()
    conn.close()

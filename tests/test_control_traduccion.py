"""Pruebas de `app.services.control_traduccion` con servicios simulados."""

import pytest
from PySide6.QtCore import QCoreApplication

from app.services.control_traduccion import ControlTraduccion
from tests.conftest import crear_base_temporal


class _ServicioBase:
    def __init__(self):
        self.cancelado = False
        self.callback_progreso = None
        self.callback_error = None


class FakeMarian(_ServicioBase):
    def traducir_pendientes(self, limite=1000):
        return 7

    def disponible(self):
        return True


class FakeOllama(_ServicioBase):
    def refinar_lote(self, categoria, tamano_lote=50):
        return 3

    def refinar_palabra(self, _word_id, _categoria):
        return True

    def disponible(self):
        return True


class FakeDeepL:
    ultimo_error = ""
    limite_mensual = 500_000

    def caracteres_usados(self):
        return 12

    def retraducir_palabra(self, _word_id):
        return True


@pytest.fixture(scope="module")
def qapp():
    return QCoreApplication.instance() or QCoreApplication([])


def test_control_ejecuta_pipelines_y_estado(tmp_path, qapp):
    conn = crear_base_temporal(tmp_path / "test.db")
    control = ControlTraduccion(
        conn, marian=FakeMarian(), ollama=FakeOllama(), deepl=FakeDeepL()
    )

    assert control.run_marianmt_pipeline(limite=10) == 7
    assert control.run_ollama_batch_pipeline("verbos", tamano_lote=50) == 3
    assert "DeepL" in control.estado_deepl()
    assert "MarianMT" in control.estado_modelos()


def test_control_retranslate_individual(tmp_path, qapp):
    conn = crear_base_temporal(tmp_path / "test.db")
    conn.execute(
        "INSERT INTO word (id, texto, significado_en) VALUES (1, '学校', 'school')"
    )
    control = ControlTraduccion(
        conn, marian=FakeMarian(), ollama=FakeOllama(), deepl=FakeDeepL()
    )

    assert control.retranslate_word_deepl(1) is True
    assert control.retranslate_word_ollama(1, "culturales") is True

"""Pruebas del mapeo de categorías para el refinado en la ficha de detalle."""

from app.ui.widgets.detail_card import DetailCardView


def test_categoria_sugerida_por_tipo_y_texto():
    sugerir = DetailCardView._categoria_sugerida

    assert sugerir("v5k", "行く") == "verbos"
    assert sugerir("exp", "おはよう") == "idiomas_expresiones"
    assert sugerir("int", "もしもし") == "idiomas_expresiones"
    assert sugerir(None, "ドキドキ") == "onomatopeyas"
    assert sugerir("n", "学校") == "culturales"
    assert sugerir(None, None) == "culturales"

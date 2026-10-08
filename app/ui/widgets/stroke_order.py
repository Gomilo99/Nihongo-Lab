import copy
import xml.etree.ElementTree as ET

from PySide6.QtCore import QByteArray, Qt, QTimer, Signal
from PySide6.QtGui import QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)


class StrokeOrderWidget(QWidget):
    """Reproduce los trazos de un SVG de KanjiVG de forma incremental."""

    finished = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._renderers: list[QSvgRenderer] = []
        self._stroke_count = 0
        self._visible_strokes = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._advance)

        self.setMinimumSize(260, 260)
        self._canvas = _StrokeCanvas(self)
        self._canvas.setMinimumSize(220, 220)

        self._play_button = QPushButton("Reproducir")
        self._play_button.clicked.connect(self.toggle_playback)
        self._step_button = QPushButton("Siguiente trazo")
        self._step_button.clicked.connect(self.step_forward)
        self._reset_button = QPushButton("Reiniciar")
        self._reset_button.clicked.connect(self.reset)
        self._speed = QSlider(Qt.Horizontal)
        self._speed.setRange(1, 10)
        self._speed.setValue(5)
        self._speed.setToolTip("Velocidad de la animación")
        self._status = QLabel("Sin SVG de KanjiVG")

        buttons = QHBoxLayout()
        buttons.addWidget(self._play_button)
        buttons.addWidget(self._step_button)
        buttons.addWidget(self._reset_button)
        buttons.addWidget(QLabel("Velocidad"))
        buttons.addWidget(self._speed)

        layout = QVBoxLayout(self)
        layout.addWidget(self._canvas, 1)
        layout.addLayout(buttons)
        layout.addWidget(self._status)

    def set_svg(self, svg_text: str | None, character: str = "") -> None:
        self._timer.stop()
        self._renderers = _build_stroke_renderers(svg_text)
        self._stroke_count = len(self._renderers)
        self._visible_strokes = 0
        self._canvas.set_renderers(self._renderers, character)
        self._play_button.setText("Reproducir")
        self._status.setText(
            f"{self._stroke_count} trazos" if self._stroke_count else "Sin SVG de KanjiVG"
        )
        self._step_button.setEnabled(bool(self._stroke_count))
        self._reset_button.setEnabled(bool(self._stroke_count))

    def toggle_playback(self) -> None:
        if not self._renderers:
            return
        if self._timer.isActive():
            self._timer.stop()
            self._play_button.setText("Reproducir")
            return
        if self._visible_strokes >= self._stroke_count:
            self._visible_strokes = 0
        self._play_button.setText("Pausar")
        self._timer.start(self._interval())

    def step_forward(self) -> None:
        if not self._renderers:
            return
        self._visible_strokes = min(self._visible_strokes + 1, self._stroke_count)
        self._canvas.set_visible_strokes(self._visible_strokes)
        if self._visible_strokes == self._stroke_count:
            self.finished.emit()

    def reset(self) -> None:
        self._timer.stop()
        self._visible_strokes = 0
        self._canvas.set_visible_strokes(0)
        self._play_button.setText("Reproducir")

    def _advance(self) -> None:
        self.step_forward()
        if self._visible_strokes >= self._stroke_count:
            self._timer.stop()
            self._play_button.setText("Reproducir")

    def _interval(self) -> int:
        return 720 - self._speed.value() * 60


class _StrokeCanvas(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._renderers: list[QSvgRenderer] = []
        self._visible_strokes = 0
        self._character = ""

    def set_renderers(self, renderers: list[QSvgRenderer], character: str) -> None:
        self._renderers = renderers
        self._character = character
        self.update()

    def set_visible_strokes(self, count: int) -> None:
        self._visible_strokes = count
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if not self._renderers:
            painter.drawText(self.rect(), Qt.AlignCenter, self._character or "Kanji")
            return

        target = self.rect().adjusted(14, 14, -14, -14)
        for renderer in self._renderers[: self._visible_strokes]:
            renderer.render(painter, target)


def _build_stroke_renderers(svg_text: str | None) -> list[QSvgRenderer]:
    if not svg_text:
        return []
    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError:
        return []

    paths = [element for element in root.iter() if _local_name(element.tag) == "path"]
    if not paths:
        return []

    renderers = []
    for path in paths:
        svg_root = copy.deepcopy(root)
        for candidate in list(svg_root.iter()):
            if candidate is svg_root:
                continue
            if _local_name(candidate.tag) == "path" and candidate.get("d") != path.get("d"):
                parent = _find_parent(svg_root, candidate)
                if parent is not None:
                    parent.remove(candidate)
        payload = ET.tostring(svg_root, encoding="utf-8")
        renderer = QSvgRenderer(QByteArray(payload))
        if renderer.isValid():
            renderers.append(renderer)
    return renderers


def _find_parent(root: ET.Element, child: ET.Element) -> ET.Element | None:
    for parent in root.iter():
        if child in list(parent):
            return parent
    return None


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]

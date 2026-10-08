import math

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QBrush, QPen, QPainter
from PySide6.QtWidgets import (
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsLineItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QComboBox,
    QVBoxLayout,
    QWidget,
)


LEVEL_COLORS = {
    5: "#4f9d69",
    4: "#4385c5",
    3: "#c69a2b",
    2: "#d97732",
    1: "#b94b65",
}


class KanjiGraphView(QWidget):
    """Ficha de kanji con palabras y oraciones donde aparece."""

    word_selected = Signal(int)
    back_requested = Signal()

    def __init__(self, db_conn, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
        self._kanji_id = None
        self._scene = QGraphicsScene(self)
        self._view = QGraphicsView(self._scene)
        self._view.setRenderHint(QPainter.Antialiasing)
        self._view.setDragMode(QGraphicsView.ScrollHandDrag)
        self._view.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self._view.setMinimumSize(520, 420)

        self._title = QLabel("Selecciona un kanji")
        self._title.setProperty("class", "KanjiGraphTitle")
        self._title.setAlignment(Qt.AlignCenter)
        self._summary = QLabel()
        self._summary.setWordWrap(True)
        self._level_filter = QComboBox()
        self._level_filter.addItems(["Todos", "N5", "N4", "N3", "N2", "N1", "Sin nivel"])
        self._level_filter.currentTextChanged.connect(lambda: self._populate_word_list(self._kanji_id))
        self._word_list = QListWidget()
        self._word_list.setToolTip("Palabras relacionadas, agrupadas por nivel JLPT")
        self._word_list.itemClicked.connect(self._word_item_clicked)
        self._phrase_list = QListWidget()
        self._phrase_list.setToolTip("Oraciones guardadas que contienen palabras con este kanji")
        self._hint = QLabel("Selecciona una palabra para abrir su ficha de detalle.")
        self._back = QPushButton("Volver al aleatorizador")
        self._back.clicked.connect(self.back_requested.emit)

        info = QVBoxLayout()
        info.addWidget(self._title)
        info.addWidget(self._summary)
        info.addWidget(QLabel("Nivel JLPT"))
        info.addWidget(self._level_filter)
        info.addWidget(self._word_list, 1)
        info.addWidget(QLabel("Oraciones"))
        info.addWidget(self._phrase_list, 1)
        info.addStretch()
        info.addWidget(self._hint)
        info.addWidget(self._back)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.addLayout(info, 1)

    def show_kanji(self, kanji_id: int) -> None:
        row = self.db_conn.execute("SELECT * FROM kanji WHERE id = ?", (kanji_id,)).fetchone()
        if not row:
            self._title.setText("Kanji no encontrado")
            self._summary.clear()
            self._scene.clear()
            return
        self._kanji_id = kanji_id
        self._title.setText(row["caracter"])
        details = [
            f"Significado: {row['significado_es'] or row['significado_en'] or 'Pendiente'}",
            f"Onyomi: {row['onyomi'] or '—'}",
            f"Kunyomi: {row['kunyomi'] or '—'}",
            f"Trazos: {row['trazos'] or '—'}   JLPT: {('N' + str(row['jlpt'])) if row['jlpt'] else '—'}",
        ]
        self._summary.setText("\n".join(details))
        self._populate_word_list(kanji_id)
        self._populate_phrase_list(kanji_id)

    def show_word(self, word_id: int) -> None:
        row = self.db_conn.execute(
            "SELECT kanji_id FROM word_kanji WHERE word_id = ? ORDER BY posicion LIMIT 1",
            (word_id,),
        ).fetchone()
        if row:
            self.show_kanji(row["kanji_id"])

    def wheelEvent(self, event) -> None:
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self._view.scale(factor, factor)
        event.accept()

    def _draw_graph(self, kanji_row) -> None:
        self._scene.clear()
        center = _GraphNode(kanji_row["caracter"], "#e03c31", None, True)
        center.setPos(0, 0)
        self._scene.addItem(center)

        words = self.db_conn.execute(
            """
            SELECT w.id, w.texto, w.jlpt
            FROM word w
            JOIN word_kanji wk ON wk.word_id = w.id
            WHERE wk.kanji_id = ?
            ORDER BY CASE WHEN w.jlpt IS NULL THEN 99 ELSE w.jlpt END, w.texto
            LIMIT 80
            """,
            (kanji_row["id"],),
        ).fetchall()

        radius = max(210, 42 * math.sqrt(max(len(words), 1)))
        for index, word in enumerate(words):
            angle = (2 * math.pi * index) / max(len(words), 1)
            color = LEVEL_COLORS.get(word["jlpt"], "#777777")
            node = _GraphNode(word["texto"], color, word["id"])
            node.setPos(math.cos(angle) * radius, math.sin(angle) * radius)
            node.word_double_clicked = self._word_double_clicked
            self._scene.addItem(node)
            edge = _GraphEdge(center, node)
            edge.setPen(QPen(QColor("#b8b1a7"), 1.2))
            edge.setZValue(-1)
            self._scene.addItem(edge)
        self._scene.setSceneRect(-radius - 130, -radius - 130, 2 * radius + 260, 2 * radius + 260)
        self._view.fitInView(self._scene.sceneRect(), Qt.KeepAspectRatio)

    def _populate_word_list(self, kanji_id: int | None) -> None:
        if kanji_id is None:
            return
        self._word_list.clear()
        selected = self._level_filter.currentText()
        params = [kanji_id]
        level_clause = ""
        if selected.startswith("N"):
            level_clause = " AND w.jlpt = ?"
            params.append(int(selected[1]))
        elif selected == "Sin nivel":
            level_clause = " AND w.jlpt IS NULL"
        rows = self.db_conn.execute(
            f"""
            SELECT w.id, w.texto, w.lectura_kana, w.significado_es,
                   w.significado_en, w.jlpt
            FROM word w JOIN word_kanji wk ON wk.word_id = w.id
            WHERE wk.kanji_id = ?{level_clause}
            ORDER BY CASE WHEN w.jlpt IS NULL THEN 99 ELSE w.jlpt END, w.lectura_kana, w.texto
            """,
            params,
        ).fetchall()
        for word in rows:
            level = f"N{word['jlpt']}" if word["jlpt"] else "Sin nivel"
            meaning = word["significado_es"] or word["significado_en"] or "Traducción pendiente"
            item = QListWidgetItem(
                f"{word['texto']}   |   {word['lectura_kana'] or '—'}   |   {meaning}   |   {level}"
            )
            item.setData(Qt.UserRole, word["id"])
            self._word_list.addItem(item)

    def _word_item_clicked(self, item: QListWidgetItem) -> None:
        word_id = item.data(Qt.UserRole)
        if word_id is not None:
            self.word_selected.emit(word_id)

    def _populate_phrase_list(self, kanji_id: int) -> None:
        self._phrase_list.clear()
        rows = self.db_conn.execute(
            """
            SELECT DISTINCT o.texto_ja, o.traduccion_es
            FROM oracion o
            JOIN oracion_word ow ON ow.oracion_id = o.id
            JOIN word_kanji wk ON wk.word_id = ow.word_id
            WHERE wk.kanji_id = ?
            ORDER BY o.fecha DESC
            LIMIT 200
            """,
            (kanji_id,),
        ).fetchall()
        for row in rows:
            translation = f" — {row['traduccion_es']}" if row["traduccion_es"] else ""
            self._phrase_list.addItem(f"{row['texto_ja']}{translation}")
        if not rows:
            self._phrase_list.addItem("No hay oraciones guardadas con este kanji.")

    def _word_double_clicked(self, word_id: int) -> None:
        self.show_word(word_id)


class _GraphNode(QGraphicsEllipseItem):
    def __init__(self, label: str, color: str, word_id: int | None, is_center=False):
        diameter = 112 if is_center else 92
        super().__init__(-diameter / 2, -diameter / 2, diameter, diameter)
        self.word_id = word_id
        self.word_double_clicked = None
        self._edges = []
        self.setBrush(QBrush(QColor(color)))
        self.setPen(QPen(QColor("#ffffff"), 2))
        self.setFlag(QGraphicsItem.ItemIsMovable, not is_center)
        self.setFlag(QGraphicsItem.ItemSendsGeometryChanges, not is_center)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setCursor(Qt.OpenHandCursor if not is_center else Qt.ArrowCursor)
        text = QGraphicsSimpleTextItem(label, self)
        text.setBrush(QBrush(QColor("#ffffff")))
        text.setPos(-text.boundingRect().width() / 2, -text.boundingRect().height() / 2)

    def mouseDoubleClickEvent(self, event) -> None:
        if self.word_id is not None and self.word_double_clicked:
            self.word_double_clicked(self.word_id)
        super().mouseDoubleClickEvent(event)

    def itemChange(self, change, value):
        result = super().itemChange(change, value)
        if change == QGraphicsItem.ItemPositionHasChanged:
            for edge in self._edges:
                edge.update_line()
        return result


class _GraphEdge(QGraphicsLineItem):
    def __init__(self, source: _GraphNode, target: _GraphNode):
        super().__init__()
        self.source = source
        self.target = target
        source._edges.append(self)
        target._edges.append(self)
        self.update_line()

    def update_line(self) -> None:
        self.setLine(self.source.x(), self.source.y(), self.target.x(), self.target.y())

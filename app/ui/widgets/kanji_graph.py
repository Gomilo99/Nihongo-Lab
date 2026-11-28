from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QComboBox,
    QVBoxLayout,
    QWidget,
)

from app.ui.widgets.kanji_edit_dialog import KanjiEditDialog


class KanjiGraphView(QWidget):
    """Ficha de kanji con palabras y oraciones donde aparece."""

    word_selected = Signal(int)
    back_requested = Signal()
    edit_requested = Signal(int)  # Emite kanji_id para editar

    def __init__(self, db_conn, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
        self._kanji_id = None

        self._title = QLabel("Selecciona un kanji")
        self._title.setProperty("class", "KanjiGraphTitle")
        self._title.setAlignment(Qt.AlignCenter)
        self._title.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self._summary = QLabel()
        self._summary.setWordWrap(True)
        self._summary.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self._level_filter = QComboBox()
        self._level_filter.addItems(["Todos", "N5", "N4", "N3", "N2", "N1", "Sin nivel"])
        self._level_filter.currentTextChanged.connect(lambda: self._populate_word_list(self._kanji_id))
        self._word_list = QListWidget()
        self._word_list.setToolTip("Palabras relacionadas, agrupadas por nivel JLPT")
        self._word_list.itemClicked.connect(self._word_item_clicked)
        self._phrase_list = QListWidget()
        self._phrase_list.setToolTip("Oraciones guardadas que contienen palabras con este kanji")
        self._hint = QLabel("Selecciona una palabra para abrir su ficha de detalle.")

        # Botones
        btn_row = QHBoxLayout()
        self._btn_editar = QPushButton("Editar kanji")
        self._btn_editar.setToolTip("Editar este kanji")
        self._btn_editar.clicked.connect(self._editar_kanji)
        self._btn_editar.setFixedWidth(120)
        self._btn_editar.setEnabled(False)
        btn_row.addWidget(self._btn_editar)

        self._back = QPushButton("Volver")
        self._back.clicked.connect(self.back_requested.emit)
        btn_row.addWidget(self._back)
        btn_row.addStretch()

        info = QVBoxLayout()
        info.addWidget(self._title)
        info.addWidget(self._summary)
        info.addLayout(btn_row)
        info.addWidget(QLabel("Nivel JLPT"))
        info.addWidget(self._level_filter)
        info.addWidget(self._word_list, 1)
        info.addWidget(QLabel("Oraciones"))
        info.addWidget(self._phrase_list, 1)
        info.addStretch()
        info.addWidget(self._hint)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.addLayout(info, 1)

    def show_kanji(self, kanji_id: int) -> None:
        row = self.db_conn.execute("SELECT * FROM kanji WHERE id = ?", (kanji_id,)).fetchone()
        if not row:
            self._kanji_id = None
            self._title.setText("Kanji no encontrado")
            self._summary.clear()
            self._word_list.clear()
            self._phrase_list.clear()
            self._btn_editar.setEnabled(False)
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
        self._btn_editar.setEnabled(True)
        self._populate_word_list(kanji_id)
        self._populate_phrase_list(kanji_id)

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

    def _editar_kanji(self):
        """Abre el diálogo para editar el kanji actual."""
        if self._kanji_id is None:
            return
        dialog = KanjiEditDialog(self.db_conn, self._kanji_id, self)
        dialog.kanji_guardado.connect(lambda _: self.show_kanji(self._kanji_id))
        dialog.exec()

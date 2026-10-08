from html import escape

from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QLineEdit,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from app.data.db import registrar_palabra_consultada


LEVEL_COLORS = {5: "#4f9d69", 4: "#4385c5", 3: "#c69a2b", 2: "#d97732", 1: "#b94b65"}


def _a_hiragana(texto: str) -> str:
    try:
        import jaconv
        return jaconv.alphabet2kana(texto)
    except ImportError:
        return texto


class DictionaryView(QWidget):
    word_selected = Signal(int)

    def __init__(self, db_conn, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
        self._rows = {}

        self.mode = QComboBox()
        self.mode.addItems(["Japonés", "Inglés"])
        self.search = QLineEdit()
        self.search.setPlaceholderText("Escribe una palabra, romaji, kana o significado...")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        self.mode.currentTextChanged.connect(lambda: self.refresh(self.search.text()))

        self.results = QListWidget()
        self.results.setSelectionMode(QAbstractItemView.SingleSelection)
        self.results.setSpacing(6)
        self.results.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.results.itemClicked.connect(self._show_selected)
        self.results.itemDoubleClicked.connect(self._open_selected)

        self.result_status = QLabel()
        self.detail = _DictionaryDetail()

        toolbar = QHBoxLayout()
        toolbar.addWidget(self.mode)
        toolbar.addWidget(self.search, 1)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addLayout(toolbar)
        left_layout.addWidget(self.result_status)
        left_layout.addWidget(self.results, 1)

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(left)
        splitter.addWidget(self.detail)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 3)
        splitter.setSizes([390, 650])

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        title = QLabel("Diccionario")
        title.setProperty("class", "Title")
        subtitle = QLabel("Selecciona una entrada para consultar su ficha completa.")
        subtitle.setProperty("class", "Secondary")
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(splitter, 1)
        self.refresh()

    def refresh(self, text=""):
        value = text.strip()
        pattern = f"%{value}%"
        if value:
            if self.mode.currentText() == "Japonés":
                kana = _a_hiragana(value)
                rows = self.db_conn.execute(
                    """
                    SELECT w.id, w.texto, w.lectura_kana, w.romaji,
                           w.significado_es, w.significado_en, w.jlpt, w.tipo
                    FROM word w
                    WHERE w.texto LIKE ? OR w.lectura_kana LIKE ? OR w.romaji LIKE ?
                    ORDER BY CASE WHEN substr(w.lectura_kana, 1, 1) = substr(?, 1, 1)
                                  THEN 0 ELSE 1 END,
                             w.lectura_kana, w.texto LIMIT 500
                    """,
                    (pattern, f"%{kana}%", pattern, kana),
                ).fetchall()
            else:
                rows = self.db_conn.execute(
                    """
                    SELECT w.id, w.texto, w.lectura_kana, w.romaji,
                           w.significado_es, w.significado_en, w.jlpt, w.tipo
                    FROM word w
                    WHERE w.significado_en LIKE ? OR w.significado_es LIKE ?
                       OR w.texto LIKE ? OR w.romaji LIKE ?
                    ORDER BY CASE WHEN w.significado_en LIKE ? THEN 0 ELSE 1 END,
                             w.significado_en, w.texto LIMIT 500
                    """,
                    (pattern, pattern, pattern, pattern, pattern),
                ).fetchall()
        else:
            rows = self.db_conn.execute(
                """
                SELECT w.id, w.texto, w.lectura_kana, w.romaji,
                       w.significado_es, w.significado_en, w.jlpt, w.tipo
                FROM word w LEFT JOIN historial_busqueda h ON h.word_id = w.id
                ORDER BY h.ultima_vez IS NULL, h.ultima_vez DESC,
                         w.lectura_kana, w.texto LIMIT 500
                """
            ).fetchall()

        self._rows = {row["id"]: row for row in rows}
        self.results.clear()
        for row in rows:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, row["id"])
            item.setSizeHint(QSize(0, 78))
            self.results.addItem(item)
            self.results.setItemWidget(item, _WordResultCard(row))
        self.result_status.setText(f"{len(rows)} resultados · doble clic para abrir la ficha")
        if rows:
            self.results.setCurrentRow(0)
            self._show_selected(self.results.item(0))
        else:
            self.detail.clear()

    def _show_selected(self, item):
        word_id = item.data(Qt.UserRole)
        row = self._rows.get(word_id)
        if row:
            self.detail.show_row(row)

    def _open_selected(self, item):
        word_id = item.data(Qt.UserRole)
        registrar_palabra_consultada(self.db_conn, word_id)
        self.word_selected.emit(word_id)


class _WordResultCard(QFrame):
    def __init__(self, row, parent=None):
        super().__init__(parent)
        self.setProperty("class", "DictionaryResult")
        level = f"N{row['jlpt']}" if row["jlpt"] else "Sin nivel"
        color = LEVEL_COLORS.get(row["jlpt"], "#777777")
        meaning = row["significado_es"] or row["significado_en"] or "Traducción pendiente"

        word = QLabel(row["texto"])
        word.setProperty("class", "ResultWord")
        reading = QLabel(f"{row['lectura_kana'] or '—'}  ·  {row['romaji'] or '—'}")
        reading.setProperty("class", "ResultReading")
        meaning_label = QLabel(meaning)
        meaning_label.setProperty("class", "ResultMeaning")
        meaning_label.setWordWrap(False)
        badge = QLabel(level)
        badge.setStyleSheet(f"background-color: {color}; color: white; padding: 3px 7px; border-radius: 9px;")

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.addWidget(word)
        top.addStretch()
        top.addWidget(badge)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.addLayout(top)
        layout.addWidget(reading)
        layout.addWidget(meaning_label)


class _DictionaryDetail(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setProperty("class", "DictionaryDetail")
        self.word = QLabel()
        self.word.setProperty("class", "DictionaryWord")
        self.word.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.reading = QLabel()
        self.reading.setProperty("class", "DictionaryReading")
        self.reading.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.level = QLabel()
        self.meaning_es = QTextBrowser()
        self.meaning_en = QTextBrowser()
        for browser in (self.meaning_es, self.meaning_en):
            browser.setOpenExternalLinks(False)
            browser.setReadOnly(True)
            browser.setMinimumHeight(100)
        self.tags = QLabel()
        self.tags.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.status = QLabel()
        self.copy_button = QPushButton("Copiar palabra")
        self.copy_button.clicked.connect(self._copy_word)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.addWidget(self.word)
        layout.addWidget(self.reading)
        layout.addWidget(self.level)
        layout.addWidget(QLabel("Español"))
        layout.addWidget(self.meaning_es)
        layout.addWidget(QLabel("English"))
        layout.addWidget(self.meaning_en)
        layout.addWidget(self.tags)
        layout.addWidget(self.copy_button, 0, Qt.AlignLeft)
        layout.addWidget(self.status)
        layout.addStretch()
        self._current_word = ""

    def show_row(self, row):
        self._current_word = row["texto"]
        self.word.setText(row["texto"])
        self.reading.setText(f"{row['lectura_kana'] or '—'}  ·  {row['romaji'] or '—'}")
        level = f"N{row['jlpt']}" if row["jlpt"] else "Sin nivel JLPT"
        self.level.setText(f"{level}  ·  {row['tipo'] or 'Tipo no indicado'}")
        self.meaning_es.setPlainText(row["significado_es"] or "Traducción pendiente")
        self.meaning_en.setPlainText(row["significado_en"] or "Sin definición inglesa")
        self.tags.setText("Consulta la ficha para gestionar tags y listas.")
        self.status.clear()

    def clear(self):
        self.word.clear()
        self.reading.clear()
        self.level.clear()
        self.meaning_es.clear()
        self.meaning_en.clear()
        self.tags.clear()
        self._current_word = ""

    def _copy_word(self):
        if self._current_word:
            QApplication.clipboard().setText(self._current_word)
            self.status.setText("Palabra copiada.")

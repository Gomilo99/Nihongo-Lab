from html import escape

from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QLineEdit,
    QPushButton,
    QSpinBox,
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
        self.max_chars = QSpinBox()
        self.max_chars.setRange(0, 30)
        self.max_chars.setSpecialValueText("Cualquiera")
        self.max_chars.valueChanged.connect(lambda: self.refresh(self.search.text()))
        self.jlpt_filter = QComboBox()
        self.jlpt_filter.addItems(["Todos", "N5", "N4", "N3", "N2", "N1", "Sin nivel"])
        self.jlpt_filter.currentTextChanged.connect(lambda: self.refresh(self.search.text()))
        self.type_filter = QComboBox()
        self.type_filter.addItem("Todos")
        types = self.db_conn.execute(
            "SELECT DISTINCT tipo FROM word WHERE tipo IS NOT NULL AND tipo != '' ORDER BY tipo LIMIT 100"
        ).fetchall()
        self.type_filter.addItems([row[0] for row in types])
        self.type_filter.currentTextChanged.connect(lambda: self.refresh(self.search.text()))
        self.initial_filter = QComboBox()
        self.initial_filter.addItems(["Todas", "A", "K", "S", "T", "N", "H", "M", "Y", "R", "W"])
        self.initial_filter.currentTextChanged.connect(lambda: self.refresh(self.search.text()))
        self.more_button = QPushButton("Mostrar más")
        self.more_button.clicked.connect(self._show_more)
        self._limit = 500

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

        self.sort_order = QComboBox()
        self.sort_order.addItems(["Recientes primero", "Lectura A→Z", "Nivel JLPT (N5→N1)", "Nivel JLPT (N1→N5)", "Palabra A→Z"])
        self.sort_order.currentTextChanged.connect(lambda: self.refresh(self.search.text()))

        filters = QFormLayout()
        filters.addRow("Máx. caracteres", self.max_chars)
        filters.addRow("JLPT", self.jlpt_filter)
        filters.addRow("Tipo", self.type_filter)
        filters.addRow("Fila", self.initial_filter)
        filters.addRow("Ordenar", self.sort_order)
        self.filters_panel = QWidget()
        self.filters_panel.setLayout(filters)
        self.filters_button = QPushButton("Filtros")
        self.filters_button.setCheckable(True)
        self.filters_button.setChecked(False)
        self.filters_button.toggled.connect(self.filters_panel.setVisible)
        self.filters_panel.setVisible(False)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addLayout(toolbar)
        left_layout.addWidget(self.filters_button)
        left_layout.addWidget(self.filters_panel)
        left_layout.addWidget(self.result_status)
        left_layout.addWidget(self.results, 1)
        left_layout.addWidget(self.more_button)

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
        conditions = []
        params = []
        if value:
            if self.mode.currentText() == "Japonés":
                kana = _a_hiragana(value)
                conditions.append("(w.texto LIKE ? OR w.lectura_kana LIKE ? OR w.romaji LIKE ?)")
                params.extend((pattern, f"%{kana}%", pattern))
            else:
                conditions.append("(w.significado_en LIKE ? OR w.significado_es LIKE ? OR w.texto LIKE ? OR w.romaji LIKE ?)")
                params.extend((pattern, pattern, pattern, pattern))
        else:
            pass

        if self.max_chars.value():
            conditions.append("length(w.texto) <= ?")
            params.append(self.max_chars.value())
        if self.jlpt_filter.currentText().startswith("N"):
            conditions.append("w.jlpt = ?")
            params.append(int(self.jlpt_filter.currentText()[1]))
        elif self.jlpt_filter.currentText() == "Sin nivel":
            conditions.append("w.jlpt IS NULL")
        if self.type_filter.currentText() != "Todos":
            conditions.append("w.tipo = ?")
            params.append(self.type_filter.currentText())
        initial_group = {
            "A": "あいうえお", "K": "かきくけこがぎぐげご",
            "S": "さしすせそざじずぜぞ", "T": "たちつてとだぢづでど",
            "N": "なにぬねの", "H": "はひふへほばびぶべぼぱぴぷぺぽ",
            "M": "まみむめも", "Y": "やゆよ", "R": "らりるれろ",
            "W": "わをん",
        }.get(self.initial_filter.currentText())
        if initial_group:
            placeholders = ",".join("?" for _ in initial_group)
            conditions.append(f"substr(w.lectura_kana, 1, 1) IN ({placeholders})")
            params.extend(initial_group)

        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        sort_map = {
            "Recientes primero": "h.ultima_vez IS NULL, h.ultima_vez DESC, w.lectura_kana, w.texto",
            "Lectura A→Z": "w.lectura_kana ASC, w.texto ASC",
            "Nivel JLPT (N5→N1)": "CASE WHEN w.jlpt IS NULL THEN 99 ELSE w.jlpt END DESC, w.lectura_kana",
            "Nivel JLPT (N1→N5)": "CASE WHEN w.jlpt IS NULL THEN 99 ELSE w.jlpt END ASC, w.lectura_kana",
            "Palabra A→Z": "w.texto ASC, w.lectura_kana ASC",
        }
        order_by = sort_map.get(self.sort_order.currentText(), "h.ultima_vez IS NULL, h.ultima_vez DESC, w.lectura_kana, w.texto")
        params.append(self._limit)
        rows = self.db_conn.execute(
            f"""
            SELECT w.id, w.texto, w.lectura_kana, w.romaji,
                   w.significado_es, w.significado_en, w.jlpt, w.tipo
            FROM word w LEFT JOIN historial_busqueda h ON h.word_id = w.id
            {where}
            ORDER BY {order_by} LIMIT ?
            """,
            params,
        ).fetchall()

        self._rows = {row["id"]: row for row in rows}
        self.results.clear()
        for row in rows:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, row["id"])
            item.setSizeHint(QSize(0, 112))
            self.results.addItem(item)
            self.results.setItemWidget(item, _WordResultCard(row))
        self.result_status.setText(f"{len(rows)} resultados cargados · doble clic para abrir la ficha")
        self.more_button.setEnabled(len(rows) >= self._limit)
        if rows:
            self.results.setCurrentRow(0)
            self._show_selected(self.results.item(0))
        else:
            self.detail.clear()

    def _show_more(self):
        self._limit += 500
        self.refresh(self.search.text())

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
        word.setWordWrap(True)
        word.setMinimumHeight(30)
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
        self.word.setWordWrap(True)
        self.word.setMinimumHeight(52)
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

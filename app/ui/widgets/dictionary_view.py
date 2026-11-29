from html import escape

from PySide6.QtCore import Qt, Signal, QSize, QTimer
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
from app.entorno import en_modo_cliente
from app.ui.widgets.add_word_dialog import AddWordDialog
from app.ui.widgets.cards import ROW_ROLE, WORD_CARD_HEIGHT, WordCardDelegate
from app.ui.widgets.traduccion_pendiente import TraduccionPendienteBar
from app.services.control_traduccion import ControlTraduccion


LEVEL_COLORS = {5: "#4f9d69", 4: "#4385c5", 3: "#c69a2b", 2: "#d97732", 1: "#b94b65"}


def _a_hiragana(texto: str) -> str:
    try:
        import jaconv
        return jaconv.alphabet2kana(texto)
    except ImportError:
        return texto


class DictionaryView(QWidget):
    word_selected = Signal(int)

    def __init__(self, db_conn, control_traduccion=None, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
        self.control_traduccion = control_traduccion
        self._rows = {}

        self.mode = QComboBox()
        self.mode.addItems(["Japonés", "Inglés"])
        self.search = QLineEdit()
        self.search.setPlaceholderText("Escribe una palabra, romaji, kana o significado...")
        self.search.setClearButtonEnabled(True)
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

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(220)
        self._debounce.timeout.connect(lambda: self.refresh(self.search.text()))
        self.search.textChanged.connect(lambda _: self._debounce.start())

        self.results = QListWidget()
        self.results.setSelectionMode(QAbstractItemView.SingleSelection)
        self.results.setSpacing(6)
        self.results.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.results.setItemDelegate(WordCardDelegate(WORD_CARD_HEIGHT))
        self.results.itemClicked.connect(self._show_selected)
        self.results.itemDoubleClicked.connect(self._open_selected)

        self.result_status = QLabel()
        self.bar_traduccion = TraduccionPendienteBar(
            self.db_conn, self.control_traduccion, self
        )
        self.bar_traduccion.traduccion_finalizada.connect(
            self._on_traduccion_finalizada
        )
        self.bar_traduccion.setVisible(
            self.control_traduccion is not None and not en_modo_cliente()
        )
        self.detail = _DictionaryDetail(control_traduccion=self.control_traduccion)

        toolbar = QHBoxLayout()
        toolbar.addWidget(self.mode)
        toolbar.addWidget(self.search, 1)

        self.btn_editar_palabra = QPushButton("Editar seleccionada")
        self.btn_editar_palabra.setToolTip("Editar palabra seleccionada (Ctrl+E)")
        self.btn_editar_palabra.clicked.connect(self._editar_seleccionada)
        self.btn_editar_palabra.setEnabled(False)
        toolbar.addWidget(self.btn_editar_palabra)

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
        left_layout.addWidget(self.bar_traduccion)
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

        # Atajo Ctrl+E para editar
        from PySide6.QtGui import QShortcut, QKeySequence
        shortcut_editar = QShortcut(QKeySequence("Ctrl+E"), self)
        shortcut_editar.setContext(Qt.WidgetWithChildrenShortcut)
        shortcut_editar.activated.connect(self._editar_seleccionada)

        self.refresh()

    def refresh(self, text=""):
        value = text.strip()
        pattern = f"%{value}%"
        conditions = []
        params = []
        search_fields = []
        if value:
            if self.mode.currentText() == "Japonés":
                kana = _a_hiragana(value)
                conditions.append("(w.texto LIKE ? OR w.lectura_kana LIKE ? OR w.romaji LIKE ?)")
                params.extend((pattern, f"%{kana}%", pattern))
                search_fields = [("w.texto", value), ("w.lectura_kana", kana), ("w.romaji", value)]
            else:
                conditions.append("(w.significado_en LIKE ? OR w.significado_es LIKE ? OR w.texto LIKE ? OR w.romaji LIKE ?)")
                params.extend((pattern, pattern, pattern, pattern))
                search_fields = [
                    ("w.significado_en", value),
                    ("w.significado_es", value),
                    ("w.texto", value),
                    ("w.romaji", value),
                ]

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
            "Nivel JLPT (N5→N1)": "w.jlpt IS NULL, w.jlpt DESC, w.lectura_kana",
            "Nivel JLPT (N1→N5)": "w.jlpt IS NULL, w.jlpt ASC, w.lectura_kana",
            "Palabra A→Z": "w.texto ASC, w.lectura_kana ASC",
        }
        order_by = sort_map.get(self.sort_order.currentText(), "h.ultima_vez IS NULL, h.ultima_vez DESC, w.lectura_kana, w.texto")
        if search_fields:
            exact = " OR ".join(f"{col} = ?" for col, _ in search_fields)
            prefix = " OR ".join(f"{col} LIKE ?" for col, _ in search_fields)
            relevance = f"CASE WHEN {exact} THEN 0 WHEN {prefix} THEN 1 ELSE 2 END"
            for _, match in search_fields:
                params.append(match)
            for _, match in search_fields:
                params.append(f"{match}%")
            order_by = f"{relevance}, w.jlpt IS NULL, {order_by}"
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
            item.setData(ROW_ROLE, dict(row))
            item.setSizeHint(QSize(0, WORD_CARD_HEIGHT))
            self.results.addItem(item)
        self.result_status.setText(f"{len(rows)} resultados cargados · doble clic para abrir la ficha")
        self.more_button.setEnabled(len(rows) >= self._limit)
        if rows:
            self.results.setCurrentRow(0)
            self._show_selected(self.results.item(0))
        else:
            self.detail.clear()
            self.btn_editar_palabra.setEnabled(False)

    def _show_more(self):
        self._limit += 500
        self.refresh(self.search.text())

    def _editar_seleccionada(self):
        item = self.results.currentItem()
        if not item:
            return
        word_id = item.data(Qt.UserRole)
        if word_id is None:
            return
        dialog = AddWordDialog(self.db_conn, self)
        dialog.cargar_para_editar(word_id)
        dialog.palabra_guardada.connect(self._on_palabra_guardada)
        dialog.exec()

    def _on_palabra_guardada(self, word_id: int):
        # Recargar resultados para mostrar la nueva palabra
        self.refresh(self.search.text())
        # Seleccionar la nueva palabra en la lista
        for i in range(self.results.count()):
            item = self.results.item(i)
            if item.data(Qt.UserRole) == word_id:
                self.results.setCurrentItem(item)
                self._show_selected(item)
                break

    def _show_selected(self, item):
        if item is None:
            self.detail.clear()
            self.btn_editar_palabra.setEnabled(False)
            return
        word_id = item.data(Qt.UserRole)
        row = self._rows.get(word_id)
        if row:
            self.detail.show_row(row)
        # Habilitar botón editar cuando hay selección
        self.btn_editar_palabra.setEnabled(True)

    def _open_selected(self, item):
        if item is None:
            return
        word_id = item.data(Qt.UserRole)
        if word_id is None:
            return
        registrar_palabra_consultada(self.db_conn, word_id)
        self.word_selected.emit(word_id)

    def _on_traduccion_finalizada(self, guardadas: int):
        """Refresca los resultados para mostrar las traducciones ya guardadas."""
        self.refresh(self.search.text())

    def actualizar_fila_traduccion(self, word_id: int, translation: str):
        """Actualiza la fila cacheada y la tarjeta si `word_id` está cargado."""
        self.detail.update_translation(word_id, translation)
        self.bar_traduccion.actualizar()
        fila = self.db_conn.execute(
            "SELECT id, texto, lectura_kana, romaji, jlpt, tipo, "
            "significado_es, significado_en FROM word WHERE id = ?",
            (word_id,),
        ).fetchone()
        if fila is None:
            return
        if word_id in self._rows:
            self._rows[word_id] = fila
        for i in range(self.results.count()):
            item = self.results.item(i)
            if item.data(Qt.UserRole) == word_id:
                item.setData(ROW_ROLE, dict(fila))
                if item is self.results.currentItem():
                    self.detail.show_row(fila)
                break


class _DictionaryDetail(QFrame):
    def __init__(self, parent=None, control_traduccion=None):
        super().__init__(parent)
        self.control_traduccion = control_traduccion
        self._word_id = None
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

        # Botones de re-traducción (DeepL / Ollama)
        self.btn_retraducir_deepl = QPushButton("Re-traducir (DeepL)")
        self.btn_retraducir_deepl.clicked.connect(self._retraducir_deepl)
        self.combo_categoria = QComboBox()
        self.combo_categoria.addItem("Verbos", "verbos")
        self.combo_categoria.addItem("Idiomas y expresiones", "idiomas_expresiones")
        self.combo_categoria.addItem("Culturales", "culturales")
        self.combo_categoria.addItem("Onomatopeyas", "onomatopeyas")
        self.btn_refinar_ollama = QPushButton("Refinar (Ollama)")
        self.btn_refinar_ollama.clicked.connect(self._refinar_ollama)

        self.precision_row = QWidget()
        precision_layout = QHBoxLayout(self.precision_row)
        precision_layout.setContentsMargins(0, 0, 0, 0)
        precision_layout.addWidget(self.btn_retraducir_deepl)
        precision_layout.addWidget(self.combo_categoria)
        precision_layout.addWidget(self.btn_refinar_ollama)
        self.precision_row.setVisible(False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.addWidget(self.word)
        layout.addWidget(self.reading)
        layout.addWidget(self.level)
        layout.addWidget(QLabel("Español"))
        layout.addWidget(self.meaning_es)
        layout.addWidget(self.precision_row)
        layout.addWidget(QLabel("English"))
        layout.addWidget(self.meaning_en)
        layout.addWidget(self.tags)
        layout.addWidget(self.copy_button, 0, Qt.AlignLeft)
        layout.addWidget(self.status)
        layout.addStretch()
        self._current_word = ""
        self._current_tipo = ""
        self._significado_es_previo = ""

    def show_row(self, row):
        self._word_id = row["id"]
        self._current_word = row["texto"]
        self._current_tipo = row["tipo"] or ""
        self.word.setText(row["texto"])
        self.reading.setText(f"{row['lectura_kana'] or '—'}  ·  {row['romaji'] or '—'}")
        level = f"N{row['jlpt']}" if row["jlpt"] else "Sin nivel JLPT"
        self.level.setText(f"{level}  ·  {row['tipo'] or 'Tipo no indicado'}")
        sig_es = row["significado_es"] or "Traducción pendiente"
        self._significado_es_previo = sig_es
        self.meaning_es.setPlainText(sig_es)
        self.meaning_en.setPlainText(row["significado_en"] or "Sin definición inglesa")
        self.tags.setText("Consulta la ficha para gestionar tags y listas.")
        self.status.clear()

        # Mostrar/ocultar botones de re-traducción
        disponible = self.control_traduccion is not None
        self.precision_row.setVisible(disponible)
        if disponible:
            categoria = self._categoria_sugerida(self._current_tipo, self._current_word)
            idx = self.combo_categoria.findData(categoria)
            if idx >= 0:
                self.combo_categoria.setCurrentIndex(idx)

    def clear(self):
        self.word.clear()
        self.reading.clear()
        self.level.clear()
        self.meaning_es.clear()
        self.meaning_en.clear()
        self.tags.clear()
        self.status.clear()
        self.precision_row.setVisible(False)
        self._current_word = ""
        self._word_id = None
        self._current_tipo = ""
        self._significado_es_previo = ""

    def _copy_word(self):
        if self._current_word:
            QApplication.clipboard().setText(self._current_word)
            self.status.setText("Palabra copiada.")

    def _retraducir_deepl(self):
        if self._word_id is None or not self.control_traduccion:
            return
        actual = self.meaning_es.toPlainText()
        if actual and not actual.endswith("…"):
            self._significado_es_previo = actual
        self.status.clear()
        self.meaning_es.setPlainText("Re-traduyendo con DeepL…")
        self.control_traduccion.lanzar_retranslate_deepl(self._word_id)

    def _refinar_ollama(self):
        if self._word_id is None or not self.control_traduccion:
            return
        categoria = self.combo_categoria.currentData() or "culturales"
        actual = self.meaning_es.toPlainText()
        if actual and not actual.endswith("…"):
            self._significado_es_previo = actual
        self.status.clear()
        self.meaning_es.setPlainText("Refinando con Ollama…")
        self.control_traduccion.lanzar_retranslate_ollama(self._word_id, categoria)

    def _categoria_sugerida(self, tipo, texto):
        tipo = (tipo or "").lower()
        if tipo.startswith("v"):
            return "verbos"
        if tipo.startswith(("exp", "int")) or "expres" in tipo:
            return "idiomas_expresiones"
        if texto and all("\u30a0" <= c <= "\u30ff" for c in texto):
            return "onomatopeyas"
        return "culturales"

    def update_translation(self, word_id, translation):
        if self._word_id == word_id:
            self._significado_es_previo = translation
            self.meaning_es.setPlainText(translation)
            self.status.clear()

    def handle_translation_error(self, word_id, message):
        if self._word_id == word_id:
            self.meaning_es.setPlainText(
                self._significado_es_previo or "Traducción pendiente"
            )
            self.status.setText(message)

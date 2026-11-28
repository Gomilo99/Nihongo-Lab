from PySide6.QtCore import Qt, Signal, QSize, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)
from app.data.db import registrar_palabra_consultada
from app.ui.widgets.cards import ROW_ROLE, WORD_CARD_HEIGHT, KanjiCardDelegate, WordCardDelegate
from app.ui.widgets.kanji_edit_dialog import KanjiEditDialog


def _a_hiragana(texto: str) -> str:
    try:
        import jaconv
        return jaconv.alphabet2kana(texto)
    except ImportError:
        return texto


# ══════════════════════════════════════════════════════════════════════════════
#  KanjiIndexView – Glosario de Kanji con flashcards, filtros y ordenador
# ══════════════════════════════════════════════════════════════════════════════

class KanjiIndexView(QWidget):
    kanji_selected = Signal(int)

    def __init__(self, db_conn, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn

        # Búsqueda
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar kanji, significado, lectura…")
        self.search.setClearButtonEnabled(True)
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(220)
        self._debounce.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda _: self._debounce.start())

        # Filtros
        self.jlpt_filter = QComboBox()
        self.jlpt_filter.addItems(["Todos los niveles", "N5", "N4", "N3", "N2", "N1", "Sin nivel"])
        self.jlpt_filter.currentTextChanged.connect(self.refresh)

        self.sort_combo = QComboBox()
        self.sort_combo.addItems(["Kanji A→Z", "Trazos ↑", "Trazos ↓", "Nivel JLPT"])
        self.sort_combo.currentTextChanged.connect(self.refresh)

        filters_row = QHBoxLayout()
        filters_row.addWidget(QLabel("Nivel JLPT:"))
        filters_row.addWidget(self.jlpt_filter)
        filters_row.addWidget(QLabel("Ordenar:"))
        filters_row.addWidget(self.sort_combo)
        filters_row.addStretch()

        self.btn_editar_kanji = QPushButton("Editar kanji")
        self.btn_editar_kanji.setToolTip("Editar kanji seleccionado")
        self.btn_editar_kanji.clicked.connect(self._editar_kanji)
        self.btn_editar_kanji.setEnabled(False)
        filters_row.addWidget(self.btn_editar_kanji)

        # Estado
        self.status = QLabel()
        self.status.setProperty("class", "Secondary")

        # Lista de resultados
        self.results = QListWidget()
        self.results.setSpacing(6)
        self.results.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.results.setItemDelegate(KanjiCardDelegate())
        self.results.itemClicked.connect(self._card_clicked)

        # Layout
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(8)

        title = QLabel("Glosario de Kanji")
        title.setProperty("class", "Title")
        layout.addWidget(title)
        layout.addWidget(self.search)
        layout.addLayout(filters_row)
        layout.addWidget(self.status)
        layout.addWidget(self.results, 1)

        self.refresh()

    def refresh(self, _=None):
        text = self.search.text().strip()
        pattern = f"%{text}%"

        # Condiciones de filtro JLPT
        jlpt_text = self.jlpt_filter.currentText()
        jlpt_clause = ""
        params = [pattern, pattern, pattern]
        if jlpt_text.startswith("N"):
            jlpt_clause = "AND k.jlpt = ?"
            params.append(int(jlpt_text[1]))
        elif jlpt_text == "Sin nivel":
            jlpt_clause = "AND k.jlpt IS NULL"

        sort_map = {
            "Kanji A→Z": "ORDER BY k.caracter ASC",
            "Trazos ↑": "ORDER BY k.trazos ASC NULLS LAST, k.caracter ASC",
            "Trazos ↓": "ORDER BY k.trazos DESC NULLS LAST, k.caracter ASC",
            "Nivel JLPT": "ORDER BY k.jlpt ASC NULLS LAST, k.caracter ASC",
        }
        order = sort_map.get(self.sort_combo.currentText(), "ORDER BY k.caracter ASC")

        rows = self.db_conn.execute(
            f"""
            SELECT k.id, k.caracter, k.onyomi, k.kunyomi,
                   k.significado_es, k.significado_en, k.jlpt, k.trazos
            FROM kanji k
            JOIN word_kanji wk ON wk.kanji_id = k.id
            WHERE (k.caracter LIKE ? OR k.significado_es LIKE ? OR k.significado_en LIKE ?)
            {jlpt_clause}
            GROUP BY k.id
            {order}
            LIMIT 1000
            """,
            params,
        ).fetchall()

        self.results.clear()
        self.btn_editar_kanji.setEnabled(False)
        for row in rows:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, row["id"])
            item.setData(ROW_ROLE, dict(row))
            item.setSizeHint(QSize(0, 100))
            self.results.addItem(item)

        self.status.setText(f"{len(rows)} kanji encontrados.")

    def _card_clicked(self, item):
        if item is None:
            return
        kanji_id = item.data(Qt.UserRole)
        if kanji_id is None:
            return
        self.kanji_selected.emit(kanji_id)
        self.btn_editar_kanji.setEnabled(True)

    def _editar_kanji(self):
        item = self.results.currentItem()
        if not item:
            return
        kanji_id = item.data(Qt.UserRole)
        dialog = KanjiEditDialog(self.db_conn, kanji_id, self)
        dialog.kanji_guardado.connect(self.refresh)
        dialog.exec()


# ══════════════════════════════════════════════════════════════════════════════
#  ListsView – Listas con flashcards, filtros y ordenador
# ══════════════════════════════════════════════════════════════════════════════

class ListsView(QWidget):
    word_selected = Signal(int)

    def __init__(self, db_conn, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
        self._current_list_id = None

        # Panel izquierdo: listas disponibles
        self.list_search = QLineEdit()
        self.list_search.setClearButtonEnabled(True)
        self.list_search.setPlaceholderText("Filtrar listas…")
        self._list_debounce = QTimer(self)
        self._list_debounce.setSingleShot(True)
        self._list_debounce.setInterval(220)
        self._list_debounce.timeout.connect(self.refresh)
        self.list_search.textChanged.connect(lambda _: self._list_debounce.start())

        self.new_list_name = QLineEdit()
        self.new_list_name.setPlaceholderText("Nombre de nueva lista")
        self.new_list_button = QPushButton("Crear lista")
        self.new_list_button.clicked.connect(self._create_list)

        create_row = QHBoxLayout()
        create_row.addWidget(self.new_list_name, 1)
        create_row.addWidget(self.new_list_button)

        self.list_status = QLabel()
        self.list_status.setProperty("class", "Secondary")

        self.lists_widget = QListWidget()
        self.lists_widget.setSpacing(6)
        self.lists_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.lists_widget.itemClicked.connect(self._show_list)

        left_layout = QVBoxLayout()
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(6)
        left_layout.addLayout(create_row)
        left_layout.addWidget(self.list_search)
        left_layout.addWidget(self.list_status)
        left_layout.addWidget(self.lists_widget, 1)

        left_panel = QWidget()
        left_panel.setLayout(left_layout)
        left_panel.setFixedWidth(300)

        # Panel derecho: palabras de la lista seleccionada
        self.word_search = QLineEdit()
        self.word_search.setClearButtonEnabled(True)
        self.word_search.setPlaceholderText("Buscar en la lista…")
        self._word_debounce = QTimer(self)
        self._word_debounce.setSingleShot(True)
        self._word_debounce.setInterval(220)
        self._word_debounce.timeout.connect(self._reload_words)
        self.word_search.textChanged.connect(lambda _: self._word_debounce.start())

        self.sort_words = QComboBox()
        self.sort_words.addItems(["Lectura A→Z", "Palabra A→Z", "Nivel JLPT"])
        self.sort_words.currentTextChanged.connect(self._reload_words)

        words_filter_row = QHBoxLayout()
        words_filter_row.addWidget(self.word_search, 1)
        words_filter_row.addWidget(QLabel("Ordenar:"))
        words_filter_row.addWidget(self.sort_words)

        self.words_status = QLabel()
        self.words_status.setProperty("class", "Secondary")

        self.words_list = QListWidget()
        self.words_list.setSpacing(6)
        self.words_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.words_list.setItemDelegate(WordCardDelegate(WORD_CARD_HEIGHT))
        self.words_list.itemClicked.connect(self._word_clicked)

        self.placeholder = QLabel("← Selecciona una lista para ver sus palabras")
        self.placeholder.setAlignment(Qt.AlignCenter)
        self.placeholder.setProperty("class", "Secondary")

        right_layout = QVBoxLayout()
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(6)
        right_layout.addLayout(words_filter_row)
        right_layout.addWidget(self.words_status)
        right_layout.addWidget(self.placeholder)
        right_layout.addWidget(self.words_list, 1)

        right_panel = QWidget()
        right_panel.setLayout(right_layout)

        # Layout principal
        content = QHBoxLayout()
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(16)
        content.addWidget(left_panel)
        content.addWidget(right_panel, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(8)

        title = QLabel("Listas")
        title.setProperty("class", "Title")
        layout.addWidget(title)
        layout.addLayout(content, 1)

        self.words_list.setVisible(False)
        self.words_status.setVisible(False)
        self.refresh()

    def refresh(self, _=None):
        pattern = f"%{self.list_search.text().strip()}%"
        rows = self.db_conn.execute(
            """
            SELECT l.id, l.nombre, l.descripcion, l.color, COUNT(lw.word_id) AS total
            FROM lista l LEFT JOIN lista_word lw ON lw.lista_id = l.id
            WHERE (l.nombre LIKE ? OR l.descripcion LIKE ?)
            GROUP BY l.id ORDER BY l.nombre
            """,
            (pattern, pattern),
        ).fetchall()

        self.lists_widget.clear()
        for row in rows:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, row["id"])
            item.setSizeHint(QSize(0, 64))
            self.lists_widget.addItem(item)
            self.lists_widget.setItemWidget(
                item,
                _ListCard(
                    row["nombre"],
                    row["total"],
                    row["descripcion"],
                    row["color"] or "#777777",
                ),
            )

        n = len(rows)
        self.list_status.setText(
            f"{n} listas disponibles." if n else "No hay listas cargadas todavía."
        )

        if self._current_list_id is not None:
            self._reload_words()

    def _show_list(self, item):
        if item is None:
            return
        self._current_list_id = item.data(Qt.UserRole)
        self.words_list.setVisible(True)
        self.words_status.setVisible(True)
        self.placeholder.setVisible(False)
        self._reload_words()

    def _reload_words(self, _=None):
        if self._current_list_id is None:
            return

        pattern = f"%{self.word_search.text().strip()}%"
        sort_map = {
            "Lectura A→Z": "ORDER BY w.lectura_kana ASC, w.texto ASC",
            "Palabra A→Z": "ORDER BY w.texto ASC",
            "Nivel JLPT": "ORDER BY w.jlpt ASC NULLS LAST, w.lectura_kana ASC",
        }
        order = sort_map.get(self.sort_words.currentText(), "ORDER BY w.lectura_kana ASC")

        rows = self.db_conn.execute(
            f"""
            SELECT w.id, w.texto, w.lectura_kana, w.romaji,
                   w.significado_es, w.significado_en, w.jlpt
            FROM word w JOIN lista_word lw ON lw.word_id = w.id
            WHERE lw.lista_id = ?
              AND (w.texto LIKE ? OR w.lectura_kana LIKE ?
                   OR w.significado_es LIKE ? OR w.significado_en LIKE ?)
            {order}
            LIMIT 1000
            """,
            (self._current_list_id, pattern, pattern, pattern, pattern),
        ).fetchall()

        self.words_list.clear()
        for row in rows:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, row["id"])
            item.setData(ROW_ROLE, dict(row))
            item.setSizeHint(QSize(0, WORD_CARD_HEIGHT))
            self.words_list.addItem(item)

        self.words_status.setText(f"{len(rows)} palabras.")

    def _word_clicked(self, item):
        if item is None:
            return
        word_id = item.data(Qt.UserRole)
        if word_id is None:
            return
        registrar_palabra_consultada(self.db_conn, word_id)
        self.word_selected.emit(word_id)

    def _create_list(self):
        name = self.new_list_name.text().strip()
        if not name:
            return
        color = QColorDialog.getColor(parent=self)
        if not color.isValid():
            return
        self.db_conn.execute(
            "INSERT OR IGNORE INTO lista (nombre, descripcion, color) VALUES (?, ?, ?)",
            (name, "Lista personal", color.name()),
        )
        self.db_conn.commit()
        self.new_list_name.clear()
        self.refresh()


class _ListCard(QFrame):
    """Tarjeta compacta para mostrar una lista en el panel izquierdo."""

    def __init__(self, nombre, total, descripcion, color, parent=None):
        super().__init__(parent)
        self.setProperty("class", "ListCard")

        dot = QLabel("●")
        dot.setStyleSheet(f"color: {color}; font-size: 18px;")
        dot.setFixedWidth(24)

        name_lbl = QLabel(nombre)
        name_lbl.setProperty("class", "ListCardName")

        count_lbl = QLabel(f"{total} palabras")
        count_lbl.setProperty("class", "Secondary")
        count_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.addWidget(dot)
        top.addWidget(name_lbl, 1)
        top.addWidget(count_lbl)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(2)
        layout.addLayout(top)

        if descripcion:
            desc_lbl = QLabel(descripcion)
            desc_lbl.setProperty("class", "Secondary")
            desc_lbl.setWordWrap(True)
            layout.addWidget(desc_lbl)

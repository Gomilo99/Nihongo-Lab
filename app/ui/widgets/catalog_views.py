from PySide6.QtCore import Qt, Signal, QSize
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
        self.search.textChanged.connect(self.refresh)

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

        # Estado
        self.status = QLabel()
        self.status.setProperty("class", "Secondary")

        # Lista de resultados
        self.results = QListWidget()
        self.results.setSpacing(6)
        self.results.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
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
        for row in rows:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, row["id"])
            item.setSizeHint(QSize(0, 100))
            self.results.addItem(item)
            self.results.setItemWidget(item, _KanjiCard(row))

        self.status.setText(f"{len(rows)} kanji encontrados.")

    def _card_clicked(self, item):
        kanji_id = item.data(Qt.UserRole)
        self.kanji_selected.emit(kanji_id)


class _KanjiCard(QFrame):
    """Tarjeta de un kanji estilo flashcard."""

    LEVEL_COLORS = {5: "#4f9d69", 4: "#4385c5", 3: "#c69a2b", 2: "#d97732", 1: "#b94b65"}

    def __init__(self, row, parent=None):
        super().__init__(parent)
        self.setProperty("class", "KanjiCard")

        level = f"N{row['jlpt']}" if row["jlpt"] else "Sin nivel"
        color = self.LEVEL_COLORS.get(row["jlpt"], "#777777")
        meaning = row["significado_es"] or row["significado_en"] or "Sin significado"
        readings = [row["onyomi"], row["kunyomi"]]
        reading = next((v.split(",")[0].strip() for v in readings if v), "—")
        strokes = str(row["trazos"]) if row["trazos"] else "?"

        # Kanji grande
        kanji_lbl = QLabel(row["caracter"])
        kanji_lbl.setProperty("class", "KanjiCardChar")
        kanji_lbl.setFixedWidth(70)
        kanji_lbl.setAlignment(Qt.AlignCenter)

        # Nivel badge
        badge = QLabel(level)
        badge.setStyleSheet(
            f"background-color: {color}; color: white; padding: 2px 8px; "
            f"border-radius: 9px; font-size: 12px;"
        )
        badge.setFixedHeight(20)

        # Info derecha
        reading_lbl = QLabel(f"読み: {reading}")
        reading_lbl.setProperty("class", "KanjiCardReading")
        meaning_lbl = QLabel(meaning)
        meaning_lbl.setProperty("class", "KanjiCardMeaning")
        meaning_lbl.setWordWrap(True)
        strokes_lbl = QLabel(f"Trazos: {strokes}")
        strokes_lbl.setProperty("class", "Secondary")

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(3)
        right.addWidget(reading_lbl)
        right.addWidget(meaning_lbl)
        right.addWidget(strokes_lbl)

        top_right = QHBoxLayout()
        top_right.setContentsMargins(0, 0, 0, 0)
        top_right.addLayout(right, 1)
        top_right.addWidget(badge, 0, Qt.AlignTop)

        main = QHBoxLayout(self)
        main.setContentsMargins(12, 10, 12, 10)
        main.setSpacing(12)
        main.addWidget(kanji_lbl)
        main.addLayout(top_right, 1)


# ══════════════════════════════════════════════════════════════════════════════
#  ListsView – Listas con flashcards, filtros y ordenador
# ══════════════════════════════════════════════════════════════════════════════

class ListsView(QWidget):
    def __init__(self, db_conn, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
        self._current_list_id = None

        # Panel izquierdo: listas disponibles
        self.list_search = QLineEdit()
        self.list_search.setPlaceholderText("Filtrar listas…")
        self.list_search.setClearButtonEnabled(True)
        self.list_search.textChanged.connect(self._filter_lists)

        self.lists_widget = QListWidget()
        self.lists_widget.itemClicked.connect(self._show_list)

        self.new_list_name = QLineEdit()
        self.new_list_name.setPlaceholderText("Nombre de nueva lista")
        self.new_list_button = QPushButton("Crear lista")
        self.new_list_button.clicked.connect(self._create_list)

        create_row = QHBoxLayout()
        create_row.addWidget(self.new_list_name, 1)
        create_row.addWidget(self.new_list_button)

        self.list_status = QLabel()
        self.list_status.setProperty("class", "Secondary")

        left_layout = QVBoxLayout()
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(6)
        left_layout.addLayout(create_row)
        left_layout.addWidget(self.list_search)
        left_layout.addWidget(self.list_status)
        left_layout.addWidget(self.lists_widget, 1)

        left_panel = QWidget()
        left_panel.setLayout(left_layout)
        left_panel.setFixedWidth(280)

        # Panel derecho: palabras de la lista seleccionada
        self.word_search = QLineEdit()
        self.word_search.setPlaceholderText("Buscar en la lista…")
        self.word_search.setClearButtonEnabled(True)
        self.word_search.textChanged.connect(self._filter_words)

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
        self.words_list.setSpacing(5)
        self.words_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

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

        self._all_list_rows = []
        self._all_word_rows = []
        self.words_list.setVisible(False)
        self.refresh()

    def refresh(self):
        rows = self.db_conn.execute(
            """
            SELECT l.id, l.nombre, l.descripcion, l.color, COUNT(lw.word_id) AS total
            FROM lista l LEFT JOIN lista_word lw ON lw.lista_id = l.id
            GROUP BY l.id ORDER BY l.nombre
            """
        ).fetchall()
        self._all_list_rows = rows
        self._render_lists(rows)
        n = len(rows)
        self.list_status.setText(f"{n} listas disponibles." if n else "No hay listas cargadas todavía.")

    def _render_lists(self, rows):
        self.lists_widget.clear()
        for row in rows:
            total = row["total"]
            desc = row["descripcion"] or ""
            item = QListWidgetItem()
            item.setData(Qt.UserRole, row["id"])
            item.setSizeHint(QSize(0, 64))
            self.lists_widget.addItem(item)
            card = _ListCard(row["nombre"], total, desc, row["color"] or "#777777")
            self.lists_widget.setItemWidget(item, card)

    def _filter_lists(self, text):
        text = text.strip().lower()
        if not text:
            filtered = self._all_list_rows
        else:
            filtered = [r for r in self._all_list_rows if text in r["nombre"].lower()]
        self._render_lists(filtered)

    def _show_list(self, item):
        self._current_list_id = item.data(Qt.UserRole)
        self._reload_words()

    def _reload_words(self):
        if self._current_list_id is None:
            return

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
            {order}
            """,
            (self._current_list_id,),
        ).fetchall()
        self._all_word_rows = rows
        self._render_words(rows)
        self.placeholder.setVisible(False)
        self.words_list.setVisible(True)

    def _filter_words(self, text):
        text = text.strip().lower()
        if not text:
            filtered = self._all_word_rows
        else:
            filtered = [
                r for r in self._all_word_rows
                if text in (r["texto"] or "").lower()
                or text in (r["lectura_kana"] or "").lower()
                or text in (r["significado_es"] or "").lower()
                or text in (r["significado_en"] or "").lower()
            ]
        self._render_words(filtered)

    def _render_words(self, rows):
        self.words_list.clear()
        for row in rows:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, row["id"])
            item.setSizeHint(QSize(0, 90))
            self.words_list.addItem(item)
            self.words_list.setItemWidget(item, _WordCard(row))
        self.words_status.setText(f"{len(rows)} palabras.")

    def _create_list(self):
        name = self.new_list_name.text().strip()
        if not name:
            return
        color = QColorDialog.getColor()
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

        desc_lbl = QLabel(descripcion or "")
        desc_lbl.setProperty("class", "Secondary")
        desc_lbl.setWordWrap(True)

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
            layout.addWidget(desc_lbl)


class _WordCard(QFrame):
    """Tarjeta de palabra estilo diccionario para usar en listas."""

    LEVEL_COLORS = {5: "#4f9d69", 4: "#4385c5", 3: "#c69a2b", 2: "#d97732", 1: "#b94b65"}

    def __init__(self, row, parent=None):
        super().__init__(parent)
        self.setProperty("class", "DictionaryResult")

        level = f"N{row['jlpt']}" if row["jlpt"] else "Sin nivel"
        color = self.LEVEL_COLORS.get(row["jlpt"], "#777777")
        meaning = row["significado_es"] or row["significado_en"] or "Pendiente"

        word = QLabel(row["texto"])
        word.setProperty("class", "ResultWord")
        word.setWordWrap(True)

        reading = QLabel(f"{row['lectura_kana'] or '—'}  ·  {row['romaji'] or '—'}")
        reading.setProperty("class", "ResultReading")

        meaning_lbl = QLabel(meaning)
        meaning_lbl.setProperty("class", "ResultMeaning")
        meaning_lbl.setWordWrap(False)

        badge = QLabel(level)
        badge.setStyleSheet(
            f"background-color: {color}; color: white; padding: 3px 7px; border-radius: 9px;"
        )

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.addWidget(word)
        top.addStretch()
        top.addWidget(badge)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.addLayout(top)
        layout.addWidget(reading)
        layout.addWidget(meaning_lbl)


# ══════════════════════════════════════════════════════════════════════════════
#  DictionaryView (tabla interna, mantenida por compatibilidad con catalog_views)
# ══════════════════════════════════════════════════════════════════════════════

class DictionaryView(QWidget):
    """Vista de diccionario en tabla (modo catálogo simple, sin tarjetas)."""
    word_selected = Signal(int)

    def __init__(self, db_conn, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
        from PySide6.QtWidgets import (
            QTableWidget, QTableWidgetItem, QHeaderView
        )
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar palabra, kana, romaji, español o inglés")
        self.search.textChanged.connect(self.refresh)
        self.search.returnPressed.connect(lambda: self._record_first_result())
        self.mode = QComboBox()
        self.mode.addItems(["Japonés", "Inglés"])
        self.mode.currentTextChanged.connect(lambda: self.refresh(self.search.text()))
        self.status = QLabel()
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Palabra", "Lectura", "Romaji", "Significado", "JLPT"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setWordWrap(True)
        self.table.cellDoubleClicked.connect(self._select_word)
        actions = QHBoxLayout()
        self.add_button = QPushButton("Añadir palabra")
        self.add_button.clicked.connect(lambda: self._edit_word())
        self.edit_button = QPushButton("Editar seleccionada")
        self.edit_button.clicked.connect(self._edit_selected)
        self.delete_button = QPushButton("Eliminar seleccionada")
        self.delete_button.clicked.connect(self._delete_selected)
        actions.addWidget(self.add_button)
        actions.addWidget(self.edit_button)
        actions.addWidget(self.delete_button)
        actions.addStretch()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        title = QLabel("Diccionario")
        title.setProperty("class", "Title")
        layout.addWidget(title)
        layout.addWidget(self.mode)
        layout.addWidget(self.search)
        layout.addLayout(actions)
        layout.addWidget(self.status)
        layout.addWidget(self.table, 1)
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
                           w.significado_es, w.significado_en, w.jlpt
                    FROM word w
                    WHERE w.texto LIKE ? OR w.lectura_kana LIKE ? OR w.romaji LIKE ?
                    ORDER BY w.lectura_kana, w.texto LIMIT 500
                    """,
                    (pattern, f"%{kana}%", pattern),
                ).fetchall()
            else:
                rows = self.db_conn.execute(
                    """
                    SELECT w.id, w.texto, w.lectura_kana, w.romaji,
                           w.significado_es, w.significado_en, w.jlpt
                    FROM word w
                    WHERE w.significado_en LIKE ? OR w.significado_es LIKE ?
                       OR w.texto LIKE ? OR w.romaji LIKE ?
                    ORDER BY w.significado_en, w.texto LIMIT 500
                    """,
                    (pattern, pattern, pattern, pattern),
                ).fetchall()
        else:
            rows = self.db_conn.execute(
                """
                SELECT w.id, w.texto, w.lectura_kana, w.romaji,
                       w.significado_es, w.significado_en, w.jlpt
                FROM word w LEFT JOIN historial_busqueda h ON h.word_id = w.id
                ORDER BY h.ultima_vez IS NULL, h.ultima_vez DESC,
                         w.lectura_kana, w.texto LIMIT 500
                """
            ).fetchall()
        from PySide6.QtWidgets import QTableWidgetItem
        self.table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            values = (
                row["texto"], row["lectura_kana"] or "", row["romaji"] or "",
                row["significado_es"] or row["significado_en"] or "Pendiente",
                f"N{row['jlpt']}" if row["jlpt"] else "Sin nivel",
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column == 0:
                    item.setData(Qt.UserRole, row["id"])
                self.table.setItem(row_index, column, item)
        self.table.resizeColumnsToContents()
        self.status.setText(f"Mostrando {len(rows)} resultados.")

    def _select_word(self, row, _column):
        item = self.table.item(row, 0)
        if item:
            word_id = item.data(Qt.UserRole)
            registrar_palabra_consultada(self.db_conn, word_id)
            self.word_selected.emit(word_id)

    def _record_first_result(self):
        if self.table.rowCount():
            self._select_word(0, 0)

    def _selected_word_id(self):
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 else None
        return item.data(Qt.UserRole) if item else None

    def _edit_selected(self):
        word_id = self._selected_word_id()
        if word_id is not None:
            self._edit_word(word_id)

    def _edit_word(self, word_id=None):
        dialog = QDialog(self)
        dialog.setWindowTitle("Editar palabra" if word_id else "Añadir palabra")
        form = QFormLayout(dialog)
        fields = {}
        for name, label in (
            ("texto", "Palabra"), ("lectura_kana", "Lectura kana"),
            ("romaji", "Romaji"), ("tipo", "Tipo"),
            ("significado_en", "Significado inglés"),
            ("significado_es", "Significado español"), ("nota", "Nota"),
        ):
            fields[name] = QLineEdit()
            form.addRow(label, fields[name])
        if word_id:
            row = self.db_conn.execute("SELECT * FROM word WHERE id = ?", (word_id,)).fetchone()
            if row:
                for name in fields:
                    fields[name].setText(row[name] or "")
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.Accepted or not fields["texto"].text().strip():
            return
        values = {name: field.text().strip() for name, field in fields.items()}
        if word_id:
            self.db_conn.execute(
                "UPDATE word SET texto = ?, lectura_kana = ?, romaji = ?, tipo = ?, "
                "significado_en = ?, significado_es = ?, fuente_es = ?, nota = ? WHERE id = ?",
                (values["texto"], values["lectura_kana"], values["romaji"], values["tipo"],
                 values["significado_en"], values["significado_es"],
                 "manual" if values["significado_es"] else "jmdict", values["nota"], word_id),
            )
            self.db_conn.execute("DELETE FROM word_kanji WHERE word_id = ?", (word_id,))
        else:
            cursor = self.db_conn.execute(
                "INSERT INTO word (texto, lectura_kana, romaji, tipo, significado_en, "
                "significado_es, fuente_es, nota) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (values["texto"], values["lectura_kana"], values["romaji"], values["tipo"],
                 values["significado_en"], values["significado_es"],
                 "manual" if values["significado_es"] else "jmdict", values["nota"]),
            )
            word_id = cursor.lastrowid
        for position, character in enumerate(values["texto"]):
            if not ("一" <= character <= "龯"):
                continue
            self.db_conn.execute("INSERT OR IGNORE INTO kanji (caracter) VALUES (?)", (character,))
            kanji_id = self.db_conn.execute(
                "SELECT id FROM kanji WHERE caracter = ?", (character,)
            ).fetchone()[0]
            self.db_conn.execute(
                "INSERT OR IGNORE INTO word_kanji (word_id, kanji_id, posicion) VALUES (?, ?, ?)",
                (word_id, kanji_id, position),
            )
        self.db_conn.commit()
        self.refresh(self.search.text())

    def _delete_selected(self):
        word_id = self._selected_word_id()
        if word_id is None:
            return
        self.db_conn.execute("DELETE FROM word_kanji WHERE word_id = ?", (word_id,))
        self.db_conn.execute("DELETE FROM lista_word WHERE word_id = ?", (word_id,))
        self.db_conn.execute("DELETE FROM word_tag WHERE word_id = ?", (word_id,))
        self.db_conn.execute("DELETE FROM oracion_word WHERE word_id = ?", (word_id,))
        self.db_conn.execute("DELETE FROM word WHERE id = ?", (word_id,))
        self.db_conn.commit()
        self.refresh(self.search.text())

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QColorDialog,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QTableWidget,
    QTableWidgetItem,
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


class DictionaryView(QWidget):
    word_selected = Signal(int)

    def __init__(self, db_conn, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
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
        self.table.setTextElideMode(Qt.ElideNone)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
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
                kana_pattern = f"%{kana}%"
                rows = self.db_conn.execute(
                    """
                    SELECT w.id, w.texto, w.lectura_kana, w.romaji,
                           w.significado_es, w.significado_en, w.jlpt
                    FROM word w
                    WHERE w.texto LIKE ? OR w.lectura_kana LIKE ? OR w.romaji LIKE ?
                    ORDER BY CASE WHEN substr(w.lectura_kana, 1, 1) = substr(?, 1, 1)
                                  THEN 0 ELSE 1 END,
                             w.lectura_kana, w.texto LIMIT 500
                    """,
                    (pattern, kana_pattern, pattern, kana),
                ).fetchall()
            else:
                rows = self.db_conn.execute(
                    """
                    SELECT w.id, w.texto, w.lectura_kana, w.romaji,
                           w.significado_es, w.significado_en, w.jlpt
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
                       w.significado_es, w.significado_en, w.jlpt
                FROM word w LEFT JOIN historial_busqueda h ON h.word_id = w.id
                ORDER BY h.ultima_vez IS NULL, h.ultima_vez DESC,
                         w.lectura_kana, w.texto LIMIT 500
                """
            ).fetchall()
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
        self.status.setText(f"Mostrando {len(rows)} resultados (máximo 500). Primero aparecen tus consultas recientes.")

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
        for name, label in (("texto", "Palabra"), ("lectura_kana", "Lectura kana"),
                            ("romaji", "Romaji"), ("tipo", "Tipo"),
                            ("significado_en", "Significado inglés"), ("significado_es", "Significado español"),
                            ("nota", "Nota")):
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
                "UPDATE word SET texto = ?, lectura_kana = ?, romaji = ?, tipo = ?, significado_en = ?, significado_es = ?, fuente_es = ?, nota = ? WHERE id = ?",
                (values["texto"], values["lectura_kana"], values["romaji"], values["tipo"], values["significado_en"], values["significado_es"], "manual" if values["significado_es"] else "jmdict", values["nota"], word_id),
            )
            self.db_conn.execute("DELETE FROM word_kanji WHERE word_id = ?", (word_id,))
        else:
            cursor = self.db_conn.execute(
                "INSERT INTO word (texto, lectura_kana, romaji, tipo, significado_en, significado_es, fuente_es, nota) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (values["texto"], values["lectura_kana"], values["romaji"], values["tipo"], values["significado_en"], values["significado_es"], "manual" if values["significado_es"] else "jmdict", values["nota"]),
            )
            word_id = cursor.lastrowid
        for position, character in enumerate(values["texto"]):
            if not ("一" <= character <= "龯"):
                continue
            self.db_conn.execute("INSERT OR IGNORE INTO kanji (caracter) VALUES (?)", (character,))
            kanji_id = self.db_conn.execute("SELECT id FROM kanji WHERE caracter = ?", (character,)).fetchone()[0]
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


class KanjiIndexView(QWidget):
    kanji_selected = Signal(int)

    def __init__(self, db_conn, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar kanji o significado")
        self.search.textChanged.connect(self.refresh)
        self.list = QTableWidget(0, 5)
        self.list.setHorizontalHeaderLabels(["Kanji", "Lectura", "Significado", "JLPT", "Trazos"])
        self.list.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.list.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.list.setWordWrap(True)
        self.list.setTextElideMode(Qt.ElideNone)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.list.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.list.cellDoubleClicked.connect(self._select_kanji)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        title = QLabel("Kanji / Usos")
        title.setProperty("class", "Title")
        layout.addWidget(title)
        layout.addWidget(self.search)
        layout.addWidget(self.list, 1)
        self.refresh()

    def refresh(self, text=""):
        pattern = f"%{text.strip()}%"
        rows = self.db_conn.execute(
            """
            SELECT id, caracter, onyomi, kunyomi, significado_es, significado_en, jlpt, trazos
            FROM kanji k
            JOIN word_kanji wk ON wk.kanji_id = k.id
            WHERE k.caracter LIKE ? OR k.significado_es LIKE ? OR k.significado_en LIKE ?
            GROUP BY k.id
            ORDER BY k.caracter LIMIT 1000
            """,
            (pattern, pattern, pattern),
        ).fetchall()
        self.list.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            level = f"N{row['jlpt']}" if row["jlpt"] else "sin nivel"
            meaning = row["significado_es"] or row["significado_en"] or "sin significado"
            readings = [row["onyomi"], row["kunyomi"]]
            reading = next((value.split(",")[0].strip() for value in readings if value), "—")
            values = (row["caracter"], reading, meaning, level, str(row["trazos"] or "?"))
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column == 0:
                    item.setData(Qt.UserRole, row["id"])
                self.list.setItem(row_index, column, item)
        self.list.resizeColumnsToContents()
        self.list.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)

    def _select_kanji(self, row, _column):
        item = self.list.item(row, 0)
        if item:
            self.kanji_selected.emit(item.data(Qt.UserRole))


class ListsView(QWidget):
    def __init__(self, db_conn, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
        self.list = QListWidget()
        self.list.itemClicked.connect(self._show_list)
        self.contents = QTableWidget(0, 4)
        self.contents.setHorizontalHeaderLabels(["Palabra", "Lectura", "Significado", "JLPT"])
        self.contents.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.contents.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.status = QLabel()
        self.new_list_name = QLineEdit()
        self.new_list_name.setPlaceholderText("Nombre de nueva lista")
        self.new_list_button = QPushButton("Crear lista")
        self.new_list_button.clicked.connect(self._create_list)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        title = QLabel("Listas")
        title.setProperty("class", "Title")
        layout.addWidget(title)
        create_row = QHBoxLayout()
        create_row.addWidget(self.new_list_name, 1)
        create_row.addWidget(self.new_list_button)
        layout.addLayout(create_row)
        layout.addWidget(self.status)
        layout.addWidget(self.list, 1)
        layout.addWidget(self.contents, 2)
        self.refresh()

    def refresh(self):
        rows = self.db_conn.execute(
            """
            SELECT l.id, l.nombre, l.descripcion, l.color, COUNT(lw.word_id) AS total
            FROM lista l LEFT JOIN lista_word lw ON lw.lista_id = l.id
            GROUP BY l.id ORDER BY l.nombre
            """
        ).fetchall()
        self.list.clear()
        for row in rows:
            item = QListWidgetItem(f"{row['nombre']} ({row['total']} palabras) - {row['descripcion'] or ''}")
            item.setData(Qt.UserRole, row["id"])
            item.setForeground(QColor(row["color"] or "#777777"))
            self.list.addItem(item)
        if rows:
            self.status.setText(f"{len(rows)} listas disponibles.")
        else:
            self.status.setText(
                "No hay listas cargadas todavía. Las listas JLPT comunitarias se incorporarán en la siguiente carga de datos."
            )

    def _show_list(self, item):
        lista_id = item.data(Qt.UserRole)
        rows = self.db_conn.execute(
            """
            SELECT w.texto, w.lectura_kana, w.significado_es,
                   w.significado_en, w.jlpt
            FROM word w JOIN lista_word lw ON lw.word_id = w.id
            WHERE lw.lista_id = ? ORDER BY w.lectura_kana, w.texto
            """,
            (lista_id,),
        ).fetchall()
        self.contents.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            values = (
                row["texto"], row["lectura_kana"] or "",
                row["significado_es"] or row["significado_en"] or "Pendiente",
                f"N{row['jlpt']}" if row["jlpt"] else "Sin nivel",
            )
            for column, value in enumerate(values):
                self.contents.setItem(row_index, column, QTableWidgetItem(str(value)))
        self.contents.resizeColumnsToContents()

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

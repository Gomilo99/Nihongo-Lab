from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)


class PhrasesView(QWidget):
    """Editor local de frases con tags, listas y enlaces a palabras."""

    def __init__(self, db_conn, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
        self._phrase_id = None

        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar en frases japonesas o traducciones")
        self.search.textChanged.connect(self.refresh)
        self.japanese = QLineEdit()
        self.japanese.setPlaceholderText("Frase en japonés")
        self.translation = QLineEdit()
        self.translation.setPlaceholderText("Traducción al español (opcional)")
        self.origin = QComboBox()
        self.origin.addItems(["mia", "tatoeba", "corregida"])
        self.tags = QLineEdit()
        self.tags.setPlaceholderText("Tags separados por comas")
        self.lists = QListWidget()
        self.lists.setSelectionMode(QAbstractItemView.MultiSelection)
        self.save_button = QPushButton("Guardar frase")
        self.save_button.clicked.connect(self._save)
        self.clear_button = QPushButton("Limpiar")
        self.clear_button.clicked.connect(self._clear_form)
        self.status = QLabel()

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Japonés", "Español", "Origen", "Guardada"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.cellClicked.connect(self._select_phrase)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        title = QLabel("Frases")
        title.setProperty("class", "Title")
        layout.addWidget(title)
        layout.addWidget(self.search)

        form = QVBoxLayout()
        form.addWidget(self.japanese)
        form.addWidget(self.translation)
        row = QHBoxLayout()
        row.addWidget(self.origin)
        row.addWidget(self.tags, 1)
        row.addWidget(self.save_button)
        row.addWidget(self.clear_button)
        form.addLayout(row)
        form.addWidget(QLabel("Listas de la frase:"))
        form.addWidget(self.lists)
        layout.addLayout(form)
        layout.addWidget(self.status)
        layout.addWidget(self.table, 1)
        self.refresh()

    def refresh(self, text=""):
        pattern = f"%{text.strip()}%"
        rows = self.db_conn.execute(
            """
            SELECT id, texto_ja, traduccion_es, origen, fecha
            FROM oracion
            WHERE texto_ja LIKE ? OR traduccion_es LIKE ?
            ORDER BY fecha DESC, id DESC LIMIT 500
            """,
            (pattern, pattern),
        ).fetchall()
        self.table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            values = (row["texto_ja"], row["traduccion_es"] or "", row["origen"] or "mia", row["fecha"])
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column == 0:
                    item.setData(Qt.UserRole, row["id"])
                self.table.setItem(row_index, column, item)
        self._load_lists()
        self.status.setText(f"{len(rows)} frases guardadas.")

    def _load_lists(self):
        self.lists.clear()
        rows = self.db_conn.execute("SELECT id, nombre FROM lista ORDER BY nombre").fetchall()
        for row in rows:
            item = QListWidgetItem(row["nombre"])
            item.setData(Qt.UserRole, row["id"])
            self.lists.addItem(item)

    def _select_phrase(self, row, _column):
        item = self.table.item(row, 0)
        if not item:
            return
        phrase_id = item.data(Qt.UserRole)
        phrase = self.db_conn.execute("SELECT * FROM oracion WHERE id = ?", (phrase_id,)).fetchone()
        if not phrase:
            return
        self._phrase_id = phrase_id
        self.japanese.setText(phrase["texto_ja"])
        self.translation.setText(phrase["traduccion_es"] or "")
        self.origin.setCurrentText(phrase["origen"] or "mia")
        tags = self.db_conn.execute(
            "SELECT t.nombre FROM tag t JOIN oracion_tag ot ON ot.tag_id = t.id WHERE ot.oracion_id = ? ORDER BY t.nombre",
            (phrase_id,),
        ).fetchall()
        self.tags.setText(", ".join(row["nombre"] for row in tags))
        selected = {
            row["lista_id"] for row in self.db_conn.execute(
                "SELECT lista_id FROM oracion_lista WHERE oracion_id = ?", (phrase_id,)
            ).fetchall()
        }
        for index in range(self.lists.count()):
            self.lists.item(index).setSelected(self.lists.item(index).data(Qt.UserRole) in selected)
        self.save_button.setText("Actualizar frase")

    def _save(self):
        japanese = self.japanese.text().strip()
        if not japanese:
            self.status.setText("Escribe una frase en japonés antes de guardar.")
            return
        values = (japanese, self.translation.text().strip(), self.origin.currentText())
        if self._phrase_id is None:
            cursor = self.db_conn.execute(
                "INSERT INTO oracion (texto_ja, traduccion_es, origen) VALUES (?, ?, ?)", values
            )
            phrase_id = cursor.lastrowid
        else:
            phrase_id = self._phrase_id
            self.db_conn.execute(
                "UPDATE oracion SET texto_ja = ?, traduccion_es = ?, origen = ? WHERE id = ?",
                (*values, phrase_id),
            )
            self.db_conn.execute("DELETE FROM oracion_lista WHERE oracion_id = ?", (phrase_id,))
            self.db_conn.execute("DELETE FROM oracion_tag WHERE oracion_id = ?", (phrase_id,))
            self.db_conn.execute("DELETE FROM oracion_word WHERE oracion_id = ?", (phrase_id,))

        self._link_words(phrase_id, japanese)
        self._save_tags(phrase_id)
        for item in self.lists.selectedItems():
            self.db_conn.execute(
                "INSERT OR IGNORE INTO oracion_lista (oracion_id, lista_id) VALUES (?, ?)",
                (phrase_id, item.data(Qt.UserRole)),
            )
        self.db_conn.commit()
        self.status.setText("Frase guardada y palabras relacionadas actualizadas.")
        self.refresh(self.search.text())

    def _link_words(self, phrase_id, japanese):
        words = self.db_conn.execute(
            "SELECT id, texto, lectura_kana FROM word WHERE texto != '' ORDER BY length(texto) DESC"
        ).fetchall()
        linked = set()
        for word in words:
            if (word["texto"] in japanese or word["lectura_kana"] and word["lectura_kana"] in japanese) and word["id"] not in linked:
                self.db_conn.execute(
                    "INSERT OR IGNORE INTO oracion_word (oracion_id, word_id) VALUES (?, ?)",
                    (phrase_id, word["id"]),
                )
                linked.add(word["id"])

    def _save_tags(self, phrase_id):
        for name in {value.strip() for value in self.tags.text().split(",") if value.strip()}:
            self.db_conn.execute(
                "INSERT OR IGNORE INTO tag (nombre, color, es_sistema) VALUES (?, '#777777', 0)",
                (name,),
            )
            tag_id = self.db_conn.execute("SELECT id FROM tag WHERE nombre = ?", (name,)).fetchone()[0]
            self.db_conn.execute(
                "INSERT OR IGNORE INTO oracion_tag (oracion_id, tag_id) VALUES (?, ?)",
                (phrase_id, tag_id),
            )

    def _clear_form(self):
        self._phrase_id = None
        self.japanese.clear()
        self.translation.clear()
        self.tags.clear()
        self.origin.setCurrentIndex(0)
        self.lists.clearSelection()
        self.save_button.setText("Guardar frase")
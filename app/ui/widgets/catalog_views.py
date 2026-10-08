from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


class DictionaryView(QWidget):
    word_selected = Signal(int)

    def __init__(self, db_conn, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar palabra, kana, romaji, español o inglés")
        self.search.textChanged.connect(self.refresh)
        self.status = QLabel()
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Palabra", "Lectura", "Romaji", "Significado", "JLPT"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.cellDoubleClicked.connect(self._select_word)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        title = QLabel("Diccionario")
        title.setProperty("class", "Title")
        layout.addWidget(title)
        layout.addWidget(self.search)
        layout.addWidget(self.status)
        layout.addWidget(self.table, 1)
        self.refresh()

    def refresh(self, text=""):
        value = text.strip()
        pattern = f"%{value}%"
        if value:
            rows = self.db_conn.execute(
                """
                SELECT id, texto, lectura_kana, romaji, significado_es,
                       significado_en, jlpt
                FROM word
                WHERE texto LIKE ? OR lectura_kana LIKE ? OR romaji LIKE ?
                   OR significado_es LIKE ? OR significado_en LIKE ?
                ORDER BY texto LIMIT 500
                """,
                (pattern, pattern, pattern, pattern, pattern),
            ).fetchall()
        else:
            rows = self.db_conn.execute(
                """
                SELECT id, texto, lectura_kana, romaji, significado_es,
                       significado_en, jlpt
                FROM word ORDER BY texto LIMIT 500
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
        self.status.setText(f"Mostrando {len(rows)} resultados (máximo 500). Doble clic para abrir el detalle.")

    def _select_word(self, row, _column):
        item = self.table.item(row, 0)
        if item:
            self.word_selected.emit(item.data(Qt.UserRole))


class KanjiIndexView(QWidget):
    kanji_selected = Signal(int)

    def __init__(self, db_conn, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar kanji o significado")
        self.search.textChanged.connect(self.refresh)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(self._select_kanji)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        title = QLabel("Kanji / Grafo")
        title.setProperty("class", "Title")
        layout.addWidget(title)
        layout.addWidget(self.search)
        layout.addWidget(self.list, 1)
        self.refresh()

    def refresh(self, text=""):
        pattern = f"%{text.strip()}%"
        rows = self.db_conn.execute(
            """
            SELECT id, caracter, significado_es, significado_en, jlpt, trazos
            FROM kanji
            WHERE caracter LIKE ? OR significado_es LIKE ? OR significado_en LIKE ?
            ORDER BY caracter LIMIT 1000
            """,
            (pattern, pattern, pattern),
        ).fetchall()
        self.list.clear()
        for row in rows:
            level = f"N{row['jlpt']}" if row["jlpt"] else "sin nivel"
            meaning = row["significado_es"] or row["significado_en"] or "sin significado"
            item = QListWidgetItem(f"{row['caracter']}   {meaning}   | {level} | {row['trazos'] or '?'} trazos")
            item.setData(Qt.UserRole, row["id"])
            self.list.addItem(item)

    def _select_kanji(self, item):
        self.kanji_selected.emit(item.data(Qt.UserRole))


class ListsView(QWidget):
    def __init__(self, db_conn, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
        self.list = QListWidget()
        self.status = QLabel()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        title = QLabel("Listas")
        title.setProperty("class", "Title")
        layout.addWidget(title)
        layout.addWidget(self.status)
        layout.addWidget(self.list, 1)
        self.refresh()

    def refresh(self):
        rows = self.db_conn.execute(
            """
            SELECT l.nombre, l.descripcion, COUNT(lw.word_id) AS total
            FROM lista l LEFT JOIN lista_word lw ON lw.lista_id = l.id
            GROUP BY l.id ORDER BY l.nombre
            """
        ).fetchall()
        self.list.clear()
        for row in rows:
            self.list.addItem(f"{row['nombre']} ({row['total']} palabras) - {row['descripcion'] or ''}")
        if rows:
            self.status.setText(f"{len(rows)} listas disponibles.")
        else:
            self.status.setText(
                "No hay listas cargadas todavía. Las listas JLPT comunitarias se incorporarán en la siguiente carga de datos."
            )

from html import escape

from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
                               QLabel, QFrame, QComboBox, QLineEdit, QColorDialog, QListWidget)
from PySide6.QtCore import Qt, Signal

class DetailCardView(QWidget):
    back_requested = Signal()
    kanji_selected = Signal(int)
    
    def __init__(self, db_conn, translator_service):
        super().__init__()
        self.db_conn = db_conn
        self.translator_service = translator_service
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        
        # Botón volver
        self.btn_volver = QPushButton("← Volver")
        self.btn_volver.clicked.connect(self.back_requested.emit)
        self.btn_volver.setFixedWidth(100)
        layout.addWidget(self.btn_volver)
        
        # El Recuadro Grande
        self.big_box = QFrame()
        self.big_box.setProperty("class", "KanjiBox")
        self.big_box.setMinimumHeight(380)
        self.big_box.setMaximumHeight(460)
        big_box_layout = QVBoxLayout(self.big_box)
        big_box_layout.setContentsMargins(18, 18, 18, 18)
        
        self.lbl_big_text = QLabel()
        self.lbl_big_text.setProperty("class", "KanjiBig")
        self.lbl_big_text.setAlignment(Qt.AlignCenter)
        self.lbl_big_text.setWordWrap(True)
        self.lbl_big_text.setMinimumHeight(330)
        self.lbl_big_text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        big_box_layout.addWidget(self.lbl_big_text)
        
        layout.addWidget(self.big_box, stretch=1)
        
        # Detalles
        self.details_panel = QFrame()
        self.details_panel.setProperty("class", "Card")
        dp_layout = QVBoxLayout(self.details_panel)
        
        self.lbl_lectura = QLabel()
        self.lbl_lectura.setStyleSheet("font-size: 18px; color: #888;")
        dp_layout.addWidget(self.lbl_lectura)
        
        self.lbl_significado_es = QLabel()
        self.lbl_significado_es.setStyleSheet("font-size: 20px; font-weight: bold;")
        dp_layout.addWidget(self.lbl_significado_es)
        
        self.lbl_significado_en = QLabel()
        self.lbl_significado_en.setStyleSheet("font-size: 14px; font-style: italic;")
        dp_layout.addWidget(self.lbl_significado_en)

        self.phrases_list = QListWidget()
        self.phrases_list.setToolTip("Frases guardadas que contienen esta palabra")
        dp_layout.addWidget(QLabel("Frases donde aparece"))
        dp_layout.addWidget(self.phrases_list)

        self.lbl_tags = QLabel()
        self.lbl_tags.setTextInteractionFlags(Qt.TextSelectableByMouse)
        dp_layout.addWidget(self.lbl_tags)

        tag_row = QHBoxLayout()
        self.tag_name = QLineEdit()
        self.tag_name.setPlaceholderText("Nuevo tag")
        self.btn_add_tag = QPushButton("Crear tag")
        self.btn_add_tag.clicked.connect(self._add_tag)
        tag_row.addWidget(self.tag_name, 1)
        tag_row.addWidget(self.btn_add_tag)
        dp_layout.addLayout(tag_row)

        list_row = QHBoxLayout()
        self.lista_combo = QComboBox()
        self.btn_add_lista = QPushButton("Añadir a lista")
        self.btn_add_lista.clicked.connect(self._add_to_selected_list)
        self.lista_status = QLabel()
        list_row.addWidget(self.lista_combo, 1)
        list_row.addWidget(self.btn_add_lista)
        dp_layout.addLayout(list_row)
        dp_layout.addWidget(self.lista_status)
        
        layout.addWidget(self.details_panel)

        self.kanji_panel = QFrame()
        self.kanji_panel.setProperty("class", "Card")
        self.kanji_layout = QHBoxLayout(self.kanji_panel)
        self.kanji_layout.setContentsMargins(12, 8, 12, 8)
        layout.addWidget(self.kanji_panel)
        layout.addStretch()
        
    def show_word(self, word_id):
        cursor = self.db_conn.cursor()
        cursor.execute("SELECT * FROM word WHERE id = ?", (word_id,))
        word = cursor.fetchone()
        
        if not word: return
        self._word_id = word_id
        self._load_lists()
        
        self.lbl_big_text.setText(word['texto'])
        self.lbl_lectura.setText(f"{word['lectura_kana']} / {word['romaji']}")

        while self.kanji_layout.count():
            item = self.kanji_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        kanji_rows = self.db_conn.execute(
            """
            SELECT k.id, k.caracter
            FROM kanji k JOIN word_kanji wk ON wk.kanji_id = k.id
            WHERE wk.word_id = ? ORDER BY wk.posicion
            """,
            (word_id,),
        ).fetchall()
        for kanji in kanji_rows:
            button = QPushButton(kanji['caracter'])
            button.setProperty("class", "KanjiChip")
            button.setToolTip("Abrir ficha y grafo del kanji")
            button.clicked.connect(lambda checked=False, value=kanji['id']: self.kanji_selected.emit(value))
            self.kanji_layout.addWidget(button)
        if kanji_rows:
            self.kanji_layout.addStretch()
        
        # Lógica de traducción on-demand si no hay español
        sig_es = word['significado_es']
        if not sig_es:
            self.lbl_significado_es.setText("Traduciendo...")
            # Solicitamos la traducción prioritaria al servicio de fondo
            if self.translator_service:
                self.translator_service.solicitar_traduccion_prioritaria(word_id, word['significado_en'])
        else:
            self.lbl_significado_es.setText(sig_es)
            
        self.lbl_significado_en.setText(word['significado_en'])
        self._load_tags(word_id)
        self._load_phrases(word_id)

        for label in (self.lbl_big_text, self.lbl_lectura, self.lbl_significado_es, self.lbl_significado_en):
            label.setTextInteractionFlags(Qt.TextSelectableByMouse)

    def update_translation(self, word_id, translation):
        if getattr(self, "_word_id", None) == word_id:
            self.lbl_significado_es.setText(translation)

    def _load_phrases(self, word_id):
        self.phrases_list.clear()
        rows = self.db_conn.execute(
            """
            SELECT o.texto_ja, o.traduccion_es, o.fecha
            FROM oracion o JOIN oracion_word ow ON ow.oracion_id = o.id
            WHERE ow.word_id = ? ORDER BY o.fecha DESC LIMIT 100
            """,
            (word_id,),
        ).fetchall()
        for row in rows:
            translation = f" — {row['traduccion_es']}" if row["traduccion_es"] else ""
            self.phrases_list.addItem(f"{row['texto_ja']}{translation}")
        if not rows:
            self.phrases_list.addItem("Todavía no aparece en ninguna frase guardada.")

    def _load_lists(self):
        self.lista_combo.clear()
        rows = self.db_conn.execute("SELECT id, nombre FROM lista ORDER BY nombre").fetchall()
        for row in rows:
            self.lista_combo.addItem(row["nombre"], row["id"])
        self.btn_add_lista.setEnabled(bool(rows))

    def _load_tags(self, word_id):
        tags = self.db_conn.execute(
            "SELECT nombre, color FROM tag t JOIN word_tag wt ON wt.tag_id = t.id WHERE wt.word_id = ? ORDER BY nombre",
            (word_id,),
        ).fetchall()
        if tags:
            chips = " ".join(
                f'<span style="background-color:{escape(row["color"] or "#777777")}; color:white; padding:3px 8px;">{escape(row["nombre"])}</span>'
                for row in tags
            )
            self.lbl_tags.setText("Tags: " + chips)
        else:
            self.lbl_tags.setText("Tags: sin tags")
        self.lbl_tags.setTextFormat(Qt.RichText)

    def _add_tag(self):
        name = self.tag_name.text().strip()
        word_id = getattr(self, "_word_id", None)
        if not name or word_id is None:
            return
        color = QColorDialog.getColor()
        if not color.isValid():
            return
        self.db_conn.execute(
            "INSERT OR IGNORE INTO tag (nombre, color, es_sistema) VALUES (?, ?, 0)",
            (name, color.name()),
        )
        tag_id = self.db_conn.execute("SELECT id FROM tag WHERE nombre = ?", (name,)).fetchone()[0]
        self.db_conn.execute(
            "INSERT OR IGNORE INTO word_tag (word_id, tag_id) VALUES (?, ?)",
            (word_id, tag_id),
        )
        self.db_conn.commit()
        self.tag_name.clear()
        self._load_tags(word_id)

    def _add_to_selected_list(self):
        lista_id = self.lista_combo.currentData()
        if lista_id is None or not hasattr(self, "_word_id"):
            return
        self.db_conn.execute(
            "INSERT OR IGNORE INTO lista_word (lista_id, word_id) VALUES (?, ?)",
            (lista_id, self._word_id),
        )
        self.db_conn.commit()
        self.lista_status.setText("Palabra añadida a la lista.")

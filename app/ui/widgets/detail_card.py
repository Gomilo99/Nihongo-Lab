from html import escape

from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
                                QLabel, QFrame, QComboBox, QLineEdit, QColorDialog, QListWidget)
from PySide6.QtCore import Qt, Signal

from app.ui.widgets.conjugation_panel import PanelConjugacion


class DetailCardView(QWidget):
    back_requested = Signal()
    kanji_selected = Signal(int)
    edit_requested = Signal(int)  # Emite word_id para editar

    def __init__(self, db_conn, control_traduccion=None):
        super().__init__()
        self.db_conn = db_conn
        self.control_traduccion = control_traduccion
        self._word_id = None
        self._significado_es_previo = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 20, 30, 20)
        layout.setSpacing(10)

        # Botón volver y editar
        header_row = QHBoxLayout()
        self.btn_volver = QPushButton("← Volver")
        self.btn_volver.clicked.connect(self.back_requested.emit)
        self.btn_volver.setFixedWidth(100)
        header_row.addWidget(self.btn_volver)

        self.btn_editar = QPushButton("Editar")
        self.btn_editar.setToolTip("Editar esta palabra (Ctrl+E)")
        self.btn_editar.clicked.connect(self._emitir_editar)
        self.btn_editar.setFixedWidth(80)
        self.btn_editar.setEnabled(False)
        header_row.addWidget(self.btn_editar)

        header_row.addStretch()
        layout.addLayout(header_row)

        # Atajo Ctrl+E para editar
        from PySide6.QtGui import QShortcut, QKeySequence
        shortcut_editar = QShortcut(QKeySequence("Ctrl+E"), self)
        shortcut_editar.setContext(Qt.WidgetWithChildrenShortcut)
        shortcut_editar.activated.connect(self._emitir_editar)

        # ── Recuadro central (más compacto) ──────────────────────────────
        self.big_box = QFrame()
        self.big_box.setProperty("class", "KanjiBox")
        self.big_box.setMinimumHeight(130)
        self.big_box.setMaximumHeight(190)
        big_box_layout = QVBoxLayout(self.big_box)
        big_box_layout.setContentsMargins(16, 12, 16, 12)
        big_box_layout.setSpacing(4)

        self.lbl_big_text = QLabel()
        self.lbl_big_text.setProperty("class", "DetailWord")
        self.lbl_big_text.setAlignment(Qt.AlignCenter)
        self.lbl_big_text.setWordWrap(False)
        self.lbl_big_text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        big_box_layout.addWidget(self.lbl_big_text)

        self.lbl_lectura_box = QLabel()
        self.lbl_lectura_box.setProperty("class", "DetailReadingBox")
        self.lbl_lectura_box.setAlignment(Qt.AlignCenter)
        self.lbl_lectura_box.setTextInteractionFlags(Qt.TextSelectableByMouse)
        big_box_layout.addWidget(self.lbl_lectura_box)

        layout.addWidget(self.big_box)

        # ── Panel de detalles ─────────────────────────────────────────────
        self.details_panel = QFrame()
        self.details_panel.setProperty("class", "Card")
        dp_layout = QVBoxLayout(self.details_panel)
        dp_layout.setContentsMargins(14, 12, 14, 12)
        dp_layout.setSpacing(6)

        # Fila de nivel + tipo
        self.lbl_meta = QLabel()
        self.lbl_meta.setProperty("class", "Secondary")
        dp_layout.addWidget(self.lbl_meta)

        # Significado español
        self.lbl_significado_es = QLabel()
        self.lbl_significado_es.setProperty("class", "DetailMeaningEs")
        self.lbl_significado_es.setWordWrap(True)
        self.lbl_significado_es.setTextInteractionFlags(Qt.TextSelectableByMouse)
        dp_layout.addWidget(self.lbl_significado_es)

        # Significado inglés (más pequeño)
        self.lbl_significado_en = QLabel()
        self.lbl_significado_en.setProperty("class", "DetailMeaningEn")
        self.lbl_significado_en.setWordWrap(True)
        self.lbl_significado_en.setTextInteractionFlags(Qt.TextSelectableByMouse)
        dp_layout.addWidget(self.lbl_significado_en)

        # Tags
        self.lbl_tags = QLabel()
        self.lbl_tags.setTextInteractionFlags(Qt.TextSelectableByMouse)
        dp_layout.addWidget(self.lbl_tags)

        # Añadir tag
        tag_row = QHBoxLayout()
        self.tag_name = QLineEdit()
        self.tag_name.setPlaceholderText("Nuevo tag")
        self.btn_add_tag = QPushButton("Crear tag")
        self.btn_add_tag.clicked.connect(self._add_tag)
        tag_row.addWidget(self.tag_name, 1)
        tag_row.addWidget(self.btn_add_tag)
        dp_layout.addLayout(tag_row)

        # Añadir a lista
        list_row = QHBoxLayout()
        self.lista_combo = QComboBox()
        self.btn_add_lista = QPushButton("Añadir a lista")
        self.btn_add_lista.clicked.connect(self._add_to_selected_list)
        self.lista_status = QLabel()
        list_row.addWidget(self.lista_combo, 1)
        list_row.addWidget(self.btn_add_lista)
        dp_layout.addLayout(list_row)
        dp_layout.addWidget(self.lista_status)

        # Traducción de precisión (DeepL / Ollama), solo en modo local.
        self.precision_row = QWidget()
        precision_layout = QHBoxLayout(self.precision_row)
        precision_layout.setContentsMargins(0, 0, 0, 0)
        self.btn_retraducir_deepl = QPushButton("Re-traducir (DeepL)")
        self.btn_retraducir_deepl.clicked.connect(self._retraducir_deepl)
        self.combo_categoria = QComboBox()
        self.combo_categoria.addItem("Verbos", "verbos")
        self.combo_categoria.addItem("Idiomas y expresiones", "idiomas_expresiones")
        self.combo_categoria.addItem("Culturales", "culturales")
        self.combo_categoria.addItem("Onomatopeyas", "onomatopeyas")
        self.btn_refinar_ollama = QPushButton("Refinar (Ollama)")
        self.btn_refinar_ollama.clicked.connect(self._refinar_ollama)
        precision_layout.addWidget(self.btn_retraducir_deepl)
        precision_layout.addWidget(self.combo_categoria)
        precision_layout.addWidget(self.btn_refinar_ollama)
        dp_layout.addWidget(self.precision_row)

        layout.addWidget(self.details_panel)

        # ── Conjugaciones verbales ────────────────────────────────────────
        self.panel_conjugacion = PanelConjugacion(self.db_conn)
        layout.addWidget(self.panel_conjugacion)

        # ── Kanjis asociados ──────────────────────────────────────────────
        self.kanji_panel = QFrame()
        self.kanji_panel.setProperty("class", "Card")
        self.kanji_layout = QHBoxLayout(self.kanji_panel)
        self.kanji_layout.setContentsMargins(12, 8, 12, 8)
        self.kanji_panel.setVisible(False)
        layout.addWidget(self.kanji_panel)

        # ── Frases donde aparece ──────────────────────────────────────────
        phrases_label = QLabel("Frases donde aparece")
        phrases_label.setProperty("class", "Secondary")
        layout.addWidget(phrases_label)

        self.phrases_list = QListWidget()
        self.phrases_list.setToolTip("Frases guardadas que contienen esta palabra")
        self.phrases_list.setMaximumHeight(120)
        layout.addWidget(self.phrases_list)

        layout.addStretch()

    # ── Carga de datos ────────────────────────────────────────────────────

    def _emitir_editar(self):
        if self._word_id is not None:
            self.edit_requested.emit(self._word_id)

    def show_word(self, word_id):
        if word_id is None:
            return
        cursor = self.db_conn.cursor()
        cursor.execute("SELECT * FROM word WHERE id = ?", (word_id,))
        word = cursor.fetchone()
        if not word:
            return
        self._word_id = word_id
        self.btn_editar.setEnabled(True)
        self.lista_status.clear()
        self._load_lists()

        self.lbl_big_text.setText(word["texto"])
        self.lbl_lectura_box.setText(
            f"{word['lectura_kana'] or '—'}  ·  {word['romaji'] or '—'}"
        )

        # Meta: nivel JLPT + tipo
        level = f"N{word['jlpt']}" if word["jlpt"] else "Sin nivel"
        tipo = word["tipo"] or "Tipo no indicado"
        self.lbl_meta.setText(f"{level}  ·  {tipo}")

        # Kanjis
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
            button = QPushButton(kanji["caracter"])
            button.setProperty("class", "KanjiChip")
            button.setToolTip("Abrir ficha y grafo del kanji")
            button.clicked.connect(
                lambda checked=False, value=kanji["id"]: self.kanji_selected.emit(value)
            )
            self.kanji_layout.addWidget(button)
        if kanji_rows:
            self.kanji_layout.addStretch()
        self.kanji_panel.setVisible(bool(kanji_rows))

        # Significados
        sig_es = word["significado_es"]
        if not sig_es:
            self._significado_es_previo = "Traducción pendiente"
            if (
                self.control_traduccion
                and word["significado_en"]
                and self.control_traduccion.marian.disponible()
            ):
                self.lbl_significado_es.setText("Traduciendo…")
                self.control_traduccion.traducir_prioritaria(word_id, word["significado_en"])
            else:
                self.lbl_significado_es.setText("Traducción pendiente")
        else:
            self._significado_es_previo = sig_es
            self.lbl_significado_es.setText(sig_es)
        self.lbl_significado_en.setText(word["significado_en"] or "")

        self._configurar_precision(word["tipo"], word["texto"])
        self._load_tags(word_id)
        self._load_phrases(word_id)

        self.panel_conjugacion.mostrar_para(
            word_id, word["texto"], word["lectura_kana"],
            word["significado_es"], word["tipo"],
        )

        for label in (self.lbl_big_text, self.lbl_lectura_box,
                      self.lbl_significado_es, self.lbl_significado_en):
            label.setTextInteractionFlags(Qt.TextSelectableByMouse)

    def update_translation(self, word_id, translation):
        if getattr(self, "_word_id", None) == word_id:
            self._significado_es_previo = translation
            self.lbl_significado_es.setText(translation)

    def handle_translation_error(self, word_id, message):
        if getattr(self, "_word_id", None) == word_id:
            self.lbl_significado_es.setText(
                self._significado_es_previo or "Traducción pendiente"
            )
            self.lista_status.setText(message)

    def _configurar_precision(self, tipo, texto):
        """Ajusta los controles de precisión al tipo de palabra cargada."""
        disponible = self.control_traduccion is not None
        self.precision_row.setVisible(disponible)
        self.btn_retraducir_deepl.setEnabled(disponible)
        self.btn_refinar_ollama.setEnabled(disponible)
        if not disponible:
            return
        categoria = self._categoria_sugerida(tipo, texto)
        indice = self.combo_categoria.findData(categoria)
        if indice >= 0:
            self.combo_categoria.setCurrentIndex(indice)

    @staticmethod
    def _categoria_sugerida(tipo, texto):
        tipo = (tipo or "").lower()
        if tipo.startswith("v"):
            return "verbos"
        if tipo.startswith(("exp", "int")) or "expres" in tipo:
            return "idiomas_expresiones"
        if texto and all("\u30a0" <= c <= "\u30ff" for c in texto):
            return "onomatopeyas"
        return "culturales"

    def _retraducir_deepl(self):
        word_id = getattr(self, "_word_id", None)
        if word_id is None or not self.control_traduccion:
            return
        actual = self.lbl_significado_es.text()
        if actual and not actual.endswith("…"):
            self._significado_es_previo = actual
        self.lbl_significado_es.setText("Re-traduciendo con DeepL…")
        self.control_traduccion.lanzar_retranslate_deepl(word_id)

    def _refinar_ollama(self):
        word_id = getattr(self, "_word_id", None)
        if word_id is None or not self.control_traduccion:
            return
        categoria = self.combo_categoria.currentData() or "culturales"
        actual = self.lbl_significado_es.text()
        if actual and not actual.endswith("…"):
            self._significado_es_previo = actual
        self.lbl_significado_es.setText("Refinando con Ollama…")
        self.control_traduccion.lanzar_retranslate_ollama(word_id, categoria)

    def _load_phrases(self, word_id):
        self.phrases_list.clear()
        rows = self.db_conn.execute(
            """
            SELECT o.texto_ja, o.traduccion_es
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
            "SELECT nombre, color FROM tag t JOIN word_tag wt ON wt.tag_id = t.id "
            "WHERE wt.word_id = ? ORDER BY nombre",
            (word_id,),
        ).fetchall()
        if tags:
            chips = " ".join(
                f'<span style="background-color:{escape(row["color"] or "#777777")}; '
                f'color:white; padding:3px 8px; border-radius:4px;">'
                f'{escape(row["nombre"])}</span>'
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
        color = QColorDialog.getColor(parent=self)
        if not color.isValid():
            return
        self.db_conn.execute(
            "INSERT OR IGNORE INTO tag (nombre, color, es_sistema) VALUES (?, ?, 0)",
            (name, color.name()),
        )
        tag_id = self.db_conn.execute(
            "SELECT id FROM tag WHERE nombre = ?", (name,)
        ).fetchone()[0]
        self.db_conn.execute(
            "INSERT OR IGNORE INTO word_tag (word_id, tag_id) VALUES (?, ?)",
            (word_id, tag_id),
        )
        self.db_conn.commit()
        self.tag_name.clear()
        self._load_tags(word_id)

    def _add_to_selected_list(self):
        lista_id = self.lista_combo.currentData()
        if lista_id is None or self._word_id is None:
            return
        self.db_conn.execute(
            "INSERT OR IGNORE INTO lista_word (lista_id, word_id) VALUES (?, ?)",
            (lista_id, self._word_id),
        )
        self.db_conn.commit()
        self.lista_status.setText("Palabra añadida a la lista.")

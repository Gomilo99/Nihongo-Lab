from PySide6.QtCore import Qt, QSize, QTimer
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
    QFormLayout,
)

from app.ui.widgets.cards import ROW_ROLE, PhraseCardDelegate


class PhrasesView(QWidget):
    """Vista de frases con búsqueda, filtros y presentación tipo flashcard."""

    def __init__(self, db_conn, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
        self._phrase_id = None

        # ── Barra de búsqueda ──────────────────────────────────────────────
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar en frases japonesas o traducciones…")
        self.search.setClearButtonEnabled(True)
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(220)
        self._debounce.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda _: self._debounce.start())

        # ── Filtros ────────────────────────────────────────────────────────
        self.filter_origin = QComboBox()
        self.filter_origin.addItems(["Todas", "mia", "tatoeba", "corregida"])
        self.filter_origin.currentTextChanged.connect(self.refresh)

        self.sort_combo = QComboBox()
        self.sort_combo.addItems(["Más recientes", "Más antiguas", "Japonés A→Z"])
        self.sort_combo.currentTextChanged.connect(self.refresh)

        filters_row = QHBoxLayout()
        filters_row.addWidget(QLabel("Origen:"))
        filters_row.addWidget(self.filter_origin)
        filters_row.addWidget(QLabel("Ordenar:"))
        filters_row.addWidget(self.sort_combo)
        filters_row.addStretch()

        # ── Formulario de edición ──────────────────────────────────────────
        self.japanese = QLineEdit()
        self.japanese.setPlaceholderText("Frase en japonés")
        self.translation = QLineEdit()
        self.translation.setPlaceholderText("Traducción al español (opcional)")
        self.origin = QComboBox()
        self.origin.addItems(["mia", "tatoeba", "corregida"])
        self.tags = QLineEdit()
        self.tags.setPlaceholderText("Tags separados por comas")
        self.save_button = QPushButton("Guardar frase")
        self.save_button.clicked.connect(self._save)
        self.clear_button = QPushButton("Limpiar")
        self.clear_button.clicked.connect(self._clear_form)

        form_fields = QFormLayout()
        form_fields.addRow("Japonés:", self.japanese)
        form_fields.addRow("Traducción:", self.translation)
        form_fields.addRow("Origen:", self.origin)
        form_fields.addRow("Tags:", self.tags)

        form_actions = QHBoxLayout()
        form_actions.addStretch()
        form_actions.addWidget(self.clear_button)
        form_actions.addWidget(self.save_button)

        self.form_panel = QWidget()
        form_layout = QVBoxLayout(self.form_panel)
        form_layout.setContentsMargins(12, 12, 12, 12)
        form_layout.addLayout(form_fields)
        form_layout.addLayout(form_actions)
        self.form_panel.setVisible(False)

        self.toggle_form_btn = QPushButton("＋  Nueva frase")
        self.toggle_form_btn.setCheckable(True)
        self.toggle_form_btn.toggled.connect(self._toggle_form)

        # ── Estado y lista de resultados ───────────────────────────────────
        self.status = QLabel()
        self.status.setProperty("class", "Secondary")

        self.results = QListWidget()
        self.results.setSpacing(6)
        self.results.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.results.setItemDelegate(PhraseCardDelegate())
        self.results.itemClicked.connect(self._card_clicked)

        # ── Layout principal ───────────────────────────────────────────────
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(8)

        title = QLabel("Frases")
        title.setProperty("class", "Title")
        layout.addWidget(title)
        layout.addWidget(self.search)
        layout.addLayout(filters_row)
        layout.addWidget(self.toggle_form_btn)
        layout.addWidget(self.form_panel)
        layout.addWidget(self.status)
        layout.addWidget(self.results, 1)

        self.refresh()

    # ── Helpers ────────────────────────────────────────────────────────────

    def _toggle_form(self, checked):
        self.form_panel.setVisible(checked)
        if not checked:
            self._clear_form()
        self.toggle_form_btn.setText(
            "✕  Cerrar formulario" if checked else "＋  Nueva frase"
        )

    def refresh(self, _=None):
        text = self.search.text().strip()
        pattern = f"%{text}%"

        origin_filter = self.filter_origin.currentText()
        sort_key = self.sort_combo.currentText()

        origin_clause = ""
        params = [pattern, pattern]
        if origin_filter != "Todas":
            origin_clause = "AND origen = ?"
            params.append(origin_filter)

        order = {
            "Más recientes": "ORDER BY fecha DESC, id DESC",
            "Más antiguas": "ORDER BY fecha ASC, id ASC",
            "Japonés A→Z": "ORDER BY texto_ja ASC",
        }.get(sort_key, "ORDER BY fecha DESC, id DESC")

        rows = self.db_conn.execute(
            f"""
            SELECT id, texto_ja, traduccion_es, origen, fecha
            FROM oracion
            WHERE (texto_ja LIKE ? OR traduccion_es LIKE ?)
            {origin_clause}
            {order}
            LIMIT 500
            """,
            params,
        ).fetchall()

        self.results.clear()
        ids = [row["id"] for row in rows]
        tags_by = {}
        kanjis_by = {}
        if ids:
            qmarks = ",".join("?" for _ in ids)
            for r in self.db_conn.execute(
                f"SELECT ot.oracion_id AS oid, t.nombre, t.color FROM tag t "
                f"JOIN oracion_tag ot ON ot.tag_id = t.id "
                f"WHERE ot.oracion_id IN ({qmarks}) ORDER BY t.nombre",
                ids,
            ):
                tags_by.setdefault(r["oid"], []).append(
                    {"nombre": r["nombre"], "color": r["color"]}
                )
            for r in self.db_conn.execute(
                f"""
                SELECT ow.oracion_id AS oid, k.caracter, k.id AS kid
                FROM kanji k
                JOIN word_kanji wk ON wk.kanji_id = k.id
                JOIN oracion_word ow ON ow.word_id = wk.word_id
                WHERE ow.oracion_id IN ({qmarks})
                ORDER BY k.caracter
                """,
                ids,
            ):
                kanjis_by.setdefault(r["oid"], []).append(
                    {"caracter": r["caracter"], "id": r["kid"]}
                )

        for row in rows:
            data = dict(row)
            data["tags"] = tags_by.get(row["id"], [])
            data["kanjis"] = kanjis_by.get(row["id"], [])[:20]
            item = QListWidgetItem()
            item.setData(Qt.UserRole, row["id"])
            item.setData(ROW_ROLE, data)
            self.results.addItem(item)

        self.status.setText(f"{len(rows)} frases guardadas.")

    def _card_clicked(self, item):
        if item is None:
            return
        phrase_id = item.data(Qt.UserRole)
        if phrase_id is None:
            return
        phrase = self.db_conn.execute(
            "SELECT * FROM oracion WHERE id = ?", (phrase_id,)
        ).fetchone()
        if not phrase:
            return
        self._phrase_id = phrase_id
        self.japanese.setText(phrase["texto_ja"])
        self.translation.setText(phrase["traduccion_es"] or "")
        self.origin.setCurrentText(phrase["origen"] or "mia")
        tags = self.db_conn.execute(
            "SELECT t.nombre FROM tag t JOIN oracion_tag ot ON ot.tag_id = t.id "
            "WHERE ot.oracion_id = ? ORDER BY t.nombre",
            (phrase_id,),
        ).fetchall()
        self.tags.setText(", ".join(row["nombre"] for row in tags))
        self.save_button.setText("Actualizar frase")
        if not self.toggle_form_btn.isChecked():
            self.toggle_form_btn.setChecked(True)

    def _save(self):
        japanese = self.japanese.text().strip()
        if not japanese:
            self.status.setText("Escribe una frase en japonés antes de guardar.")
            return
        values = (japanese, self.translation.text().strip(), self.origin.currentText())
        try:
            if self._phrase_id is None:
                cursor = self.db_conn.execute(
                    "INSERT INTO oracion (texto_ja, traduccion_es, origen) VALUES (?, ?, ?)",
                    values,
                )
                phrase_id = cursor.lastrowid
            else:
                phrase_id = self._phrase_id
                self.db_conn.execute(
                    "UPDATE oracion SET texto_ja = ?, traduccion_es = ?, origen = ? WHERE id = ?",
                    (*values, phrase_id),
                )
                self.db_conn.execute("DELETE FROM oracion_tag WHERE oracion_id = ?", (phrase_id,))
                self.db_conn.execute("DELETE FROM oracion_word WHERE oracion_id = ?", (phrase_id,))

            self._link_words(phrase_id, japanese)
            self._save_tags(phrase_id)
            self.db_conn.commit()
        except Exception as exc:
            self.db_conn.rollback()
            self.status.setText(f"No se pudo guardar la frase: {exc}")
            return
        self.status.setText("Frase guardada y palabras relacionadas actualizadas.")
        self._clear_form()
        self.toggle_form_btn.setChecked(False)
        self.refresh()

    def _link_words(self, phrase_id, japanese):
        self.db_conn.execute(
            """
            INSERT OR IGNORE INTO oracion_word (oracion_id, word_id)
            SELECT ?, id FROM word
            WHERE texto != '' AND (
                instr(?, texto) > 0
                OR (lectura_kana IS NOT NULL AND lectura_kana != ''
                    AND instr(?, lectura_kana) > 0)
            )
            """,
            (phrase_id, japanese, japanese),
        )

    def _save_tags(self, phrase_id):
        for name in {v.strip() for v in self.tags.text().split(",") if v.strip()}:
            self.db_conn.execute(
                "INSERT OR IGNORE INTO tag (nombre, color, es_sistema) VALUES (?, '#777777', 0)",
                (name,),
            )
            tag_id = self.db_conn.execute(
                "SELECT id FROM tag WHERE nombre = ?", (name,)
            ).fetchone()[0]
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
        self.save_button.setText("Guardar frase")


# ── Tarjeta de frase ───────────────────────────────────────────────────────────

class _PhraseCard(QFrame):
    def __init__(self, row, tags=None, kanjis=None, parent=None):
        super().__init__(parent)
        self.setProperty("class", "PhraseCard")
        tags = tags or []
        kanjis = kanjis or []

        origin_colors = {
            "mia": "#4385c5",
            "tatoeba": "#4f9d69",
            "corregida": "#c69a2b",
        }
        origin = row["origen"] or "mia"
        color = origin_colors.get(origin, "#777777")

        badge = QLabel(origin)
        badge.setStyleSheet(
            f"background-color: {color}; color: white; padding: 2px 8px; "
            f"border-radius: 9px; font-size: 12px;"
        )
        badge.setFixedHeight(20)

        japanese_lbl = QLabel(row["texto_ja"])
        japanese_lbl.setProperty("class", "PhraseJapanese")
        japanese_lbl.setWordWrap(True)

        translation_lbl = QLabel(row["traduccion_es"] or "—")
        translation_lbl.setProperty("class", "PhraseTranslation")
        translation_lbl.setWordWrap(True)

        tags_text = "  ".join(f"#{tag['nombre']}" for tag in tags)
        tags_lbl = QLabel(tags_text or "Sin tags")
        tags_lbl.setProperty("class", "PhraseTags")
        tags_lbl.setWordWrap(True)

        kanji_text = " · ".join(kanji["caracter"] for kanji in kanjis)
        kanji_lbl = QLabel(f"Kanjis: {kanji_text or 'ninguno'}")
        kanji_lbl.setProperty("class", "PhraseKanjis")
        kanji_lbl.setWordWrap(True)

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.addWidget(japanese_lbl, 1)
        top_row.addWidget(badge)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(4)
        layout.addLayout(top_row)
        layout.addWidget(translation_lbl)
        layout.addWidget(tags_lbl)
        layout.addWidget(kanji_lbl)
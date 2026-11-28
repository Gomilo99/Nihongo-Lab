"""Dialog para agregar/editar palabras con búsqueda en JMdict local."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.data.db import get_connection


@dataclass
class WordCandidate:
    """Candidato de palabra desde JMdict local."""
    word_id: int
    texto: str
    lectura_kana: str
    romaji: str
    tipo: str
    jlpt: Optional[int]
    significado_en: str
    significado_es: Optional[str]
    fuente_es: Optional[str]
    usually_kana: bool
    nota: Optional[str] = None


class JMdictSearcher:
    """Busca palabras en la base de datos local JMdict."""

    def __init__(self, db_conn):
        self.db_conn = db_conn

    def buscar(self, query: str, limite: int = 20) -> list[WordCandidate]:
        """Busca por texto, lectura_kana o significado_en."""
        query = query.strip()
        if not query:
            return []

        # Primero búsqueda exacta
        exact = self.db_conn.execute("""
            SELECT id, texto, lectura_kana, romaji, tipo, jlpt,
                   significado_en, significado_es, fuente_es, usually_kana, nota
            FROM word
            WHERE texto = ? OR lectura_kana = ?
            LIMIT ?
        """, (query, query, limite)).fetchall()

        results = [self._row_to_candidate(r) for r in exact]

        if len(results) < limite:
            # Búsqueda por prefijo
            prefix = f"{query}%"
            prefix_results = self.db_conn.execute("""
                SELECT id, texto, lectura_kana, romaji, tipo, jlpt,
                       significado_en, significado_es, fuente_es, usually_kana, nota
                FROM word
                WHERE (texto LIKE ? OR lectura_kana LIKE ?)
                  AND id NOT IN ({})
                LIMIT ?
            """.format(','.join('?' for _ in exact) if exact else 'SELECT 1 WHERE 0'),
                [prefix, prefix] + [r.word_id for r in exact] + [limite - len(results)]
            ).fetchall()
            results.extend(self._row_to_candidate(r) for r in prefix_results)

        if len(results) < limite:
            # Búsqueda por significado en inglés
            meaning = f"%{query}%"
            meaning_results = self.db_conn.execute("""
                SELECT id, texto, lectura_kana, romaji, tipo, jlpt,
                       significado_en, significado_es, fuente_es, usually_kana, nota
                FROM word
                WHERE significado_en LIKE ?
                  AND id NOT IN ({})
                LIMIT ?
            """.format(','.join('?' for _ in results) if results else 'SELECT 1 WHERE 0'),
                [meaning] + [r.word_id for r in results] + [limite - len(results)]
            ).fetchall()
            results.extend(self._row_to_candidate(r) for r in meaning_results)

        return results[:limite]

    def _row_to_candidate(self, row) -> WordCandidate:
        return WordCandidate(
            word_id=row[0],
            texto=row[1],
            lectura_kana=row[2] or "",
            romaji=row[3] or "",
            tipo=row[4] or "",
            jlpt=row[5],
            significado_en=row[6] or "",
            significado_es=row[7],
            fuente_es=row[8],
            usually_kana=bool(row[9]),
            nota=row[10],
        )

    def obtener_por_id(self, word_id: int) -> Optional[WordCandidate]:
        row = self.db_conn.execute("""
            SELECT id, texto, lectura_kana, romaji, tipo, jlpt,
                   significado_en, significado_es, fuente_es, usually_kana, nota
            FROM word WHERE id = ?
        """, (word_id,)).fetchone()
        return self._row_to_candidate(row) if row else None


class FuriganaAligner:
    """Alinea kanji con su lectura usando heurísticas simples."""

    def __init__(self):
        pass

    def _es_kanji(self, c: str) -> bool:
        return '\u4e00' <= c <= '\u9fff'

    def _es_hiragana(self, c: str) -> bool:
        return '\u3040' <= c <= '\u309f'

    def _es_katakana(self, c: str) -> bool:
        return '\u30a0' <= c <= '\u30ff'

    def alinear(self, texto: str, lectura_kana: str) -> list[dict]:
        """
        Alineación simple: divide en segmentos kanji + okurigana.
        Para verbos/adjetivos: kanji stem + okurigana.
        Para sustantivos: kanji completos con lectura completa.
        """
        if not texto or not lectura_kana:
            return []

        # Detectar si termina en okurigana (hiragana al final)
        okurigana = ""
        i = len(texto) - 1
        while i >= 0 and self._es_hiragana(texto[i]):
            okurigana = texto[i] + okurigana
            i -= 1

        kanji_stem = texto[:i+1]

        segmentos = []

        if kanji_stem:
            # Si tenemos lectura para el stem, usarla; si no, la total menos okurigana
            if okurigana:
                # Buscar la lectura del okurigana al final de lectura_kana
                okuri_len = len(okurigana)
                if len(lectura_kana) >= okuri_len:
                    lectura_stem = lectura_kana[:-okuri_len]
                    lectura_okuri = lectura_kana[-okuri_len:]
                else:
                    lectura_stem = lectura_kana
                    lectura_okuri = ""
            else:
                lectura_stem = lectura_kana
                lectura_okuri = ""

            # Para el stem kanji, si tiene un solo kanji o es compuesto
            # Mostrar cada kanji individualmente si es corto, sino el stem completo
            if len(kanji_stem) <= 3:
                for c in kanji_stem:
                    if self._es_kanji(c):
                        segmentos.append({
                            'texto': c,
                            'lectura': lectura_stem,  # lectura completa del stem
                            'es_kanji': True,
                        })
                    else:
                        segmentos.append({
                            'texto': c,
                            'lectura': c,
                            'es_kanji': False,
                        })
            else:
                segmentos.append({
                    'texto': kanji_stem,
                    'lectura': lectura_stem,
                    'es_kanji': True,
                })

        if okurigana:
            segmentos.append({
                'texto': okurigana,
                'lectura': okurigana,
                'es_kanji': False,
            })

        if not segmentos and texto:
            # Fallback: palabra completa
            segmentos.append({
                'texto': texto,
                'lectura': lectura_kana,
                'es_kanji': any(self._es_kanji(c) for c in texto),
            })

        return segmentos


class AddWordDialog(QDialog):
    """Dialog para agregar nueva palabra desde JMdict local."""

    palabra_guardada = Signal(int)  # Emite word_id

    def __init__(self, db_conn, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
        self.searcher = JMdictSearcher(db_conn)
        self.aligner = FuriganaAligner()
        self._candidatos: list[WordCandidate] = []
        self._candidato_seleccionado: Optional[WordCandidate] = None
        self._word_id_editando = None
        self._modo = "nueva"  # "nueva" o "editar"

        self.setWindowTitle("Nueva palabra")
        self.setMinimumSize(650, 500)
        self.setModal(True)
        self.resize(700, 580)

        self._setup_ui()
        self._conectar_senales()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        # TabWidget principal
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)

        # === TAB 1: BUSCAR ===
        self.tab_buscar = QWidget()
        tab_buscar_layout = QVBoxLayout(self.tab_buscar)
        tab_buscar_layout.setContentsMargins(12, 12, 12, 12)
        tab_buscar_layout.setSpacing(8)

        search_row = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Escribe palabra (kanji, kana, romaji o significado en inglés)...")
        self.search_input.setClearButtonEnabled(True)
        self.btn_buscar = QPushButton("Buscar")
        self.btn_buscar.setDefault(True)
        search_row.addWidget(self.search_input, 1)
        search_row.addWidget(self.btn_buscar)
        tab_buscar_layout.addLayout(search_row)

        self.lista_resultados = QListWidget()
        self.lista_resultados.setMinimumHeight(150)
        self.lista_resultados.setMaximumHeight(250)
        tab_buscar_layout.addWidget(self.lista_resultados)

        self.lbl_resultado_info = QLabel("Escribe un término y pulsa Buscar")
        self.lbl_resultado_info.setStyleSheet("color: #888;")
        tab_buscar_layout.addWidget(self.lbl_resultado_info)

        tab_buscar_layout.addStretch()
        self.tabs.addTab(self.tab_buscar, "🔍 Buscar")

        # === TAB 2: DETALLES ===
        self.tab_detalles = QWidget()
        self.tab_detalles.setEnabled(False)
        tab_detalles_layout = QVBoxLayout(self.tab_detalles)
        tab_detalles_layout.setContentsMargins(12, 12, 12, 12)
        tab_detalles_layout.setSpacing(8)

        # Scroll area para el formulario
        from PySide6.QtWidgets import QScrollArea
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        form_widget = QWidget()
        details_layout = QFormLayout(form_widget)
        details_layout.setContentsMargins(8, 8, 8, 8)
        details_layout.setSpacing(8)
        details_layout.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)

        self.txt_texto = QLineEdit()
        self.txt_lectura = QLineEdit()
        self.txt_romaji = QLineEdit()
        self.txt_tipo = QLineEdit()
        self.spin_jlpt = QSpinBox()
        self.spin_jlpt.setRange(0, 5)
        self.spin_jlpt.setSpecialValueText("Sin nivel")
        self.spin_jlpt.setSuffix(" (N5=5 ... N1=1)")
        self.txt_significado_en = QTextEdit()
        self.txt_significado_en.setMaximumHeight(80)
        self.txt_significado_es = QTextEdit()
        self.txt_significado_es.setMaximumHeight(80)
        self.combo_fuente_es = QComboBox()
        self.combo_fuente_es.addItems([
            "jmdict", "wiktionary", "katakana_en", "marianmt", "ollama", "deepl", "manual", "traduccion_auto"
        ])
        self.check_usually_kana = QCheckBox("Normalmente en kana (uk)")
        self.txt_nota = QTextEdit()
        self.txt_nota.setMaximumHeight(60)

        details_layout.addRow("Texto (kanji/kana):", self.txt_texto)
        details_layout.addRow("Lectura (hiragana):", self.txt_lectura)
        details_layout.addRow("Romaji:", self.txt_romaji)
        details_layout.addRow("Tipo (POS):", self.txt_tipo)
        details_layout.addRow("JLPT:", self.spin_jlpt)
        details_layout.addRow("Significado EN:", self.txt_significado_en)
        details_layout.addRow("Significado ES:", self.txt_significado_es)
        details_layout.addRow("Fuente ES:", self.combo_fuente_es)
        details_layout.addRow("", self.check_usually_kana)
        details_layout.addRow("Nota:", self.txt_nota)

        scroll.setWidget(form_widget)
        tab_detalles_layout.addWidget(scroll)
        self.tabs.addTab(self.tab_detalles, "📝 Detalles")

        # === TAB 3: FURIGANA ===
        self.tab_furigana = QWidget()
        self.tab_furigana.setEnabled(False)
        tab_furigana_layout = QVBoxLayout(self.tab_furigana)
        tab_furigana_layout.setContentsMargins(12, 12, 12, 12)
        tab_furigana_layout.setSpacing(8)

        self.lbl_furigana = QLabel("(Selecciona un candidato en la pestaña Buscar para ver el desglose)")
        self.lbl_furigana.setWordWrap(True)
        self.lbl_furigana.setStyleSheet("font-family: monospace; font-size: 13px; padding: 10px;")
        self.lbl_furigana.setAlignment(Qt.AlignTop)
        tab_furigana_layout.addWidget(self.lbl_furigana)
        tab_furigana_layout.addStretch()
        self.tabs.addTab(self.tab_furigana, "🔤 Furigana")

        # === Botones (siempre visibles) ===
        self.button_box = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel
        )
        self.button_box.button(QDialogButtonBox.Ok).setText("Guardar")
        self.button_box.button(QDialogButtonBox.Cancel).setText("Cancelar")
        self.btn_ok = self.button_box.button(QDialogButtonBox.Ok)
        self.btn_ok.setEnabled(False)
        layout.addWidget(self.button_box)

        # Conectar cambio de pestaña
        self.tabs.currentChanged.connect(self._on_tab_changed)

    def _on_tab_changed(self, index):
        """Callback cuando cambia la pestaña."""
        # Si va a la pestaña Furigana (2) sin candidato, volver a Detalles
        if index == 2 and not self._candidato_seleccionado:
            self.tabs.setCurrentIndex(1)

    def _conectar_senales(self):
        self.btn_buscar.clicked.connect(self._buscar)
        self.search_input.returnPressed.connect(self._buscar)
        self.lista_resultados.itemClicked.connect(self._candidato_seleccionado_ui)
        self.button_box.accepted.connect(self._guardar)
        self.button_box.rejected.connect(self.reject)

        # Habilitar OK cuando hay texto válido
        self.txt_texto.textChanged.connect(self._validar_formulario)
        self.txt_significado_en.textChanged.connect(self._validar_formulario)

    def _buscar(self):
        query = self.search_input.text().strip()
        if not query:
            return

        self._candidatos = self.searcher.buscar(query)
        self.lista_resultados.clear()

        if not self._candidatos:
            self.lbl_resultado_info.setText(f"Sin resultados para '{query}'")
            self.tab_detalles.setEnabled(True)
            self._limpiar_formulario()
            return

        self.lbl_resultado_info.setText(f"{len(self._candidatos)} candidato(s) encontrado(s)")
        for c in self._candidatos:
            jlpt = f"N{c.jlpt}" if c.jlpt else "—"
            item = QListWidgetItem(
                f"{c.texto}  [{c.lectura_kana}]  {c.significado_en[:50]}...  (JLPT: {jlpt})"
            )
            item.setData(Qt.UserRole, c.word_id)
            self.lista_resultados.addItem(item)

        # Seleccionar el primero
        self.lista_resultados.setCurrentRow(0)
        self._candidato_seleccionado_ui(self.lista_resultados.item(0))

    def _candidato_seleccionado_ui(self, item):
        if item is None:
            return
        word_id = item.data(Qt.UserRole)
        candidato = next((c for c in self._candidatos if c.word_id == word_id), None)
        if candidato:
            self._cargar_candidato(candidato)

    def _cargar_candidato(self, c: WordCandidate):
        self._candidato_seleccionado = c
        self.txt_texto.setText(c.texto)
        self.txt_lectura.setText(c.lectura_kana)
        self.txt_romaji.setText(c.romaji)
        self.txt_tipo.setText(c.tipo)
        self.spin_jlpt.setValue(c.jlpt or 0)
        self.txt_significado_en.setPlainText(c.significado_en)
        self.txt_significado_es.setPlainText(c.significado_es or "")
        fuente = c.fuente_es or "jmdict"
        if self.combo_fuente_es.findText(fuente) < 0:
            self.combo_fuente_es.addItem(fuente)
        self.combo_fuente_es.setCurrentText(fuente)
        self.check_usually_kana.setChecked(c.usually_kana)
        self.txt_nota.setPlainText(c.nota or "")
        self.tab_detalles.setEnabled(True)
        self.tab_furigana.setEnabled(True)
        self.btn_ok.setEnabled(True)

        # Furigana
        segmentos = self.aligner.alinear(c.texto, c.lectura_kana)
        texto_furigana = " + ".join(
            f"{s['texto']}[{s['lectura']}]" if s['es_kanji'] else s['texto']
            for s in segmentos
        )
        self.lbl_furigana.setText(f"{c.texto} = {texto_furigana}")
        # Cambiar a pestaña Detalles
        self.tabs.setCurrentIndex(1)

    def _limpiar_formulario(self):
        self._candidato_seleccionado = None
        for w in (self.txt_texto, self.txt_lectura, self.txt_romaji, self.txt_tipo,
                  self.txt_significado_en, self.txt_significado_es, self.txt_nota):
            if hasattr(w, 'clear'):
                w.clear()
            elif hasattr(w, 'setPlainText'):
                w.setPlainText("")
        self.spin_jlpt.setValue(0)
        self.combo_fuente_es.setCurrentIndex(0)
        self.check_usually_kana.setChecked(False)
        self.tab_detalles.setEnabled(True)
        self.tab_furigana.setEnabled(False)
        self.lbl_furigana.setText("(Selecciona un candidato en la pestaña Buscar para ver desglose)")
        self.btn_ok.setEnabled(False)

    def _validar_formulario(self):
        """Valida los campos obligatorios y habilita el botón Guardar.

        Devuelve True solo si hay texto y significado en inglés.
        """
        tiene_texto = bool(self.txt_texto.text().strip())
        tiene_significado_en = bool(self.txt_significado_en.toPlainText().strip())
        valido = tiene_texto and tiene_significado_en
        self.btn_ok.setEnabled(valido)
        return valido

    def _guardar(self):
        if not self._validar_formulario():
            return

        texto = self.txt_texto.text().strip()
        lectura = self.txt_lectura.text().strip()
        romaji = self.txt_romaji.text().strip()
        tipo = self.txt_tipo.text().strip()
        jlpt = self.spin_jlpt.value() or None
        sig_en = self.txt_significado_en.toPlainText().strip()
        sig_es = self.txt_significado_es.toPlainText().strip() or None
        fuente_es = self.combo_fuente_es.currentText()
        usually_kana = self.check_usually_kana.isChecked()
        nota = self.txt_nota.toPlainText().strip() or None

        if not texto or not sig_en:
            QMessageBox.warning(self, "Error", "Texto y significado EN son obligatorios")
            return

        cursor = self.db_conn.cursor()
        try:
            if self._modo == "editar" and self._word_id_editando:
                cursor.execute("""
                    UPDATE word SET texto=?, lectura_kana=?, romaji=?, tipo=?, jlpt=?,
                        significado_en=?, significado_es=?, fuente_es=?, usually_kana=?, nota=?
                    WHERE id=?
                """, (texto, lectura, romaji, tipo, jlpt, sig_en, sig_es, fuente_es,
                      usually_kana, nota, self._word_id_editando))
                word_id = self._word_id_editando
            else:
                cursor.execute("""
                    INSERT INTO word (texto, lectura_kana, romaji, tipo, jlpt,
                        significado_en, significado_es, fuente_es, usually_kana, nota)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (texto, lectura, romaji, tipo, jlpt, sig_en, sig_es, fuente_es,
                      usually_kana, nota))
                word_id = cursor.lastrowid

            # Guardar desglose furigana en word_part
            if texto and lectura:
                segmentos = self.aligner.alinear(texto, lectura)
                cursor.execute("DELETE FROM word_part WHERE word_id = ?", (word_id,))
                for i, seg in enumerate(segmentos):
                    cursor.execute("""
                        INSERT INTO word_part (word_id, segmento, lectura, es_kanji, orden)
                        VALUES (?, ?, ?, ?, ?)
                    """, (word_id, seg['texto'], seg['lectura'], seg['es_kanji'], i))

            self.db_conn.commit()
            self._word_id_guardado = word_id
            self.palabra_guardada.emit(word_id)
            self.accept()

        except Exception as e:
            self.db_conn.rollback()
            QMessageBox.critical(self, "Error", f"No se pudo guardar: {e}")

    def cargar_para_editar(self, word_id: int):
        """Carga palabra existente para edición."""
        self._modo = "editar"
        self._word_id_editando = word_id
        self.setWindowTitle("Editar palabra")
        self.btn_buscar.setEnabled(False)
        self.search_input.setEnabled(False)

        candidato = self.searcher.obtener_por_id(word_id)
        if candidato:
            self._candidatos = [candidato]
            self._cargar_candidato(candidato)
            self.tab_detalles.setEnabled(True)
            self.tab_furigana.setEnabled(True)
            self.btn_ok.setEnabled(True)


def abrir_dialogo_nueva_palabra(db_conn, parent=None) -> Optional[int]:
    """Función helper para abrir el dialog y retornar word_id si se guardó."""
    dialog = AddWordDialog(db_conn, parent)
    result = dialog.exec()
    if result == QDialog.Accepted:
        # El word_id se emite via signal, pero podemos retornarlo si guardamos
        return getattr(dialog, '_word_id_guardado', None)
    return None
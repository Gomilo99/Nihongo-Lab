from __future__ import annotations

import threading

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.entorno import en_modo_cliente
from app.services.practica import guardar_oracion_practica, verificar_objetivos
from app.services.practice_anki import exportar_tsv, importar_tsv
from app.services.srs import CALIFICACIONES, calificar, deshacer_ultima
from app.services.traduccion_parrafos import traducir_deepl, traducir_ollama


class PracticeView(QWidget):
    navigate_random_requested = Signal()

    def __init__(self, db_conn, sesion, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
        self.sesion = sesion
        self.tabs = QTabWidget()

        self.selector = PracticeSelector(db_conn, sesion)
        self.writer = PracticeWriter(db_conn, sesion)
        self.flashcards = PracticeFlashcards(db_conn, sesion)

        self.tabs.addTab(self.selector, "Seleccionar")
        self.tabs.addTab(self.writer, "Redacción")
        self.tabs.addTab(self.flashcards, "Flashcards")
        self.tabs.currentChanged.connect(self._tab_changed)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        title = QLabel("Práctica")
        title.setProperty("class", "Title")
        layout.addWidget(title)
        layout.addWidget(self.tabs)

    def refresh_selection(self):
        self.selector.refresh()
        self.writer.refresh()
        self.flashcards.refresh()

    def set_selection(self, palabra_ids=None, kanji_ids=None, origen="manual"):
        self.sesion.reemplazar(palabra_ids, kanji_ids, origen)
        self.refresh_selection()

    def _tab_changed(self, _index):
        self.refresh_selection()


class PracticeSelector(QWidget):
    def __init__(self, db_conn, sesion, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
        self.sesion = sesion

        self.jlpt = QComboBox()
        self.jlpt.addItems(["Todos", "N5", "N4", "N3", "N2", "N1", "Sin nivel"])
        self.tag = QComboBox()

        self.tipo = QComboBox()
        self.tipo.addItems(["Palabras", "Kanji", "Palabras y kanji"])

        filters = QHBoxLayout()
        filters.addWidget(QLabel("Tipo:"))
        filters.addWidget(self.tipo)
        filters.addWidget(QLabel("JLPT:"))
        filters.addWidget(self.jlpt)
        filters.addWidget(QLabel("Tag:"))
        filters.addWidget(self.tag)

        self.buscar = QPushButton("Buscar selección")
        self.buscar.clicked.connect(self._buscar)
        filters.addWidget(self.buscar)
        filters.addStretch()

        self.disponibles = QListWidget()
        self.seleccion = QListWidget()
        self.disponibles.itemDoubleClicked.connect(self._añadir_item)
        self.seleccion.itemDoubleClicked.connect(self._quitar_item)

        columnas = QHBoxLayout()
        columnas.addWidget(self._panel("Disponibles", self.disponibles), 1)
        columnas.addWidget(self._panel("Selección", self.seleccion), 1)

        actions = QHBoxLayout()
        self.pending = QPushButton("Cargar repasos pendientes de hoy")
        self.pending.clicked.connect(self._cargar_pendientes)
        self.exportar = QPushButton("Exportar TSV para Anki")
        self.importar = QPushButton("Importar TSV")
        self.exportar.clicked.connect(self._exportar)
        self.importar.clicked.connect(self._importar)
        actions.addWidget(self.pending)
        actions.addWidget(self.exportar)
        actions.addWidget(self.importar)
        actions.addStretch()

        layout = QVBoxLayout(self)
        layout.addLayout(filters)
        layout.addLayout(columnas)
        layout.addLayout(actions)

        self._refresh_tags()
        self.refresh()

    def _panel(self, titulo, lista):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel(titulo))
        layout.addWidget(lista)
        return panel

    def _refresh_tags(self):
        self.tag.clear()
        self.tag.addItem("Todos los tags", None)
        for fila in self.db_conn.execute(
            "SELECT id, nombre FROM tag ORDER BY es_sistema DESC, nombre"
        ):
            self.tag.addItem(fila["nombre"], fila["id"])

    def refresh(self):
        self.seleccion.clear()
        for word_id in self.sesion.palabra_ids:
            fila = self.db_conn.execute(
                "SELECT texto, lectura_kana FROM word WHERE id = ?", (word_id,)
            ).fetchone()
            if fila:
                item = QListWidgetItem(f"{fila['texto']} · {fila['lectura_kana'] or ''}")
                item.setData(Qt.UserRole, ("word", word_id))
                self.seleccion.addItem(item)
        for kanji_id in self.sesion.kanji_ids:
            fila = self.db_conn.execute(
                "SELECT caracter, significado_es FROM kanji WHERE id = ?", (kanji_id,)
            ).fetchone()
            if fila:
                item = QListWidgetItem(f"{fila['caracter']} · {fila['significado_es'] or ''}")
                item.setData(Qt.UserRole, ("kanji", kanji_id))
                self.seleccion.addItem(item)

    def _buscar(self):
        self.disponibles.clear()
        tipo = self.tipo.currentText()
        jlpt = self.jlpt.currentText()
        tag_id = self.tag.currentData()

        if tipo in ("Palabras", "Palabras y kanji"):
            clauses = []
            params = []
            if jlpt.startswith("N"):
                clauses.append("w.jlpt = ?")
                params.append(int(jlpt[1]))
            elif jlpt == "Sin nivel":
                clauses.append("w.jlpt IS NULL")
            if tag_id is not None:
                clauses.append("wt.tag_id = ?")
                params.append(tag_id)
            join = "JOIN word_tag wt ON wt.word_id = w.id" if tag_id is not None else ""
            where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            rows = self.db_conn.execute(
                f"""
                SELECT DISTINCT w.id, w.texto, w.lectura_kana
                FROM word w {join} {where}
                ORDER BY RANDOM() LIMIT 100
                """,
                params,
            ).fetchall()
            for fila in rows:
                item = QListWidgetItem(f"Palabra: {fila['texto']} · {fila['lectura_kana'] or ''}")
                item.setData(Qt.UserRole, ("word", fila["id"]))
                self.disponibles.addItem(item)

        if tipo in ("Kanji", "Palabras y kanji"):
            clauses = []
            params = []
            if jlpt.startswith("N"):
                clauses.append("k.jlpt = ?")
                params.append(int(jlpt[1]))
            elif jlpt == "Sin nivel":
                clauses.append("k.jlpt IS NULL")
            where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            join = ""
            if tag_id is not None:
                join = (
                    "JOIN word_kanji wk ON wk.kanji_id = k.id "
                    "JOIN word_tag wt ON wt.word_id = wk.word_id "
                )
                if where:
                    where += f" AND wt.tag_id = ?"
                else:
                    where = "WHERE wt.tag_id = ?"
                params.append(tag_id)
            rows = self.db_conn.execute(
                f"""
                SELECT DISTINCT k.id, k.caracter, k.significado_es
                FROM kanji k {join} {where}
                ORDER BY RANDOM() LIMIT 100
                """,
                params,
            ).fetchall()
            for fila in rows:
                item = QListWidgetItem(f"Kanji: {fila['caracter']} · {fila['significado_es'] or ''}")
                item.setData(Qt.UserRole, ("kanji", fila["id"]))
                self.disponibles.addItem(item)

    def _añadir_item(self, item):
        tipo, item_id = item.data(Qt.UserRole)
        if tipo == "word" and item_id not in self.sesion.palabra_ids:
            self.sesion.palabra_ids.append(item_id)
        if tipo == "kanji" and item_id not in self.sesion.kanji_ids:
            self.sesion.kanji_ids.append(item_id)
        self.refresh()

    def _quitar_item(self, item):
        tipo, item_id = item.data(Qt.UserRole)
        if tipo == "word":
            self.sesion.palabra_ids = [i for i in self.sesion.palabra_ids if i != item_id]
        else:
            self.sesion.kanji_ids = [i for i in self.sesion.kanji_ids if i != item_id]
        self.refresh()

    def _cargar_pendientes(self):
        filas = self.db_conn.execute(
            """
            SELECT tipo, elemento_id FROM estudio_progreso
            WHERE proximo_repaso IS NOT NULL AND proximo_repaso <= date('now', 'localtime')
            ORDER BY proximo_repaso, tipo, elemento_id
            LIMIT 100
            """
        ).fetchall()
        self.sesion.reemplazar(
            palabra_ids=[row["elemento_id"] for row in filas if row["tipo"] == "word"],
            kanji_ids=[row["elemento_id"] for row in filas if row["tipo"] == "kanji"],
            origen="repaso",
        )
        self.refresh()

    def _exportar(self):
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar baraja", "", "TSV (*.tsv)")
        if not ruta:
            return
        exportar_tsv(
            self.db_conn,
            ruta,
            "mixed",
            {
                "word": self.sesion.palabra_ids,
                "kanji": self.sesion.kanji_ids,
            },
        )

    def _importar(self):
        ruta, _ = QFileDialog.getOpenFileName(self, "Importar baraja", "", "TSV (*.tsv)")
        if not ruta:
            return
        resultado = importar_tsv(self.db_conn, ruta)
        coincidencias = resultado["coincidencias"]
        for fila in coincidencias:
            if fila["_tipo"] == "kanji":
                if fila["_id"] not in self.sesion.kanji_ids:
                    self.sesion.kanji_ids.append(fila["_id"])
            elif fila["_id"] not in self.sesion.palabra_ids:
                self.sesion.palabra_ids.append(fila["_id"])
        self.refresh()


class PracticeWriter(QWidget):
    translation_finished = Signal(str, str, str)

    def __init__(self, db_conn, sesion, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
        self.sesion = sesion
        self.saved_phrase_id = None
        self._translation_running = False
        self.targets = QListWidget()
        self.japanese = QPlainTextEdit()
        self.translation_es = QPlainTextEdit()
        self.translation_en = QPlainTextEdit()
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.saved_phrases = QComboBox()
        self.load_saved = QPushButton("Cargar frase guardada")
        self.load_saved.clicked.connect(self._cargar_guardada)
        self.translation_finished.connect(self._translation_result)

        top = QHBoxLayout()
        top.addWidget(self._targets_panel(), 1)
        top.addWidget(self._text_panel(), 2)

        actions = QHBoxLayout()
        self.verify = QPushButton("Verificar")
        self.save = QPushButton("Guardar frase")
        self.provider = QComboBox()
        self.provider.addItems(["Ollama", "DeepL"])
        self.trans_es = QPushButton("Traducir al español")
        self.trans_en = QPushButton("Traducir al inglés")
        self.verify.clicked.connect(self._verificar)
        self.save.clicked.connect(self._guardar)
        self.trans_es.clicked.connect(lambda: self._traducir("es"))
        self.trans_en.clicked.connect(lambda: self._traducir("en"))
        actions.addWidget(self.verify)
        actions.addWidget(self.save)
        actions.addWidget(self.provider)
        actions.addWidget(self.trans_es)
        actions.addWidget(self.trans_en)

        layout = QVBoxLayout(self)
        saved_row = QHBoxLayout()
        saved_row.addWidget(QLabel("Párrafos guardados:"))
        saved_row.addWidget(self.saved_phrases, 1)
        saved_row.addWidget(self.load_saved)
        layout.addLayout(saved_row)
        layout.addLayout(top)
        layout.addLayout(actions)
        layout.addWidget(self.status)
        if en_modo_cliente():
            self.provider.setVisible(False)
            self.trans_es.setVisible(False)
            self.trans_en.setVisible(False)
        self.refresh()

    def _targets_panel(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.addWidget(QLabel("Palabras objetivo"))
        layout.addWidget(self.targets)
        return panel

    def _text_panel(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.addWidget(QLabel("Oración en japonés"))
        layout.addWidget(self.japanese)
        layout.addWidget(QLabel("Traducción al español"))
        layout.addWidget(self.translation_es)
        layout.addWidget(QLabel("Traducción al inglés"))
        layout.addWidget(self.translation_en)
        return panel

    def refresh(self):
        self.targets.clear()
        for word_id in self.sesion.palabra_ids:
            fila = self.db_conn.execute(
                "SELECT texto, lectura_kana, significado_es FROM word WHERE id = ?",
                (word_id,),
            ).fetchone()
            if fila:
                self.targets.addItem(
                    QListWidgetItem(
                        f"○ {fila['texto']} · {fila['lectura_kana'] or ''} · {fila['significado_es'] or ''}"
                    )
                )
        selected_id = self.saved_phrases.currentData()
        self.saved_phrases.clear()
        self.saved_phrases.addItem("Nueva oración", None)
        for fila in self.db_conn.execute(
            "SELECT id, texto_ja FROM oracion ORDER BY fecha DESC, id DESC LIMIT 300"
        ):
            self.saved_phrases.addItem(
                f"{fila['texto_ja'][:70]}",
                int(fila["id"]),
            )
        if selected_id is not None:
            index = self.saved_phrases.findData(selected_id)
            if index >= 0:
                self.saved_phrases.setCurrentIndex(index)

    def _cargar_guardada(self):
        phrase_id = self.saved_phrases.currentData()
        if phrase_id is None:
            self.saved_phrase_id = None
            self.status.setText("Preparado para una oración nueva.")
            return
        fila = self.db_conn.execute(
            "SELECT texto_ja, traduccion_es, traduccion_en FROM oracion WHERE id = ?",
            (phrase_id,),
        ).fetchone()
        if fila is None:
            self.status.setText("No se encontró la frase guardada.")
            return
        self.saved_phrase_id = int(phrase_id)
        self.japanese.setPlainText(fila["texto_ja"] or "")
        self.translation_es.setPlainText(fila["traduccion_es"] or "")
        self.translation_en.setPlainText(fila["traduccion_en"] or "")
        self.status.setText("Frase guardada cargada.")

    def _verificar(self):
        resultado = verificar_objetivos(
            self.db_conn, self.japanese.toPlainText(), self.sesion.palabra_ids
        )
        usadas = sum(bool(valor) for valor in resultado.values())
        for indice, word_id in enumerate(self.sesion.palabra_ids):
            item = self.targets.item(indice)
            if item:
                texto = item.text()
                item.setText(("● " if resultado.get(word_id) else "○ ") + texto.lstrip("●○ "))
        self.status.setText(
            f"Usaste {usadas} de {len(self.sesion.palabra_ids)} palabras objetivo."
        )

    def _guardar(self):
        texto = self.japanese.toPlainText().strip()
        if not texto:
            self.status.setText("Escribe una oración antes de guardar.")
            return
        if self.saved_phrase_id is None:
            oracion_id = guardar_oracion_practica(
                self.db_conn,
                texto,
                self.translation_es.toPlainText().strip(),
                self.translation_en.toPlainText().strip(),
            )
        else:
            oracion_id = self.saved_phrase_id
            self.db_conn.execute(
                """
                UPDATE oracion SET texto_ja = ?, traduccion_es = ?,
                    traduccion_en = ? WHERE id = ?
                """,
                (
                    texto,
                    self.translation_es.toPlainText().strip(),
                    self.translation_en.toPlainText().strip(),
                    oracion_id,
                ),
            )
            self.db_conn.commit()
        marcadores = ",".join("?" for _ in self.sesion.palabra_ids)
        if marcadores:
            self.db_conn.execute(
                f"""
                INSERT OR IGNORE INTO oracion_word (oracion_id, word_id)
                SELECT ?, id FROM word
                WHERE id IN ({marcadores})
                AND (instr(?, texto) > 0
                    OR (lectura_kana IS NOT NULL AND instr(?, lectura_kana) > 0))
                """,
                (oracion_id, *self.sesion.palabra_ids, texto, texto),
            )
        self.db_conn.commit()
        self.status.setText("Frase guardada.")

    def _traducir(self, destino):
        texto = self.japanese.toPlainText().strip()
        if not texto:
            self.status.setText("Escribe una oración antes de traducir.")
            return
        if en_modo_cliente():
            self.status.setText("La traducción de párrafos solo está disponible en modo completo.")
            return
        if self._translation_running:
            self.status.setText("Espera a que termine la traducción actual.")
            return
        proveedor = self.provider.currentText()
        campo = self.translation_es if destino == "es" else self.translation_en
        existente = campo.toPlainText().strip()
        if self.saved_phrase_id is not None and existente and QMessageBox.question(
            self,
            "Reemplazar traducción",
            "Esta frase ya tiene una traducción guardada. ¿Quieres reemplazarla?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        ) != QMessageBox.Yes:
            return
        self._translation_running = True
        self.trans_es.setEnabled(False)
        self.trans_en.setEnabled(False)
        self.status.setText("Traduciendo con el servicio seleccionado...")

        def worker():
            try:
                if proveedor == "DeepL":
                    resultado = traducir_deepl(texto, "ES" if destino == "es" else "EN")
                else:
                    resultado = traducir_ollama(texto, destino)
                self.translation_finished.emit(destino, resultado, "")
            except Exception as exc:
                self.translation_finished.emit(destino, "", str(exc))

        threading.Thread(target=worker, daemon=True).start()

    @Slot(str, str, str)
    def _translation_result(self, destino, resultado, error):
        self._translation_running = False
        self.trans_es.setEnabled(True)
        self.trans_en.setEnabled(True)
        if error:
            self.status.setText(error)
            return
        campo = self.translation_es if destino == "es" else self.translation_en
        campo.setPlainText(resultado)
        if self.saved_phrase_id is not None:
            columna = "traduccion_es" if destino == "es" else "traduccion_en"
            self.db_conn.execute(
                f"UPDATE oracion SET {columna} = ? WHERE id = ?",
                (resultado, self.saved_phrase_id),
            )
            self.db_conn.commit()
        self.status.setText("Traducción completada y guardada." if self.saved_phrase_id else "Traducción completada.")


class PracticeFlashcards(QWidget):
    def __init__(self, db_conn, sesion, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
        self.sesion = sesion
        self.cola = []
        self.indice = 0
        self.reverso = False
        self.card = QLabel()
        self.card.setAlignment(Qt.AlignCenter)
        self.card.setWordWrap(True)
        self.card.setMinimumHeight(260)
        self.card.setStyleSheet("font-size: 24px;")
        self.status = QLabel()

        buttons = QHBoxLayout()
        self.voltear = QPushButton("Voltear")
        self.voltear.clicked.connect(self._voltear)
        buttons.addWidget(self.voltear)
        for valor, nombre in CALIFICACIONES.items():
            boton = QPushButton(nombre)
            boton.clicked.connect(lambda _checked=False, v=valor: self._calificar(v))
            buttons.addWidget(boton)
        self.undo = QPushButton("Deshacer")
        self.undo.clicked.connect(self._deshacer)
        buttons.addWidget(self.undo)

        layout = QVBoxLayout(self)
        layout.addWidget(self.status)
        layout.addWidget(self.card, 1)
        layout.addLayout(buttons)
        self.refresh()

    def refresh(self):
        self.cola = []
        for word_id in self.sesion.palabra_ids:
            self.cola.append(("word", word_id))
        for kanji_id in self.sesion.kanji_ids:
            self.cola.append(("kanji", kanji_id))
        self.indice = 0
        self.reverso = False
        self._mostrar()

    def _mostrar(self):
        if not self.cola:
            self.card.setText("Añade palabras o kanji desde «Seleccionar».")
            self.status.setText("0 tarjetas")
            return
        if self.indice >= len(self.cola):
            self.indice = 0
        tipo, item_id = self.cola[self.indice]
        if tipo == "word":
            fila = self.db_conn.execute(
                "SELECT texto, lectura_kana, romaji, significado_es, significado_en FROM word WHERE id = ?",
                (item_id,),
            ).fetchone()
            if fila:
                if not self.reverso:
                    texto = fila["texto"]
                else:
                    texto = "\n".join(
                        parte for parte in (
                            fila["lectura_kana"],
                            fila["romaji"],
                            fila["significado_es"],
                            fila["significado_en"],
                        ) if parte
                    )
        else:
            fila = self.db_conn.execute(
                "SELECT caracter, onyomi, kunyomi, significado_es, significado_en FROM kanji WHERE id = ?",
                (item_id,),
            ).fetchone()
            if fila:
                texto = fila["caracter"] if not self.reverso else "\n".join(
                    parte for parte in (
                        fila["onyomi"], fila["kunyomi"],
                        fila["significado_es"], fila["significado_en"],
                    ) if parte
                )
        self.card.setText(texto)
        self.status.setText(f"{self.indice + 1} de {len(self.cola)}")

    def _voltear(self):
        self.reverso = not self.reverso
        self._mostrar()

    def _calificar(self, valor):
        if not self.cola:
            return
        tipo, item_id = self.cola[self.indice]
        calificar(self.db_conn, tipo, item_id, valor)
        self.indice = (self.indice + 1) % len(self.cola)
        self.reverso = False
        self._mostrar()

    def _deshacer(self):
        if not self.cola:
            return
        tipo, item_id = self.cola[max(0, self.indice - 1) % len(self.cola)]
        deshacer_ultima(self.db_conn, tipo, item_id)
        self.status.setText("Última calificación deshecha.")

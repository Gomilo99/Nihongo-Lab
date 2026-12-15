from PySide6.QtWidgets import (QMainWindow, QWidget, QHBoxLayout, QStackedWidget,
                                QVBoxLayout, QLabel, QComboBox, QCheckBox, QProgressBar, QScrollArea,
                                QPushButton, QApplication, QLineEdit)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette, QPixmap

from app.ui.styles import get_stylesheet, active_palette
from app.ui.widgets.sidebar import Sidebar
from app.ui.widgets.randomizer import RandomizerView
from app.ui.widgets.detail_card import DetailCardView
from app.ui.widgets.kanji_graph import KanjiGraphView
from app.ui.widgets.catalog_views import KanjiIndexView, ListsView
from app.ui.widgets.dictionary_view import DictionaryView
from app.ui.widgets.phrases_view import PhrasesView
from app.ui.widgets.practice_view import PracticeView
from app.ui.widgets.add_word_dialog import AddWordDialog
from app.ui.widgets.about_dialog import AboutDialog
from app.ui.widgets.cards import ROW_ROLE
from app.ajustes import leer_ajuste, escribir_ajuste
from app.data.db import registrar_palabra_consultada
from app.entorno import en_modo_cliente, ruta_logo
from app.services.sesion_estudio import SesionEstudio
from app import version


def _numero(valor: int) -> str:
    """Miles con punto, como se espera en español."""
    return f"{valor:,}".replace(",", ".")


class MainWindow(QMainWindow):
    def __init__(self, db_conn, control_traduccion=None):
        super().__init__()
        self.db_conn = db_conn
        self.control_traduccion = control_traduccion
        self.modo_cliente = en_modo_cliente()
        # "auto" sigue el modo claro/oscuro del sistema operativo.
        self.current_theme = leer_ajuste("tema", "auto") or "auto"
        self._history = []
        self._current_nav_id = "random"
        
        self.setWindowTitle(version.titulo_ventana())
        self.setMinimumSize(600, 400)
        self.resize(1100, 700) # Tamaño inicial sugerido, pero permite achicar
        
        # Central widget and layout
        central_widget = QWidget()
        central_widget.setObjectName("MainContent")
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Sidebar
        self.sidebar = Sidebar()
        self.sidebar.navigation_requested.connect(self.navigate)
        main_layout.addWidget(self.sidebar)
        
        # Contenedor principal de vistas (Stacked Widget)
        self.stacked_views = QStackedWidget()
        main_layout.addWidget(self.stacked_views, stretch=1)
        
        # Crear vistas
        self.randomizer_view = RandomizerView(self.db_conn)
        self.randomizer_view.word_selected.connect(self.show_word_detail)
        self.randomizer_view.practice_requested.connect(self._iniciar_practica)
        self.sesion_estudio = SesionEstudio()
        self.practice_view = PracticeView(self.db_conn, self.sesion_estudio)
        self.practice_view.navigate_random_requested.connect(
            lambda: self.navigate("random")
        )
        
        self.detail_view = DetailCardView(self.db_conn, self.control_traduccion)
        self.detail_view.back_requested.connect(self._go_back)
        self.detail_view.kanji_selected.connect(self.show_kanji)
        self.detail_view.edit_requested.connect(self._editar_palabra_desde_detalle)
        self.detail_scroll = QScrollArea()
        self.detail_scroll.setWidgetResizable(True)
        self.detail_scroll.setFrameShape(QScrollArea.NoFrame)
        self.detail_scroll.setWidget(self.detail_view)

        self.kanji_view = KanjiGraphView(self.db_conn)
        self.kanji_view.word_selected.connect(self.show_word_detail)
        self.kanji_view.back_requested.connect(self._go_back)
        self.kanji_view.edit_requested.connect(self._editar_kanji)

        self.dictionary_view = DictionaryView(self.db_conn, self.control_traduccion)
        self.dictionary_view.word_selected.connect(self.show_word_detail)
        self.kanji_index_view = KanjiIndexView(self.db_conn)
        self.kanji_index_view.kanji_selected.connect(self.show_kanji)
        self.lists_view = ListsView(self.db_conn)
        self.lists_view.word_selected.connect(self.show_word_detail)
        self.phrases_view = PhrasesView(self.db_conn)
        
        self.settings_view = self.create_settings_view()
        if self.control_traduccion:
            self.control_traduccion.progreso.connect(self._translation_progress)
            self.control_traduccion.error.connect(self._translation_error)
            self.control_traduccion.traduccion_actualizada.connect(
                self._traduccion_actualizada
            )
            self.control_traduccion.traduccion_fallida.connect(
                self._traduccion_fallida
            )
            self.control_traduccion.marianmt_finalizado.connect(
                self._on_marian_finalizado
            )
        
        # Agregar vistas al stack
        self.stacked_views.addWidget(self.randomizer_view) # index 0
        self.stacked_views.addWidget(self.detail_scroll)   # index 1
        self.stacked_views.addWidget(self.kanji_view)      # vista interna de kanji
        self.stacked_views.addWidget(self.kanji_index_view) # vista interna de kanji
        self.stacked_views.addWidget(self.dictionary_view)
        self.stacked_views.addWidget(self.lists_view)
        self.stacked_views.addWidget(self.phrases_view)
        self.stacked_views.addWidget(self.practice_view)
        self.stacked_views.addWidget(self.settings_view)

        # Vistas alcanzables desde el sidebar (nav_id -> vista)
        self._section_views = {
            "random": self.randomizer_view,
            "kanji": self.kanji_index_view,
            "dict": self.dictionary_view,
            "lists": self.lists_view,
            "phrases": self.phrases_view,
            "practice": self.practice_view,
            "settings": self.settings_view,
        }
        # Secciones que deben recargarse al entrar desde el sidebar
        self._refreshable_sections = {"kanji", "dict", "lists", "phrases"}

        self.apply_theme(self.current_theme)

        # Re-aplica el tema automático si el sistema cambia de claro a oscuro.
        try:
            style_hints = QApplication.instance().styleHints()
            style_hints.colorSchemeChanged.connect(self._on_system_scheme_changed)
        except (AttributeError, TypeError):
            pass
        
    def create_settings_view(self):
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(30, 30, 30, 30)
        
        title = QLabel("Ajustes")
        title.setProperty("class", "Title")
        layout.addWidget(title)
        
        layout.addWidget(QLabel("Tema visual:"))
        self.combo_theme = QComboBox()
        self.combo_theme.addItem("Automático (según el sistema)", "auto")
        self.combo_theme.addItem("Washi (claro papel)", "washi")
        self.combo_theme.addItem("Sakura (claro rosa)", "sakura")
        self.combo_theme.addItem("Matcha (claro verde)", "matcha")
        self.combo_theme.addItem("Momiji (claro otoño)", "momiji")
        self.combo_theme.addItem("Murasaki (claro violeta)", "murasaki")
        self.combo_theme.addItem("Sumi (oscuro grafito)", "sumi")
        self.combo_theme.addItem("Umi (oscuro azul)", "umi")
        indice_tema = self.combo_theme.findData(self.current_theme)
        if indice_tema >= 0:
            self.combo_theme.setCurrentIndex(indice_tema)
        self.combo_theme.currentIndexChanged.connect(self._on_theme_selected)
        layout.addWidget(self.combo_theme)

        self.lbl_traduccion = QLabel("Traducción automática inglés → español:")
        layout.addWidget(self.lbl_traduccion)
        self.translation_check = QCheckBox("Activar traducción masiva en segundo plano")
        if not self.modo_cliente:
            self.translation_check.setChecked(bool(leer_ajuste("traduccion_masiva", False)))
        self.translation_check.toggled.connect(self._toggle_translation)
        layout.addWidget(self.translation_check)
        self.translation_progress = QProgressBar()
        self.translation_progress.setRange(0, 1)
        self.translation_progress.setValue(0)
        layout.addWidget(self.translation_progress)
        self.translation_status = QLabel("Desactivada")
        layout.addWidget(self.translation_status)

        # --- Traducción híbrida (MarianMT, Ollama, DeepL) ---
        self.lbl_hibrida = QLabel(
            "Traducción de glosas (inglés → español) y refinado de precisión:"
        )
        layout.addWidget(self.lbl_hibrida)
        self.lbl_hibrida_estado = QLabel()
        self.lbl_hibrida_estado.setWordWrap(True)
        layout.addWidget(self.lbl_hibrida_estado)

        self.hybrid_actions = QWidget()
        hybrid_layout = QHBoxLayout(self.hybrid_actions)
        hybrid_layout.setContentsMargins(0, 0, 0, 0)
        self.btn_marian = QPushButton("Traducir pendientes (MarianMT)")
        self.btn_marian.clicked.connect(self._run_marian)
        hybrid_layout.addWidget(self.btn_marian)
        self.btn_detener_marian = QPushButton("Detener")
        self.btn_detener_marian.setEnabled(False)
        self.btn_detener_marian.clicked.connect(self._detener_marian)
        hybrid_layout.addWidget(self.btn_detener_marian)
        self.combo_categoria = QComboBox()
        self.combo_categoria.addItem("Verbos", "verbos")
        self.combo_categoria.addItem("Idiomas y expresiones", "idiomas_expresiones")
        self.combo_categoria.addItem("Culturales", "culturales")
        self.combo_categoria.addItem("Onomatopeyas", "onomatopeyas")
        hybrid_layout.addWidget(self.combo_categoria)
        self.btn_ollama = QPushButton("Refinar lote (Ollama)")
        self.btn_ollama.clicked.connect(self._run_ollama)
        hybrid_layout.addWidget(self.btn_ollama)
        layout.addWidget(self.hybrid_actions)

        # --- DeepL API Key ---
        layout.addWidget(QLabel("Clave API DeepL (para re-traducción de precisión):"))
        self.deepl_key_input = QLineEdit()
        self.deepl_key_input.setPlaceholderText("Pega tu clave DeepL aquí (formato: xxxx:fx)")
        self.deepl_key_input.setEchoMode(QLineEdit.Password)
        self.deepl_key_input.setText(leer_ajuste("deepl_api_key", ""))
        self.deepl_key_input.textChanged.connect(lambda t: escribir_ajuste("deepl_api_key", t))
        layout.addWidget(self.deepl_key_input)
        self.btn_show_deepl = QPushButton("Mostrar")
        self.btn_show_deepl.setCheckable(True)
        self.btn_show_deepl.toggled.connect(lambda checked: self.deepl_key_input.setEchoMode(QLineEdit.Normal if checked else QLineEdit.Password))
        layout.addWidget(self.btn_show_deepl)

        self._actualizar_estado_hibrida()

        # ── Acerca de y fuentes ──────────────────────────────────────────
        self.logo_acerca = QLabel()
        self.logo_acerca.setAlignment(Qt.AlignCenter)
        pixmap = QPixmap(str(ruta_logo()))
        if not pixmap.isNull():
            self.logo_acerca.setPixmap(
                pixmap.scaled(80, 80, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
        layout.addWidget(self.logo_acerca)
        layout.addWidget(QLabel("Acerca de y fuentes:"))
        self.lbl_acerca = QLabel(
            "Datos: JMdict y KANJIDIC2 (EDRDG), Wikcionario, Tatoeba y KanjiVG. "
            "Licencias, fuentes, traducción e IA, privacidad y estado de la build "
            "en los créditos completos."
        )
        self.lbl_acerca.setWordWrap(True)
        self.lbl_acerca.setProperty("class", "Secondary")
        layout.addWidget(self.lbl_acerca)

        self.lbl_creditos = QLabel(
            "<b>Hecho por Jesús Hernández (Gomilo99)</b> con ayuda de IA. "
            "Algunas traducciones pueden tener errores."
        )
        self.lbl_creditos.setWordWrap(True)
        self.lbl_creditos.setProperty("class", "Secondary")
        layout.addWidget(self.lbl_creditos)

        self.lbl_version_ajustes = QLabel(version.etiqueta_version())
        self.lbl_version_ajustes.setProperty("class", "Secondary")
        layout.addWidget(self.lbl_version_ajustes)
        self.btn_creditos = QPushButton("Ver créditos completos…")
        self.btn_creditos.clicked.connect(self._abrir_creditos)
        layout.addWidget(self.btn_creditos)

        if self.modo_cliente:
            # Versión cliente: solo datos locales, sin red ni traducción.
            for widget in (self.lbl_traduccion, self.translation_check,
                           self.translation_progress, self.lbl_hibrida,
                           self.lbl_hibrida_estado, self.hybrid_actions,
                           self.deepl_key_input, self.btn_show_deepl):
                widget.setVisible(False)
            self.translation_status.setText(
                "No disponible en la versión cliente (solo datos locales)."
            )

        layout.addStretch()
        return w

    def _abrir_creditos(self):
        """Abre el diálogo con licencias, IA, privacidad y diagnóstico."""
        dialogo = AboutDialog(self.db_conn, self.control_traduccion, self)
        dialogo.exec()

    def _toggle_translation(self, enabled):
        """Activa o pausa la traducción masiva con MarianMT."""
        if self.modo_cliente or not self.control_traduccion:
            return
        escribir_ajuste("traduccion_masiva", bool(enabled))
        if enabled:
            self.translation_status.setText(
                "Traduciendo todos los pendientes con MarianMT..."
            )
            self.btn_marian.setEnabled(False)
            self.btn_detener_marian.setEnabled(True)
            self.control_traduccion.lanzar_marianmt(limite=0)
        else:
            self.control_traduccion.cancelar()
            self.translation_status.setText("Pausa")

    def _traduccion_actualizada(self, word_id: int, translation: str):
        """Refresca la ficha abierta y el diccionario tras una traducción."""
        self.detail_view.update_translation(word_id, translation)
        self.dictionary_view.actualizar_fila_traduccion(word_id, translation)

    def _traduccion_fallida(self, word_id: int, message: str):
        """Restaura el texto previo en la ficha o diccionario si falla la traducción."""
        self.detail_view.handle_translation_error(word_id, message)
        self.dictionary_view.detail.handle_translation_error(word_id, message)

    def _translation_progress(self, done, total):
        self.translation_progress.setRange(0, max(total, 1))
        self.translation_progress.setValue(done)
        self.translation_status.setText(f"{done} de {total} traducciones completadas")

    def _translation_error(self, message):
        self.translation_status.setText(message)

    def _actualizar_estado_hibrida(self):
        if not self.control_traduccion:
            self.lbl_hibrida_estado.setText("Servicios no disponibles.")
            self.btn_marian.setEnabled(False)
            self.btn_ollama.setEnabled(False)
            return
        try:
            self.lbl_hibrida_estado.setText(
                f"{self.control_traduccion.estado_modelos()}  ·  "
                f"{self.control_traduccion.estado_deepl()}"
            )
        except Exception as exc:  # pragma: no cover - defensivo
            self.lbl_hibrida_estado.setText(f"Estado no disponible: {exc}")
        self._actualizar_contador_marian()

    def _actualizar_contador_marian(self):
        """Muestra cuántas glosas inglesas siguen sin traducción al español."""
        if not self.control_traduccion:
            return
        pendientes = self.control_traduccion.contar_pendientes_marian()
        self.btn_marian.setText(
            f"Traducir pendientes (MarianMT): {_numero(pendientes)}"
        )
        self.btn_marian.setEnabled(
            pendientes > 0 and not self.btn_detener_marian.isEnabled()
        )

    def _run_marian(self):
        if self.modo_cliente or not self.control_traduccion:
            return
        self.translation_status.setText(
            "Traduciendo todos los pendientes con MarianMT..."
        )
        self.btn_marian.setEnabled(False)
        self.btn_detener_marian.setEnabled(True)
        self.control_traduccion.lanzar_marianmt(limite=0)

    def _detener_marian(self):
        if not self.control_traduccion:
            return
        self.control_traduccion.cancelar()
        self.btn_detener_marian.setEnabled(False)
        self.translation_status.setText("Deteniendo el lote de MarianMT...")

    def _on_marian_finalizado(self, guardadas: int):
        self.btn_detener_marian.setEnabled(False)
        self.translation_status.setText(
            f"MarianMT terminó: {_numero(guardadas)} glosas traducidas al español."
        )
        self._actualizar_contador_marian()

    def _run_ollama(self):
        if self.modo_cliente or not self.control_traduccion:
            return
        categoria = self.combo_categoria.currentData() or "culturales"
        self.translation_status.setText(f"Refinando lote «{categoria}» con Ollama...")
        self.control_traduccion.lanzar_ollama_batch(categoria)
        
    def _on_theme_selected(self, _index):
        tema = self.combo_theme.currentData() or "washi"
        escribir_ajuste("tema", tema)
        self.apply_theme(tema)

    def _on_system_scheme_changed(self, *_args):
        # Solo reacciona si el tema elegido es "auto".
        if self.current_theme == "auto":
            self.apply_theme("auto")

    def apply_theme(self, theme_name):
        self.current_theme = theme_name
        self.setStyleSheet(get_stylesheet(theme_name))
        colores = active_palette()
        background = QColor(colores["bg_main"])
        texto = QColor(colores["text_main"])
        # Paleta global: cualquier QWidget sin regla de fondo en el QSS cae en
        # palette().window(). Sin esto hereda la paleta del sistema y en Windows
        # en modo oscuro se ve negro aunque el tema elegido sea claro.
        app = QApplication.instance()
        if app is not None:
            paleta_app = app.palette()
            paleta_app.setColor(QPalette.Window, background)
            paleta_app.setColor(QPalette.Base, background)
            paleta_app.setColor(QPalette.WindowText, texto)
            paleta_app.setColor(QPalette.Text, texto)
            app.setPalette(paleta_app)
        for widget in (self.centralWidget(), self.stacked_views, self.detail_scroll):
            palette = widget.palette()
            palette.setColor(QPalette.Window, background)
            palette.setColor(QPalette.Base, background)
            widget.setAutoFillBackground(True)
            widget.setPalette(palette)
        viewport = self.detail_scroll.viewport()
        viewport_palette = viewport.palette()
        viewport_palette.setColor(QPalette.Window, background)
        viewport_palette.setColor(QPalette.Base, background)
        viewport.setAutoFillBackground(True)
        viewport.setPalette(viewport_palette)
        # Los colores enriquecidos (resaltado raíz/sufijo) se incrustan como
        # HTML, así que hay que repintarlos al cambiar de tema.
        if hasattr(self, "detail_view"):
            self.detail_view.panel_conjugacion.refrescar_tema()
        
    def navigate(self, nav_id):
        view = self._section_views.get(nav_id)
        if view is None:
            # Sección sin vista propia (p. ej. "Práctica"): no cambiar de vista
            # y devolver el sidebar a la sección realmente visible.
            self.sidebar.set_active(self._current_nav_id)
            return
        if nav_id in self._refreshable_sections:
            if nav_id == "dict":
                # Refrescar conservando el texto de búsqueda actual
                self.dictionary_view.refresh(self.dictionary_view.search.text())
            else:
                view.refresh()
        if nav_id == "settings":
            self._actualizar_contador_marian()
        self._current_nav_id = nav_id
        self._history.clear()
        self.stacked_views.setCurrentWidget(view)

    def _iniciar_practica(self, palabra_ids):
        self.sesion_estudio.reemplazar(
            palabra_ids=palabra_ids,
            kanji_ids=[],
            origen="random",
        )
        self.practice_view.refresh_selection()
        self.navigate("practice")

    def show_word_detail(self, word_id):
        self._open_view(self.detail_scroll)
        registrar_palabra_consultada(self.db_conn, word_id)
        self.detail_view.show_word(word_id)

    def show_kanji(self, kanji_id):
        self._open_view(self.kanji_view)
        self.kanji_view.show_kanji(kanji_id)

    def _open_view(self, target):
        """Muestra `target` guardando la vista actual en el historial de vuelta."""
        current = self.stacked_views.currentWidget()
        if current is target:
            return
        if not self._history or self._history[-1] is not current:
            self._history.append(current)
        self.stacked_views.setCurrentWidget(target)

    def _go_back(self):
        """Vuelve a la vista anterior; al agotar el historial, al inicio."""
        if self._history:
            target = self._history.pop()
        else:
            target = self.randomizer_view
            self.sidebar.set_active("random")
        self.stacked_views.setCurrentWidget(target)

    def _editar_palabra_desde_detalle(self, word_id: int):
        """Abre el diálogo de edición para la palabra desde la ficha de detalle."""
        dialog = AddWordDialog(self.db_conn, self)
        dialog.cargar_para_editar(word_id)
        dialog.palabra_guardada.connect(self._on_palabra_guardada_global)
        dialog.exec()

    def _on_palabra_guardada_global(self, word_id: int):
        """Recarga la ficha de detalle si la palabra editada es la que se está viendo."""
        if hasattr(self.detail_view, '_word_id') and self.detail_view._word_id == word_id:
            self.detail_view.show_word(word_id)
        # También recargar el diccionario si está visible
        self.dictionary_view.refresh(self.dictionary_view.search.text())

    def _editar_kanji(self, kanji_id: int):
        """Abre diálogo para editar kanji (por ahora muestra info)."""
        from PySide6.QtWidgets import QMessageBox
        row = self.db_conn.execute("SELECT * FROM kanji WHERE id = ?", (kanji_id,)).fetchone()
        if row:
            info = (
                f"Kanji: {row['caracter']}\n"
                f"Significado: {row['significado_es'] or row['significado_en'] or 'Pendiente'}\n"
                f"Onyomi: {row['onyomi'] or '—'}\n"
                f"Kunyomi: {row['kunyomi'] or '—'}\n"
                f"Trazos: {row['trazos'] or '—'}\n"
                f"JLPT: {('N' + str(row['jlpt'])) if row['jlpt'] else '—'}"
            )
            QMessageBox.information(self, f"Editar Kanji: {row['caracter']}", 
                info + "\n\n(Función de edición completa pendiente)")

    def closeEvent(self, event):
        if self.control_traduccion is not None:
            self.control_traduccion.cancelar()
        if hasattr(self, "detail_view") and hasattr(self.detail_view, "panel_conjugacion"):
            self.detail_view.panel_conjugacion.detener_tareas()
        super().closeEvent(event)

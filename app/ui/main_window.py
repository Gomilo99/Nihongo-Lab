from PySide6.QtWidgets import (QMainWindow, QWidget, QHBoxLayout, QStackedWidget, 
                               QVBoxLayout, QLabel, QComboBox)
from PySide6.QtCore import Qt

from app.ui.styles import get_stylesheet
from app.ui.widgets.sidebar import Sidebar
from app.ui.widgets.randomizer import RandomizerView
from app.ui.widgets.detail_card import DetailCardView
from app.ui.widgets.kanji_graph import KanjiGraphView
from app.ui.widgets.catalog_views import DictionaryView, KanjiIndexView, ListsView

class MainWindow(QMainWindow):
    def __init__(self, db_conn, translator_service):
        super().__init__()
        self.db_conn = db_conn
        self.translator_service = translator_service
        self.current_theme = "washi" # Default
        
        self.setWindowTitle("Nihongo Lab")
        self.setMinimumSize(600, 400)
        self.resize(1100, 700) # Tamaño inicial sugerido, pero permite achicar
        
        # Central widget and layout
        central_widget = QWidget()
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
        
        self.detail_view = DetailCardView(self.db_conn, self.translator_service)
        self.detail_view.back_requested.connect(lambda: self.navigate("random"))
        self.detail_view.kanji_selected.connect(self.show_kanji)

        self.kanji_view = KanjiGraphView(self.db_conn)
        self.kanji_view.word_selected.connect(self.show_word_detail)
        self.kanji_view.back_requested.connect(lambda: self.navigate("random"))

        self.dictionary_view = DictionaryView(self.db_conn)
        self.dictionary_view.word_selected.connect(self.show_word_detail)
        self.kanji_index_view = KanjiIndexView(self.db_conn)
        self.kanji_index_view.kanji_selected.connect(self.show_kanji)
        self.lists_view = ListsView(self.db_conn)
        
        self.settings_view = self.create_settings_view()
        
        # Agregar vistas al stack
        self.stacked_views.addWidget(self.randomizer_view) # index 0
        self.stacked_views.addWidget(self.detail_view)     # index 1
        self.stacked_views.addWidget(self.kanji_view)      # index 2
        self.stacked_views.addWidget(self.kanji_index_view) # index 3
        self.stacked_views.addWidget(self.dictionary_view) # index 4
        self.stacked_views.addWidget(self.lists_view)      # index 5
        self.stacked_views.addWidget(self.settings_view)   # index 6
        
        self.apply_theme(self.current_theme)
        
    def create_settings_view(self):
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(30, 30, 30, 30)
        
        title = QLabel("Ajustes")
        title.setProperty("class", "Title")
        layout.addWidget(title)
        
        layout.addWidget(QLabel("Tema visual:"))
        self.combo_theme = QComboBox()
        self.combo_theme.addItems(["washi", "sumi", "sakura"])
        self.combo_theme.currentTextChanged.connect(self.apply_theme)
        layout.addWidget(self.combo_theme)
        
        layout.addStretch()
        return w
        
    def apply_theme(self, theme_name):
        self.current_theme = theme_name
        self.setStyleSheet(get_stylesheet(theme_name))
        
    def navigate(self, nav_id):
        if nav_id == "random":
            self.stacked_views.setCurrentWidget(self.randomizer_view)
        elif nav_id == "kanji":
            self.kanji_index_view.refresh()
            self.stacked_views.setCurrentWidget(self.kanji_index_view)
        elif nav_id == "dict":
            self.dictionary_view.refresh()
            self.stacked_views.setCurrentWidget(self.dictionary_view)
        elif nav_id == "lists":
            self.lists_view.refresh()
            self.stacked_views.setCurrentWidget(self.lists_view)
        elif nav_id == "settings":
            self.stacked_views.setCurrentWidget(self.settings_view)
        else:
            # Vistas no implementadas aún (Placeholder)
            pass

    def show_word_detail(self, word_id):
        self.detail_view.show_word(word_id)
        self.stacked_views.setCurrentWidget(self.detail_view)

    def show_kanji(self, kanji_id):
        self.kanji_view.show_kanji(kanji_id)
        self.stacked_views.setCurrentWidget(self.kanji_view)

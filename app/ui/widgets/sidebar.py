from PySide6.QtWidgets import QWidget, QVBoxLayout, QPushButton, QLabel, QSpacerItem, QSizePolicy
from PySide6.QtCore import Qt, Signal

class Sidebar(QWidget):
    navigation_requested = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("Sidebar")
        self.setFixedWidth(220)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 20, 0, 20)
        layout.setSpacing(5)
        
        # Logo o Título
        title = QLabel("Nihongo Lab")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 20px; font-weight: bold; margin-bottom: 20px;")
        layout.addWidget(title)
        
        # Botones de navegación
        self.buttons = {}
        nav_items = [
            ("random", "Aleatorizador"),
            ("dict", "Diccionario"),
            ("kanji", "Kanji / Grafo"),
            ("lists", "Listas"),
            ("practice", "Práctica"),
            ("settings", "Ajustes")
        ]
        
        for nav_id, text in nav_items:
            btn = QPushButton(text)
            btn.setCheckable(True)
            btn.clicked.connect(lambda checked, id=nav_id: self._nav_clicked(id))
            layout.addWidget(btn)
            self.buttons[nav_id] = btn
            
        layout.addSpacerItem(QSpacerItem(20, 40, QSizePolicy.Minimum, QSizePolicy.Expanding))
        
        # Seleccionar el primero por defecto
        self._nav_clicked("random")
        
    def _nav_clicked(self, nav_id):
        # Desmarcar los demás
        for id, btn in self.buttons.items():
            if id != nav_id:
                btn.setChecked(False)
            else:
                btn.setChecked(True)
                
        self.navigation_requested.emit(nav_id)

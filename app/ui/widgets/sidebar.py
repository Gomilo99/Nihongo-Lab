from PySide6.QtWidgets import QWidget, QVBoxLayout, QPushButton, QLabel, QSpacerItem, QSizePolicy
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap

from app import version
from app.entorno import ruta_logo

class Sidebar(QWidget):
    navigation_requested = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("Sidebar")
        # Sin este atributo, Qt no pinta el background del QSS en subclases
        # propias de QWidget y el fondo acaba cayendo en la paleta del sistema.
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedWidth(220)
        self._collapsed = False
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 20, 0, 20)
        layout.setSpacing(5)

        self.toggle_button = QPushButton("☰")
        self.toggle_button.setToolTip("Expandir o contraer el menú")
        self.toggle_button.clicked.connect(self.toggle)
        layout.addWidget(self.toggle_button)
        
        # Logo (incluido en la carpeta art/ y en los builds) y título
        self.logo = QLabel()
        self.logo.setAlignment(Qt.AlignCenter)
        pixmap = QPixmap(str(ruta_logo()))
        if not pixmap.isNull():
            self.logo.setPixmap(
                pixmap.scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
        layout.addWidget(self.logo)

        self.title = QLabel("Nihongo Lab")
        self.title.setAlignment(Qt.AlignCenter)
        self.title.setStyleSheet("font-size: 20px; font-weight: bold; margin-bottom: 20px;")
        layout.addWidget(self.title)
        
        # Botones de navegación
        self.buttons = {}
        nav_items = [
            ("random", "Aleatorizador"),
            ("dict", "Diccionario"),
            ("kanji", "Kanji"),
            ("phrases", "Frases"),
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
        self._nav_labels = {nav_id: text for nav_id, text in nav_items}
            
        layout.addSpacerItem(QSpacerItem(20, 40, QSizePolicy.Minimum, QSizePolicy.Expanding))

        # Versión y perfil siempre visibles para poder citarlos en un reporte.
        self.lbl_version = QLabel(version.etiqueta_version())
        self.lbl_version.setAlignment(Qt.AlignCenter)
        self.lbl_version.setProperty("class", "Secondary")
        self.lbl_version.setWordWrap(True)
        layout.addWidget(self.lbl_version)

        # Seleccionar el primero por defecto
        self._nav_clicked("random")

    def toggle(self):
        self._collapsed = not self._collapsed
        self.setFixedWidth(72 if self._collapsed else 220)
        self.title.setVisible(not self._collapsed)
        self.lbl_version.setVisible(not self._collapsed)
        compact = {"random": "A", "dict": "D", "kanji": "K", "phrases": "F", "lists": "L", "practice": "P", "settings": "⚙"}
        for nav_id, button in self.buttons.items():
            button.setText(compact[nav_id] if self._collapsed else self._nav_labels[nav_id])
            button.setToolTip(self._nav_labels[nav_id])
        self.setProperty("collapsed", self._collapsed)
        self.style().unpolish(self)
        self.style().polish(self)
        
    def _nav_clicked(self, nav_id):
        # Desmarcar los demás
        for id, btn in self.buttons.items():
            if id != nav_id:
                btn.setChecked(False)
            else:
                btn.setChecked(True)
                
        self.navigation_requested.emit(nav_id)

    def set_active(self, nav_id):
        """Marca `nav_id` como sección activa sin emitir navigation_requested."""
        for id, btn in self.buttons.items():
            btn.setChecked(id == nav_id)

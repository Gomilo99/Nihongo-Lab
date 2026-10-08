from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton, 
                               QLabel, QFrame)
from PySide6.QtCore import Qt, Signal

class DetailCardView(QWidget):
    back_requested = Signal()
    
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
        big_box_layout = QVBoxLayout(self.big_box)
        
        self.lbl_big_text = QLabel()
        self.lbl_big_text.setProperty("class", "KanjiBig")
        self.lbl_big_text.setAlignment(Qt.AlignCenter)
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
        
        layout.addWidget(self.details_panel)
        layout.addStretch()
        
    def show_word(self, word_id):
        cursor = self.db_conn.cursor()
        cursor.execute("SELECT * FROM word WHERE id = ?", (word_id,))
        word = cursor.fetchone()
        
        if not word: return
        
        self.lbl_big_text.setText(word['texto'])
        self.lbl_lectura.setText(f"{word['lectura_kana']} / {word['romaji']}")
        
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

from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton, 
                               QLabel, QComboBox, QSpinBox, QGridLayout, QFrame)
from PySide6.QtCore import Qt, Signal

class RandomizerView(QWidget):
    word_selected = Signal(int) # Emite el word_id
    
    def __init__(self, db_conn):
        super().__init__()
        self.db_conn = db_conn
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        
        # Header
        header = QLabel("Aleatorizador")
        header.setProperty("class", "Title")
        layout.addWidget(header)
        
        # Controles
        controls_layout = QHBoxLayout()
        
        controls_layout.addWidget(QLabel("Nivel:"))
        self.combo_nivel = QComboBox()
        self.combo_nivel.addItems(["N5", "N4", "N3", "N2", "N1"])
        controls_layout.addWidget(self.combo_nivel)
        
        controls_layout.addWidget(QLabel("Cantidad:"))
        self.spin_cantidad = QSpinBox()
        self.spin_cantidad.setRange(1, 20)
        self.spin_cantidad.setValue(5)
        controls_layout.addWidget(self.spin_cantidad)
        
        controls_layout.addStretch()
        
        self.btn_sacar = QPushButton("Sacar palabras")
        self.btn_sacar.setProperty("class", "ActionBtn")
        self.btn_sacar.clicked.connect(self.sacar_palabras)
        controls_layout.addWidget(self.btn_sacar)
        
        layout.addLayout(controls_layout)
        
        # Grid de resultados
        self.grid_resultados = QGridLayout()
        self.grid_resultados.setSpacing(15)
        layout.addLayout(self.grid_resultados)
        layout.addStretch()
        
    def sacar_palabras(self):
        # Limpiar grid
        for i in reversed(range(self.grid_resultados.count())): 
            widget = self.grid_resultados.itemAt(i).widget()
            if widget:
                widget.setParent(None)
                
        nivel = int(self.combo_nivel.currentText()[1])
        cantidad = self.spin_cantidad.value()
        
        cursor = self.db_conn.cursor()
        cursor.execute("""
            SELECT id, texto, lectura_kana, significado_es, significado_en 
            FROM word 
            WHERE jlpt = ? 
            ORDER BY RANDOM() 
            LIMIT ?
        """, (nivel, cantidad))
        
        resultados = cursor.fetchall()
        
        row = 0
        col = 0
        for p in resultados:
            tarjeta = WordMiniCard(p['id'], p['texto'], p['lectura_kana'], p['significado_es'] or p['significado_en'])
            tarjeta.clicked.connect(self.word_selected.emit)
            self.grid_resultados.addWidget(tarjeta, row, col)
            col += 1
            if col > 3:
                col = 0
                row += 1

class WordMiniCard(QFrame):
    clicked = Signal(int)
    
    def __init__(self, word_id, texto, lectura, significado):
        super().__init__()
        self.word_id = word_id
        self.setProperty("class", "Card")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        
        lbl_texto = QLabel(texto)
        lbl_texto.setStyleSheet("font-size: 24px; font-weight: bold;")
        lbl_texto.setAlignment(Qt.AlignCenter)
        
        lbl_lectura = QLabel(lectura)
        lbl_lectura.setStyleSheet("color: #888;")
        lbl_lectura.setAlignment(Qt.AlignCenter)
        
        lbl_sig = QLabel(significado)
        lbl_sig.setAlignment(Qt.AlignCenter)
        lbl_sig.setWordWrap(True)
        
        layout.addWidget(lbl_texto)
        layout.addWidget(lbl_lectura)
        layout.addWidget(lbl_sig)
        
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(200, 150)
        
    def mousePressEvent(self, event):
        self.clicked.emit(self.word_id)
        super().mousePressEvent(event)

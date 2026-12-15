from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton, 
                               QLabel, QComboBox, QSpinBox, QGridLayout, QFrame)
from PySide6.QtCore import Qt, Signal

class RandomizerView(QWidget):
    word_selected = Signal(int) # Emite el word_id
    practice_requested = Signal(list)  # Emite los word_id de la tanda
    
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
        self.combo_nivel.addItems(["Todos", "N5", "N4", "N3", "N2", "N1"])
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
        self.btn_practicar = QPushButton("Practicar esta tanda")
        self.btn_practicar.setEnabled(False)
        self.btn_practicar.clicked.connect(self._practicar_tanda)
        controls_layout.addWidget(self.btn_practicar)
        
        layout.addLayout(controls_layout)

        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        
        # Grid de resultados (FlowLayout para responsividad)
        from app.ui.widgets.flow_layout import FlowLayout
        
        # En vez de GridLayout, usamos un ScrollArea interno o un widget contenedor con FlowLayout
        self.resultados_widget = QWidget()
        self.flow_layout = FlowLayout(self.resultados_widget)
        
        from PySide6.QtWidgets import QScrollArea
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(self.resultados_widget)
        # Transparente para que no rompa el fondo
        scroll.setStyleSheet("background: transparent;")
        self.resultados_widget.setStyleSheet("background: transparent;")
        
        layout.addWidget(scroll)
        
    def sacar_palabras(self):
        # Limpiar layout
        while self.flow_layout.count():
            item = self.flow_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
                
        nivel_texto = self.combo_nivel.currentText()
        cantidad = self.spin_cantidad.value()
        
        cursor = self.db_conn.cursor()
        if nivel_texto == "Todos":
            cursor.execute("""
                SELECT id, texto, lectura_kana, significado_es, significado_en
                FROM word ORDER BY RANDOM() LIMIT ?
            """, (cantidad,))
        else:
            nivel = int(nivel_texto[1])
            cursor.execute("""
                SELECT id, texto, lectura_kana, significado_es, significado_en
                FROM word WHERE jlpt = ? ORDER BY RANDOM() LIMIT ?
            """, (nivel, cantidad))
        
        resultados = cursor.fetchall()
        self._tanda_ids = [int(p["id"]) for p in resultados]
        self.btn_practicar.setEnabled(bool(self._tanda_ids))

        if not resultados:
            self.status.setText(
                f"No hay palabras marcadas como {nivel_texto} en la base. "
                "JMdict no incluye niveles JLPT; importa una lista comunitaria para activar este filtro."
            )
            return
        self.status.setText(f"{len(resultados)} palabras encontradas.")
        
        for p in resultados:
            tarjeta = WordMiniCard(p['id'], p['texto'], p['lectura_kana'], p['significado_es'] or p['significado_en'])
            tarjeta.clicked.connect(self.word_selected.emit)
            self.flow_layout.addWidget(tarjeta)

    def _practicar_tanda(self):
        if getattr(self, "_tanda_ids", []):
            self.practice_requested.emit(list(self._tanda_ids))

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

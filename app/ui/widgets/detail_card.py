from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
                               QLabel, QFrame)
from PySide6.QtCore import Qt, Signal
from app.ui.widgets.stroke_order import StrokeOrderWidget

class DetailCardView(QWidget):
    back_requested = Signal()
    kanji_selected = Signal(int)
    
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

        self.stroke_order = StrokeOrderWidget()
        self.stroke_order.setVisible(False)
        layout.addWidget(self.stroke_order)

        self.kanji_panel = QFrame()
        self.kanji_panel.setProperty("class", "Card")
        self.kanji_layout = QHBoxLayout(self.kanji_panel)
        self.kanji_layout.setContentsMargins(12, 8, 12, 8)
        layout.addWidget(self.kanji_panel)
        layout.addStretch()
        
    def show_word(self, word_id):
        cursor = self.db_conn.cursor()
        cursor.execute("SELECT * FROM word WHERE id = ?", (word_id,))
        word = cursor.fetchone()
        
        if not word: return
        
        self.lbl_big_text.setText(word['texto'])
        self.lbl_lectura.setText(f"{word['lectura_kana']} / {word['romaji']}")

        while self.kanji_layout.count():
            item = self.kanji_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        kanji_rows = self.db_conn.execute(
            """
            SELECT k.id, k.caracter, k.svg_kanjivg
            FROM kanji k JOIN word_kanji wk ON wk.kanji_id = k.id
            WHERE wk.word_id = ? ORDER BY wk.posicion
            """,
            (word_id,),
        ).fetchall()
        for kanji in kanji_rows:
            button = QPushButton(kanji['caracter'])
            button.setProperty("class", "KanjiChip")
            button.setToolTip("Abrir ficha y grafo del kanji")
            button.clicked.connect(lambda checked=False, value=kanji['id']: self.kanji_selected.emit(value))
            self.kanji_layout.addWidget(button)
        if kanji_rows:
            self.kanji_layout.addStretch()
            first = kanji_rows[0]
            self.stroke_order.set_svg(first['svg_kanjivg'], first['caracter'])
            self.stroke_order.setVisible(True)
        else:
            self.stroke_order.setVisible(False)
        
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

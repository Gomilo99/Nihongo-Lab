"""Dialog para editar kanji."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.data.db import get_connection


class KanjiEditDialog(QDialog):
    """Dialog para editar un kanji existente."""

    kanji_guardado = Signal(int)  # Emite kanji_id

    def __init__(self, db_conn, kanji_id: int, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
        self.kanji_id = kanji_id
        self.setWindowTitle("Editar kanji")
        self.setMinimumSize(500, 500)
        self.setModal(True)
        self.resize(550, 600)

        self._setup_ui()
        self._cargar_datos()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        # --- Grupo principal ---
        group = QGroupBox("Datos del kanji")
        group_layout = QFormLayout(group)
        group_layout.setContentsMargins(16, 16, 16, 16)
        group_layout.setSpacing(12)
        group_layout.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)

        self.txt_caracter = QLineEdit()
        self.txt_caracter.setMaxLength(2)
        self.txt_caracter.setToolTip("Un solo carácter kanji")

        self.txt_onyomi = QLineEdit()
        self.txt_onyomi.setPlaceholderText("Separados por comas (ej: カイ, エ)")

        self.txt_kunyomi = QLineEdit()
        self.txt_kunyomi.setPlaceholderText("Separados por comas (ej: かい, う)")

        self.txt_significado_es = QTextEdit()
        self.txt_significado_es.setMaximumHeight(80)
        self.txt_significado_es.setPlaceholderText("Definición en español")

        self.txt_significado_en = QTextEdit()
        self.txt_significado_en.setMaximumHeight(80)
        self.txt_significado_en.setPlaceholderText("Definition in English")

        self.spin_trazos = QSpinBox()
        self.spin_trazos.setRange(0, 100)
        self.spin_trazos.setSpecialValueText("Desconocido")

        self.spin_jlpt = QSpinBox()
        self.spin_jlpt.setRange(0, 5)
        self.spin_jlpt.setSpecialValueText("Sin nivel")
        self.spin_jlpt.setSuffix(" (N5=5 ... N1=1)")

        self.spin_grado = QSpinBox()
        self.spin_grado.setRange(0, 12)
        self.spin_grado.setSpecialValueText("Desconocido")

        self.txt_svg = QTextEdit()
        self.txt_svg.setMaximumHeight(100)
        self.txt_svg.setPlaceholderText("SVG de KanjiVG (opcional)")

        group_layout.addRow("Carácter:", self.txt_caracter)
        group_layout.addRow("Onyomi:", self.txt_onyomi)
        group_layout.addRow("Kunyomi:", self.txt_kunyomi)
        group_layout.addRow("Significado ES:", self.txt_significado_es)
        group_layout.addRow("Significado EN:", self.txt_significado_en)
        group_layout.addRow("Trazos:", self.spin_trazos)
        group_layout.addRow("JLPT:", self.spin_jlpt)
        group_layout.addRow("Grado:", self.spin_grado)
        group_layout.addRow("SVG KanjiVG:", self.txt_svg)

        layout.addWidget(group)

        # Botones
        self.button_box = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel
        )
        self.button_box.button(QDialogButtonBox.Ok).setText("Guardar")
        self.button_box.button(QDialogButtonBox.Cancel).setText("Cancelar")
        self.btn_ok = self.button_box.button(QDialogButtonBox.Ok)
        self.btn_ok.clicked.connect(self._guardar)
        self.button_box.rejected.connect(self.reject)
        layout.addWidget(self.button_box)

    def _cargar_datos(self):
        row = self.db_conn.execute("SELECT * FROM kanji WHERE id = ?", (self.kanji_id,)).fetchone()
        if not row:
            return

        self.txt_caracter.setText(row["caracter"])
        self.txt_onyomi.setText(row["onyomi"] or "")
        self.txt_kunyomi.setText(row["kunyomi"] or "")
        self.txt_significado_es.setPlainText(row["significado_es"] or "")
        self.txt_significado_en.setPlainText(row["significado_en"] or "")
        self.spin_trazos.setValue(row["trazos"] or 0)
        self.spin_jlpt.setValue(row["jlpt"] or 0)
        self.spin_grado.setValue(row["grado"] or 0)
        self.txt_svg.setPlainText(row["svg_kanjivg"] or "")

    def _guardar(self):
        caracter = self.txt_caracter.text().strip()
        if not caracter or len(caracter) != 1:
            QMessageBox.warning(self, "Error", "El carácter es obligatorio y debe ser un solo carácter.")
            return

        onyomi = self.txt_onyomi.text().strip() or None
        kunyomi = self.txt_kunyomi.text().strip() or None
        sig_es = self.txt_significado_es.toPlainText().strip() or None
        sig_en = self.txt_significado_en.toPlainText().strip() or None
        trazos = self.spin_trazos.value() or None
        jlpt = self.spin_jlpt.value() or None
        grado = self.spin_grado.value() or None
        svg = self.txt_svg.toPlainText().strip() or None

        cursor = self.db_conn.cursor()
        try:
            cursor.execute("""
                UPDATE kanji SET
                    caracter=?, onyomi=?, kunyomi=?,
                    significado_es=?, significado_en=?,
                    trazos=?, jlpt=?, grado=?, svg_kanjivg=?
                WHERE id=?
            """, (caracter, onyomi, kunyomi, sig_es, sig_en, trazos, jlpt, grado, svg, self.kanji_id))
            self.db_conn.commit()
            self.kanji_guardado.emit(self.kanji_id)
            self.accept()
        except Exception as e:
            self.db_conn.rollback()
            QMessageBox.critical(self, "Error", f"No se pudo guardar: {e}")
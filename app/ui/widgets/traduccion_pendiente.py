"""Barra para traducir de golpe las glosas inglesas que aún no tienen español.

Se conecta a ``ControlTraduccion`` y muestra cuántas entradas están pendientes,
el progreso del lote MarianMT y un botón para detenerlo. El trabajo real siempre
ocurre en un hilo propio del controlador, nunca en la interfaz.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.services.traduccion_marian import contar_pendientes


def _numero(valor: int) -> str:
    """Miles con punto, como se espera en español."""
    return f"{valor:,}".replace(",", ".")


class TraduccionPendienteBar(QWidget):
    """Acción visible de traducción masiva inglés → español con MarianMT."""

    traduccion_finalizada = Signal(int)

    def __init__(self, db_conn, control_traduccion=None, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
        self.control = control_traduccion
        self._en_curso = False

        self.setObjectName("TraduccionPendienteBar")
        self.setProperty("class", "TranslationBar")
        self.setAttribute(Qt.WA_StyledBackground, True)

        self.btn_traducir = QPushButton("Traducir pendientes (EN → ES) con MarianMT")
        self.btn_traducir.setObjectName("BotonTraducirPendientes")
        self.btn_traducir.setToolTip(
            " Traduce con MarianMT las glosas inglesas sin traducción al español."
            " Respeta las traducciones manuales y ya revisadas."
        )
        self.btn_traducir.clicked.connect(self.traducir)

        self.btn_detener = QPushButton("Detener")
        self.btn_detener.setObjectName("BotonDetenerTraduccion")
        self.btn_detener.setEnabled(False)
        self.btn_detener.clicked.connect(self.detener)

        self.lbl_pendientes = QLabel()
        self.progreso = QProgressBar()
        self.progreso.setRange(0, 1)
        self.progreso.setValue(0)
        self.estado = QLabel()
        self.estado.setWordWrap(True)

        botones = QHBoxLayout()
        botones.setContentsMargins(0, 0, 0, 0)
        botones.addWidget(self.btn_traducir)
        botones.addWidget(self.btn_detener)
        botones.addWidget(self.lbl_pendientes, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addLayout(botones)
        layout.addWidget(self.progreso)
        layout.addWidget(self.estado)

        if self.control is not None:
            self.control.progreso_marian.connect(self._on_progreso)
            self.control.marianmt_finalizado.connect(self._on_finalizado)
            self.control.error.connect(self._on_error)
        self.actualizar()

    def actualizar(self, actualizar_estado: bool = True) -> None:
        """Recalcula el contador de pendientes (barato; solo un COUNT)."""
        try:
            if self.control is not None and hasattr(
                self.control, "contar_pendientes_marian"
            ):
                pendientes = self.control.contar_pendientes_marian()
            else:
                pendientes = contar_pendientes(self.db_conn)
        except Exception:  # pragma: no cover - defensivo
            pendientes = 0
        self.lbl_pendientes.setText(f"{_numero(pendientes)} pendientes")
        self.btn_traducir.setEnabled(pendientes > 0 and not self._en_curso)
        if actualizar_estado and pendientes == 0 and not self._en_curso:
            self.estado.setText("No quedan glosas inglesas por traducir.")

    def traducir(self) -> None:
        """Inicia el lote completo en segundo plano."""
        if self.control is None or self._en_curso:
            return
        if not self.control.marian.disponible():
            self.estado.setText(
                "MarianMT no está instalado (faltan transformers/torch)."
            )
            return
        self._en_curso = True
        self.btn_traducir.setEnabled(False)
        self.btn_detener.setEnabled(True)
        self.progreso.setRange(0, 0)
        self.estado.setText("Traduciendo todas las glosas pendientes…")
        self.control.lanzar_marianmt(limite=0)

    def detener(self) -> None:
        """Cancela el lote en curso sin perder lo ya guardado."""
        if self.control is None:
            return
        self.control.cancelar()
        self.btn_detener.setEnabled(False)
        self.estado.setText("Deteniendo el lote…")

    def _on_progreso(self, hecho: int, total: int) -> None:
        self.progreso.setRange(0, max(total, 1))
        self.progreso.setValue(hecho)
        self.estado.setText(
            f"{_numero(hecho)} de {_numero(total)} traducciones completadas"
        )

    def _on_finalizado(self, guardadas: int) -> None:
        self._en_curso = False
        self.btn_detener.setEnabled(False)
        self.progreso.setRange(0, 1)
        self.progreso.setValue(0)
        if guardadas:
            self.estado.setText(
                f"Traducción terminada: {_numero(guardadas)} glosas guardadas "
                "en español."
            )
        self.actualizar(actualizar_estado=False)
        self.traduccion_finalizada.emit(int(guardadas))

    def _on_error(self, mensaje: str) -> None:
        self.estado.setText(mensaje)

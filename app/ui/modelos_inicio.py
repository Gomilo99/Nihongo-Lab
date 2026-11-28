"""Preparación de modelos offline en el primer arranque de la build completa.

Es deliberadamente ligero: no importa ``torch`` ni ``transformers``, muestra un
diálogo de progreso mientras se descargan los archivos del manifiesto y deja
que la aplicación siga funcionando si no hay red o el usuario pulsa *Omitir*.
Tras un fallo se anota el intento y no se vuelve a insistir hasta pasadas 24 h.
"""

from __future__ import annotations

from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog

from app.ajustes import cargar_ajustes, escribir_ajuste
from app.entorno import en_modo_cliente
from app.services import modelos_offline


class _DescargaCancelada(Exception):
    """El usuario pulsó *Omitir* en el diálogo de progreso."""


def preparar_modelos_en_inicio() -> None:
    """Descarga los modelos pendientes; no hace nada en la versión cliente."""
    if en_modo_cliente():
        return
    if not cargar_ajustes().get("modelos_autodescarga", True):
        return
    if not modelos_offline.hay_pendientes():
        return
    if not modelos_offline.debe_intentar():
        return

    dialogo = QProgressDialog("Preparando modelos offline...", "Omitir", 0, 0)
    dialogo.setWindowTitle("Nihongo Lab")
    dialogo.setMinimumDuration(0)
    dialogo.setAutoClose(True)
    dialogo.setModal(True)
    dialogo.setValue(0)
    dialogo.show()

    def progreso(identificador: str, hecho: int, total: int, mensaje: str) -> None:
        if dialogo.wasCanceled():
            raise _DescargaCancelada
        if total > 0:
            dialogo.setMaximum(total)
            dialogo.setValue(hecho)
        dialogo.setLabelText(f"{identificador}: {mensaje}")
        QApplication.processEvents()

    try:
        informe = modelos_offline.preparar_modelos(progreso=progreso)
    except _DescargaCancelada:
        escribir_ajuste("modelos_autodescarga", False)
    except Exception as exc:  # la app debe arrancar aunque falle la descarga
        escribir_ajuste("modelos_autodescarga", False)
        QMessageBox.warning(
            None,
            "Nihongo Lab",
            f"No se pudieron preparar los modelos offline.\n"
            f"Puedes reintentarlo con scripts\\preparar_modelos.py.\n\n{exc}",
        )
    else:
        fallos = [item for item in informe if not item.get("ok")]
        if fallos:
            QMessageBox.information(
                None,
                "Nihongo Lab",
                "Los modelos offline no están disponibles todavía.\n"
                "La aplicación funciona con los datos locales y la caché de "
                "traducciones. Puedes reintentarlo con "
                "scripts\\preparar_modelos.py.",
            )
    finally:
        dialogo.close()

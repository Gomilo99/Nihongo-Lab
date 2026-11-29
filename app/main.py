import sys
from pathlib import Path

# Configurar stdout para evitar errores de codificación en consola. En builds
# con ventana (--windowed) sys.stdout puede ser None, así que se comprueba.
if sys.stdout is not None:
    try:
        if (getattr(sys.stdout, "encoding", "") or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
sys.path.append(str(Path(__file__).parent.parent))

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication
from app.data.db import init_db, get_connection, get_db_path
from app.entorno import en_modo_cliente, ruta_logo
from app.ui.main_window import MainWindow


def main():
    # Inicializar Base de datos (crea el esquema y restaura la semilla si falta)
    init_db()
    db_conn = get_connection()

    # Servicios de traducción híbrida (MarianMT, Ollama, DeepL).
    # No existen en modo cliente (solo datos locales).
    control_traduccion = None
    if not en_modo_cliente():
        from app.services.control_traduccion import ControlTraduccion
        control_traduccion = ControlTraduccion(db_conn, str(get_db_path()))

    # Iniciar UI
    app = QApplication(sys.argv)
    icono = QIcon(str(ruta_logo()))
    if not icono.isNull():
        app.setWindowIcon(icono)

    # Build completa: prepara los modelos offline una sola vez. En el cliente
    # y sin red simplemente no hace nada y la app sigue siendo totalmente usable.
    from app.ui.modelos_inicio import preparar_modelos_en_inicio

    preparar_modelos_en_inicio()

    window = MainWindow(db_conn, control_traduccion)
    if not icono.isNull():
        window.setWindowIcon(icono)
    window.show()

    # Loop principal
    exit_code = app.exec()

    # Limpieza
    if control_traduccion is not None:
        control_traduccion.cancelar()
    db_conn.close()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
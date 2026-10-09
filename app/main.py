import sys
import io
from pathlib import Path

# Configurar stdout para evitar errores de codificación en consola. En builds
# con ventana (--windowed) sys.stdout puede ser None, así que se comprueba.
if sys.stdout is not None:
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    except (AttributeError, ValueError):
        pass
sys.path.append(str(Path(__file__).parent.parent))

from PySide6.QtWidgets import QApplication
from app.data.db import init_db, get_connection, get_db_path
from app.entorno import en_modo_cliente
from app.ui.main_window import MainWindow

def main():
    # Inicializar Base de datos (crea el esquema y restaura la semilla si falta)
    init_db()
    db_conn = get_connection()

    # Los servicios de traducción usan red/modelos; no existen en modo cliente.
    translator = None
    control_traduccion = None
    if not en_modo_cliente():
        from app.services.traduccion import TraductorFondo
        from app.services.control_traduccion import ControlTraduccion

        translator = TraductorFondo(str(get_db_path()))
        translator.iniciar()
        control_traduccion = ControlTraduccion(db_conn, str(get_db_path()))

    # Iniciar UI
    app = QApplication(sys.argv)
    
    window = MainWindow(db_conn, translator, control_traduccion)
    window.show()
    
    # Loop principal
    exit_code = app.exec()
    
    # Limpieza
    if control_traduccion is not None:
        control_traduccion.cancelar()
    if translator is not None:
        translator.detener()
    db_conn.close()
    sys.exit(exit_code)

if __name__ == "__main__":
    main()

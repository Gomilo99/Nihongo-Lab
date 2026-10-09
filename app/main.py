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

    # El servicio de traducción usa red/Argos; no existe en la versión cliente.
    translator = None
    if not en_modo_cliente():
        from app.services.traduccion import TraductorFondo
        translator = TraductorFondo(str(get_db_path()))
        translator.iniciar()

    # Iniciar UI
    app = QApplication(sys.argv)
    
    window = MainWindow(db_conn, translator)
    window.show()
    
    # Loop principal
    exit_code = app.exec()
    
    # Limpieza
    if translator is not None:
        translator.detener()
    db_conn.close()
    sys.exit(exit_code)

if __name__ == "__main__":
    main()

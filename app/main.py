import sys
import io
from pathlib import Path

# Configurar stdout para evitar errores de codificación en consola
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.append(str(Path(__file__).parent.parent))

from PySide6.QtWidgets import QApplication
from app.data.db import init_db, get_connection
from app.ui.main_window import MainWindow
from app.services.traduccion import TraductorFondo

def main():
    # Inicializar Base de datos
    init_db()
    db_conn = get_connection()
    
    # Inicializar servicio de traducción en 2do plano
    db_path = str(Path(__file__).parent.parent / "nihongo_lab.db")
    translator = TraductorFondo(db_path)
    translator.iniciar()
    
    # Iniciar UI
    app = QApplication(sys.argv)
    
    window = MainWindow(db_conn, translator)
    window.show()
    
    # Loop principal
    exit_code = app.exec()
    
    # Limpieza
    translator.detener()
    db_conn.close()
    sys.exit(exit_code)

if __name__ == "__main__":
    main()

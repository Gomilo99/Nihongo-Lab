import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import sys
import time
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from PySide6.QtWidgets import QApplication

from app.data.db import init_db, get_connection, get_db_path
from app.services.control_traduccion import ControlTraduccion
from app.ui.main_window import MainWindow

app = QApplication.instance() or QApplication([])
init_db()
conn = get_connection()

control = ControlTraduccion(conn, str(get_db_path()))
ventana = MainWindow(conn, control)
ventana.navigate("dict")
ventana.show()

# Find the word
fila = conn.execute(
    "SELECT id, texto, lectura_kana, significado_en, significado_es, fuente_es "
    "FROM word WHERE texto = '最幸' ORDER BY id LIMIT 1"
).fetchone()
word_id, texto, lectura, sig_en, sig_es, fuente = fila
print(f"Palabra objetivo: {texto} ({lectura})  id={word_id}")
print(f"  EN: {sig_en}")
print(f"  ES: {sig_es}  |  fuente: {fuente}")

vista = ventana.dictionary_view

# Force the list to contain that word
vista.search.setText(texto)
for _ in range(30):
    from PySide6.QtWidgets import QApplication
    QApplication.processEvents()
    time.sleep(0.05)

encontrada = False
for i in range(vista.results.count()):
    item = vista.results.item(i)
    if item.data(256) == word_id:  # Qt.UserRole
        vista.results.setCurrentItem(item)
        vista._show_selected(item)
        break

det = vista.detail
print(f"\nSeleccionada en el panel: {det._word_id == word_id} (word_id={det._word_id})")
print(f"Botón DeepL visible: {det.btn_retraducir_deepl.isVisible()}")
print(f"ES en pantalla antes: {det.meaning_es.toPlainText()!r}")

# Reset to marianmt for testing
conn.execute(
    "UPDATE word SET significado_es='traducción provisional', fuente_es='marianmt' WHERE id=?",
    (word_id,),
)
conn.commit()

print("\n--- Clic en 'Re-traducir (DeepL)' ---")
det.btn_retraducir_deepl.click()

for _ in range(200):
    from PySide6.QtWidgets import QApplication
    QApplication.processEvents()
    time.sleep(0.1)
    f = conn.execute(
        "SELECT significado_es, fuente_es FROM word WHERE id = ?", (word_id,)
    ).fetchone()
    if f and f[1] == "deepl":
        break

print(f"fuente después: {f[1]}")
print(f"ES en BD: {f[0]}")
print(f"ES en panel: {det.meaning_es.toPlainText()!r}")

ventana.close()
conn.close()
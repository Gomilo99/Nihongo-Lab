from app.data.db import init_db, get_connection
from app.services.traduccion_marian import TraductorMarian
import time
import sys

init_db()
conn = get_connection()
marian = TraductorMarian(conn)

progress = {"done": 0, "total": 0, "start_time": None}

def on_progress(hecho, total):
    progress["done"] = hecho
    progress["total"] = total
    if progress["start_time"] is None:
        progress["start_time"] = time.time()

def on_error(msg):
    print(f"\n[ERROR] {msg}", file=sys.stderr)

def draw_progress():
    total = progress["total"]
    if total == 0:
        sys.stdout.write("\r[Iniciando...]")
        sys.stdout.flush()
        return
    hecho = progress["done"]
    pct = hecho / total
    bar_width = 50
    filled = int(bar_width * pct)
    bar = "#" * filled + "-" * (bar_width - filled)
    elapsed = time.time() - progress["start_time"] if progress["start_time"] else 0
    if hecho > 0:
        eta = elapsed * (total - hecho) / hecho
        eta_str = f" ETA: {eta:.0f}s ({eta/60:.1f}m)"
    else:
        eta_str = ""
    sys.stdout.write(f"\r[{bar}] {hecho}/{total} ({pct*100:.1f}%){eta_str}  ")
    sys.stdout.flush()

marian.callback_progreso = on_progress
marian.callback_error = on_error

print("Test 20 palabras:")
print("=" * 70)

total_traducidas = marian.traducir_pendientes(limite=20)

draw_progress()
print("\n" + "=" * 70)
print(f"Total traducidas: {total_traducidas}")

total_es = conn.execute('SELECT COUNT(*) FROM word WHERE significado_es IS NOT NULL AND significado_es != ""').fetchone()[0]
pendientes = conn.execute("""SELECT COUNT(*) FROM word
    WHERE significado_en IS NOT NULL AND significado_en != ''
      AND (significado_es IS NULL OR significado_es = '')
      AND COALESCE(revisada, 0) = 0""").fetchone()[0]
print(f"Total con ES: {total_es}")
print(f"Pendientes: {pendientes}")
conn.close()
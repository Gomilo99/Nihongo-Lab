from app.data.db import init_db, get_connection
from app.services.traduccion_marian import TraductorMarian
from app.services.traduccion_comun import guardar_traduccion
import sys
import time
import signal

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

cancelled = {"flag": False}

def signal_handler(sig, frame):
    print("\n\n[INTERRUPCION] Cancelando... guardando progreso actual")
    cancelled["flag"] = True
    marian.cancelado = True

signal.signal(signal.SIGINT, signal_handler)

print("Iniciando traduccion MarianMT masiva...")
print("=" * 70)
print("Presiona Ctrl+C para cancelar y guardar progreso")
print("=" * 70)

try:
    total_traducidas = marian.traducir_pendientes(limite=0)
    draw_progress()
    print("\n" + "=" * 70)
    print(f"Completado. Total traducidas: {total_traducidas}")

except KeyboardInterrupt:
    print("\n\n[CANCELADO POR USUARIO]")
    draw_progress()
    print()

except Exception as e:
    print(f"\n\n[ERROR] {e}")
    import traceback
    traceback.print_exc()

finally:
    total_es = conn.execute('SELECT COUNT(*) FROM word WHERE significado_es IS NOT NULL AND significado_es != ""').fetchone()[0]
    pendientes = conn.execute("""SELECT COUNT(*) FROM word
        WHERE significado_en IS NOT NULL AND significado_en != ''
          AND (significado_es IS NULL OR significado_es = '')
          AND COALESCE(revisada, 0) = 0""").fetchone()[0]
    print(f"\nTotal con ES: {total_es}")
    print(f"Pendientes restantes: {pendientes}")
    rows = conn.execute("SELECT fuente_es, COUNT(*) FROM word WHERE significado_es IS NOT NULL AND significado_es != '' GROUP BY fuente_es").fetchall()
    for r in rows:
        print(f"  {r[0]}: {r[1]}")
    conn.close()
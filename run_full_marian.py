from app.data.db import init_db, get_connection
from app.services.control_traduccion import ControlTraduccion
init_db()
conn = get_connection()
ctrl = ControlTraduccion(conn)
# Run full pipeline (limite=0 = sin límite)
total = ctrl.run_marianmt_pipeline(limite=0)
print('Total traducidas:', total)
# Check final stats
total_es = conn.execute('SELECT COUNT(*) FROM word WHERE significado_es IS NOT NULL AND significado_es != ""').fetchone()[0]
print('Total con ES:', total_es)
pendientes = conn.execute("""SELECT COUNT(*) FROM word
    WHERE significado_en IS NOT NULL AND significado_en != ''
      AND (significado_es IS NULL OR significado_es = '')
      AND COALESCE(revisada, 0) = 0""").fetchone()[0]
print('Pendientes restantes:', pendientes)
rows = conn.execute("SELECT fuente_es, COUNT(*) FROM word WHERE significado_es IS NOT NULL AND significado_es != '' GROUP BY fuente_es").fetchall()
for r in rows:
    print('  {}: {}'.format(r[0], r[1]))
conn.close()
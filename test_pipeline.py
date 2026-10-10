from app.data.db import init_db, get_connection
from app.services.control_traduccion import ControlTraduccion
init_db()
conn = get_connection()
ctrl = ControlTraduccion(conn)
# Test with small limit first
total = ctrl.run_marianmt_pipeline(limite=100)
print('Traducidas (limite 100):', total)
# Check stats
total_es = conn.execute('SELECT COUNT(*) FROM word WHERE significado_es IS NOT NULL AND significado_es != ""').fetchone()[0]
print('Total con ES:', total_es)
# Check fuentes
rows = conn.execute("SELECT fuente_es, COUNT(*) FROM word WHERE significado_es IS NOT NULL AND significado_es != '' GROUP BY fuente_es").fetchall()
for r in rows:
    print('  {}: {}'.format(r[0], r[1]))
conn.close()
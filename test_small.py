from app.data.db import init_db, get_connection
from app.services.control_traduccion import ControlTraduccion
init_db()
conn = get_connection()
ctrl = ControlTraduccion(conn)
total = ctrl.run_marianmt_pipeline(limite=50)
print('Traducidas (50):', total)
total_es = conn.execute('SELECT COUNT(*) FROM word WHERE significado_es IS NOT NULL AND significado_es != ""').fetchone()[0]
print('Total con ES:', total_es)
conn.close()
from app.data.db import init_db, get_connection
from app.services.control_traduccion import ControlTraduccion
from app.services.traduccion_marian import TraductorMarian

init_db()
conn = get_connection()

# Check MarianMT availability
marian = TraductorMarian(conn)
print('MarianMT disponible:', marian.disponible())

# Check pending words
pendientes = conn.execute("""
    SELECT COUNT(*) FROM word 
    WHERE significado_en IS NOT NULL AND significado_en != ''
      AND (significado_es IS NULL OR significado_es = '')
      AND COALESCE(revisada,0)=0
""").fetchone()[0]
print('Pendientes de traducir:', pendientes)

# Check total with EN
total_en = conn.execute('SELECT COUNT(*) FROM word WHERE significado_en IS NOT NULL AND significado_en != ""').fetchone()[0]
print('Total con EN:', total_en)

# Check with ES
total_es = conn.execute('SELECT COUNT(*) FROM word WHERE significado_es IS NOT NULL AND significado_es != ""').fetchone()[0]
print('Total con ES:', total_es)

# Check sources distribution
print('\nDistribución por fuente_es:')
rows = conn.execute("""
    SELECT fuente_es, COUNT(*) as cnt FROM word 
    WHERE significado_es IS NOT NULL AND significado_es != ''
    GROUP BY fuente_es
""").fetchall()
for r in rows:
    print(f'  {r[0] or "NULL"}: {r[1]}')

conn.close()
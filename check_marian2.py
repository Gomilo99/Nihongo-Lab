from app.data.db import init_db, get_connection
init_db()
conn = get_connection()

# Check the exact query used by MarianMT
print('Pendientes (query exacta de MarianMT):')
rows = conn.execute("""
    SELECT id, texto, significado_en, significado_es, fuente_es, revisada 
    FROM word
    WHERE (significado_es IS NULL OR significado_es = '')
      AND significado_en IS NOT NULL AND significado_en != ''
      AND COALESCE(revisada, 0) = 0
    ORDER BY id LIMIT 5
""").fetchall()
for r in rows:
    print('  id={}, en={}, es={}, fuente={}, rev={}'.format(r[0], repr(r[2][:30]), repr(r[3]), repr(r[4]), r[5]))

# Check count with revisada
print()
pendientes = conn.execute("""
    SELECT COUNT(*) FROM word
    WHERE (significado_es IS NULL OR significado_es = '')
      AND significado_en IS NOT NULL AND significado_en != ''
      AND COALESCE(revisada, 0) = 0
""").fetchone()[0]
print('Pendientes (con revisada=0):', pendientes)

# Check if revisada column has values
print()
print('Valores de revisada:')
rows = conn.execute("SELECT revisada, COUNT(*) FROM word GROUP BY revisada").fetchall()
for r in rows:
    print('  revisada={}: {}'.format(r[0], r[1]))

# Check fuente_es for words with significado_es
print()
print('fuente_es para palabras con ES:')
rows = conn.execute("""
    SELECT fuente_es, COUNT(*) as cnt FROM word 
    WHERE significado_es IS NOT NULL AND significado_es != ''
    GROUP BY fuente_es
""").fetchall()
for r in rows:
    print('  {}: {}'.format(repr(r[0]), r[1]))

conn.close()
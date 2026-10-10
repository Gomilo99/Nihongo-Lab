from app.data.db import init_db, get_connection
from app.services.traduccion_marian import TraductorMarian
from app.services.traduccion_comun import guardar_traduccion
init_db()
conn = get_connection()

# Check if MarianMT is available
marian = TraductorMarian(conn)
print('MarianMT disponible:', marian.disponible())

# Get first 3 pending
filas = conn.execute("""
    SELECT id, significado_en FROM word
    WHERE (significado_es IS NULL OR significado_es = '')
      AND significado_en IS NOT NULL AND significado_en != ''
      AND COALESCE(revisada, 0) = 0
    ORDER BY id LIMIT 3
""").fetchall()
print('Filas pendientes:', filas)

# Test _traducir_con_cache
textos = [f[1] for f in filas]
print('Textos a traducir:', textos)
traducciones = marian._traducir_con_cache(textos)
print('Traducciones:', traducciones)

# Test guardar_traduccion for each
for (word_id, _), trad in zip(filas, traducciones):
    print(f'word_id={word_id}, traduccion={repr(trad)}')
    if trad:
        resultado = guardar_traduccion(conn, word_id, trad, 'marianmt')
        print(f'  guardar_traduccion resultado: {resultado}')
        # Check what's in DB now
        r = conn.execute('SELECT significado_es, fuente_es FROM word WHERE id = ?', (word_id,)).fetchone()
        print(f'  DB ahora: {r}')
    else:
        print('  traduccion vacia, saltando')

conn.close()
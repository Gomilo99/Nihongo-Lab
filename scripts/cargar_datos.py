import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

from app.data.db import init_db, get_connection

def load_sample_data():
    conn = get_connection()
    cursor = conn.cursor()
    
    # Check if empty
    cursor.execute("SELECT COUNT(*) FROM word")
    if cursor.fetchone()[0] > 0:
        print("La base de datos ya contiene datos.")
        return

    print("Inicializando base de datos y cargando datos de prueba (Fase 1 demostración)...")
    
    words = [
        (1, "食べる", "たべる", "taberu", "verbo ichidan", 5, "to eat", "comer", "manual", False, ""),
        (2, "飲む", "のむ", "nomu", "verbo godan", 5, "to drink", "beber", "manual", False, ""),
        (3, "水", "みず", "mizu", "sustantivo", 5, "water", "agua", "manual", False, ""),
        (4, "学校", "がっこう", "gakkou", "sustantivo", 5, "school", "escuela", "manual", False, ""),
        (5, "大きい", "おおきい", "ookii", "adjetivo-i", 5, "big", "grande", "manual", False, ""),
        (6, "話す", "はなす", "hanasu", "verbo godan", 5, "to speak", "hablar", "manual", False, ""),
        (7, "新しい", "あたらしい", "atarashii", "adjetivo-i", 5, "new", "nuevo", "manual", False, "")
    ]
    
    cursor.executemany("""
    INSERT INTO word (id, texto, lectura_kana, romaji, tipo, jlpt, significado_en, significado_es, fuente_es, usually_kana, nota)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, words)
    
    conn.commit()
    print("Datos insertados con éxito.")

if __name__ == "__main__":
    print("Iniciando creación de esquema SQLite...")
    init_db()
    load_sample_data()

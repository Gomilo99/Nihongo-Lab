import sys
import io
from pathlib import Path

# Configurar stdout para que soporte caracteres japoneses en la consola de Windows
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

sys.path.append(str(Path(__file__).parent.parent))

from app.data.db import get_random_words

def main():
    print("=== Nihongo Lab - Aleatorizador (Consola) ===")
    nivel = 5
    cantidad = 3
    
    print(f"Obteniendo {cantidad} palabras aleatorias del nivel N{nivel}...\n")
    
    try:
        palabras = get_random_words(nivel, cantidad)
        if not palabras:
            print("No se encontraron palabras para este nivel.")
            return
            
        for p in palabras:
            print("-" * 40)
            print(f"Palabra:  {p['texto']} ({p['lectura_kana']} / {p['romaji']})")
            print(f"Español:  {p['significado_es']}")
            print(f"Nivel:    N{p['jlpt']}")
        print("-" * 40)
    except Exception as e:
        print(f"Error al consultar la base de datos: {e}")
        print("¿Asegúrate de haber ejecutado scripts/cargar_datos.py primero?")

if __name__ == "__main__":
    main()

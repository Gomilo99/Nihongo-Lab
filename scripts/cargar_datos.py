import argparse
import csv
import re
import urllib.request
import gzip
import xml.etree.ElementTree as ET
from pathlib import Path

JMdict_URL = "https://www.edrdg.org/pub/Nihongo/JMdict.gz"
KANJIDIC_URL = "https://www.edrdg.org/pub/Nihongo/kanjidic2.xml.gz"


def descargas_requeridas(base_dir, no_download=False):
    data_dir = base_dir / "data" / "raw"
    data_dir.mkdir(parents=True, exist_ok=True)

    archivos = {
        "JMdict.gz": JMdict_URL,
        "kanjidic2.xml.gz": KANJIDIC_URL,
    }

    rutas = {}
    for nombre, url in archivos.items():
        ruta = data_dir / nombre
        rutas[nombre] = ruta
        if (not ruta.exists() or ruta.stat().st_size == 0) and not no_download:
            print(f"Descargando {nombre} desde {url}...")
            parcial = ruta.with_suffix(ruta.suffix + ".part")
            try:
                urllib.request.urlretrieve(url, parcial)
                parcial.replace(ruta)
            except Exception:
                parcial.unlink(missing_ok=True)
                raise
        elif not ruta.exists():
            raise FileNotFoundError(f"Falta {ruta}. Ejecuta sin --no-download para descargarlo.")
            
    return rutas

def convertir_romaji(texto):
    try:
        from pykakasi import kakasi
        return "".join(parte["hepburn"] for parte in kakasi().convert(texto))
    except (ImportError, KeyError):
        return ""


def parse_jmdict_stream(filepath, limit=0):
    """Parsea el XML gigante de JMdict y devuelve un generador de diccionarios de palabras."""
    # Como es un GZ, abrimos con gzip
    if not filepath.exists():
        raise FileNotFoundError(filepath)

    with gzip.open(filepath, 'rt', encoding='utf-8') as f:
        context = ET.iterparse(f, events=('end',))
        count = 0
        for event, elem in context:
            if elem.tag == 'entry':
                count += 1
                if limit and count > limit:
                    break
                
                ent_seq = int(elem.find('ent_seq').text) if elem.find('ent_seq') is not None else count
                
                # Elemento K_ELE (Kanji)
                k_ele = elem.find('k_ele')
                texto = k_ele.find('keb').text if k_ele is not None else ""
                
                # Elemento R_ELE (Lectura)
                r_ele = elem.find('r_ele')
                lectura_kana = r_ele.find('reb').text if r_ele is not None else ""
                
                if not texto:
                    texto = lectura_kana
                
                # Significados
                sense = elem.find('sense')
                significado_en = ""
                tipo = ""
                usually_kana = False
                
                if sense is not None:
                    glosses = [g.text for g in sense.findall('gloss') if g.text]
                    significado_en = "; ".join(glosses)
                    
                    pos = sense.find('pos')
                    if pos is not None and pos.text:
                        tipo = pos.text
                        
                    misc = sense.find('misc')
                    if misc is not None and misc.text == '&uk;':
                        usually_kana = True
                
                yield {
                    "id": ent_seq,
                    "texto": texto,
                    "lectura_kana": lectura_kana,
                    "romaji": convertir_romaji(lectura_kana),
                    "tipo": tipo,
                    "jlpt": None, # Requiere cruzar con listas JLPT
                    "significado_en": significado_en,
                    "significado_es": None, # Se llenará en 2do plano
                    "usually_kana": usually_kana,
                }
                
                elem.clear() # Liberar memoria

import sys
sys.path.append(str(Path(__file__).parent.parent))
from app.data.db import init_db, get_connection

def insertar_palabras(conn, jmdict_path, limit=0):
    cursor = conn.cursor()
    print("Parseando e insertando palabras desde JMdict...")
    words_data = []
    for word in parse_jmdict_stream(jmdict_path, limit=limit):
        words_data.append((
            word["id"], word["texto"], word["lectura_kana"], word["romaji"],
            word["tipo"], word["jlpt"], word["significado_en"],
            word["significado_es"], "jmdict", word["usually_kana"], ""
        ))
        if len(words_data) >= 1000:
            cursor.executemany("""
                INSERT OR IGNORE INTO word
                (id, texto, lectura_kana, romaji, tipo, jlpt, significado_en,
                 significado_es, fuente_es, usually_kana, nota)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, words_data)
            words_data.clear()
    if words_data:
        cursor.executemany("""
            INSERT OR IGNORE INTO word
            (id, texto, lectura_kana, romaji, tipo, jlpt, significado_en,
             significado_es, fuente_es, usually_kana, nota)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, words_data)


def crear_relaciones_kanji(conn):
    cursor = conn.cursor()
    words = cursor.execute("SELECT id, texto FROM word").fetchall()
    kanji_ids = {}
    for word_id, texto in words:
        posicion = 0
        for caracter in texto:
            if not ("一" <= caracter <= "龯"):
                continue
            cursor.execute("INSERT OR IGNORE INTO kanji (caracter) VALUES (?)", (caracter,))
            kanji_id = cursor.execute(
                "SELECT id FROM kanji WHERE caracter = ?", (caracter,)
            ).fetchone()[0]
            kanji_ids[caracter] = kanji_id
            cursor.execute("""
                INSERT OR IGNORE INTO word_kanji
                (word_id, kanji_id, posicion, lectura_en_palabra)
                VALUES (?, ?, ?, NULL)
            """, (word_id, kanji_id, posicion))
            posicion += 1


def cargar_kanjidic(conn, kanjidic_path):
    cursor = conn.cursor()
    with gzip.open(kanjidic_path, "rt", encoding="utf-8") as archivo:
        for _, elem in ET.iterparse(archivo, events=("end",)):
            if elem.tag != "character":
                continue
            literal = elem.findtext("literal")
            info = elem.find("misc")
            readings = elem.find("reading_meaning/rmgroup")
            if not literal or readings is None:
                elem.clear()
                continue
            onyomi = [node.text for node in readings.findall("reading[@r_type='ja_on']") if node.text]
            kunyomi = [node.text for node in readings.findall("reading[@r_type='ja_kun']") if node.text]
            meanings = [node.text for node in readings.findall("meaning") if node.text and not node.get("m_lang")]
            # kanjidic2 usa escala antigua de 4 niveles (4=N5,3=N4,2=N3,1=N2)
            # Convertir al sistema moderno de 5 niveles (5=N5 … 1=N1)
            _JLPT_MAP = {"4": 5, "3": 4, "2": 3, "1": 2}
            raw_jlpt = info.findtext("jlpt") if info is not None else None
            jlpt_nivel = _JLPT_MAP.get(raw_jlpt)
            cursor.execute("INSERT OR IGNORE INTO kanji (caracter) VALUES (?)", (literal,))
            cursor.execute("""
                UPDATE kanji SET onyomi = ?, kunyomi = ?, significado_en = ?,
                    trazos = ?, jlpt = ?, grado = ?
                WHERE caracter = ?
            """, (
                ", ".join(onyomi), ", ".join(kunyomi), "; ".join(meanings),
                elem.findtext("misc/stroke_count"),
                jlpt_nivel,
                info.findtext("grade") if info is not None else None,
                literal,
            ))
            elem.clear()


def cargar_svg_kanjivg(conn, kanjivg_dir):
    if not kanjivg_dir:
        return
    cursor = conn.cursor()
    for path in Path(kanjivg_dir).glob("*.svg"):
        try:
            caracter = chr(int(path.stem.split("-", 1)[0], 16))
        except ValueError:
            continue
        cursor.execute(
            "UPDATE kanji SET svg_kanjivg = ? WHERE caracter = ?",
            (path.read_text(encoding="utf-8"), caracter),
        )


def cargar_listas_jlpt(conn, jlpt_dir):
    """Asigna JLPT desde archivos N1.csv ... N5.txt y crea listas del sistema."""
    if not jlpt_dir:
        return 0
    cursor = conn.cursor()
    colores = {5: "#4f9d69", 4: "#4385c5", 3: "#c69a2b", 2: "#d97732", 1: "#b94b65"}
    actualizadas = 0
    for path in Path(jlpt_dir).rglob("*"):
        if not path.is_file() or path.suffix.lower() not in {".csv", ".tsv", ".txt"}:
            continue
        match = re.search(r"(?:^|[^0-9])n?([1-5])(?:[^0-9]|$)", path.stem, re.IGNORECASE)
        if not match:
            continue
        nivel = int(match.group(1))
        nombre_lista = f"JLPT N{nivel}"
        lista = cursor.execute("SELECT id FROM lista WHERE nombre = ?", (nombre_lista,)).fetchone()
        if lista:
            lista_id = lista[0]
        else:
            cursor.execute(
                "INSERT INTO lista (nombre, descripcion, color) VALUES (?, ?, ?)",
                (nombre_lista, "Lista de vocabulario comunitaria; no oficial", colores[nivel]),
            )
            lista_id = cursor.lastrowid
        cursor.execute("UPDATE lista SET color = ? WHERE id = ?", (colores[nivel], lista_id))
        tag = cursor.execute("SELECT id FROM tag WHERE nombre = ?", (nombre_lista,)).fetchone()
        tag_id = tag[0] if tag else None

        delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
        with path.open("r", encoding="utf-8-sig", newline="") as archivo:
            rows = csv.reader(archivo, delimiter=delimiter) if path.suffix.lower() != ".txt" else ((line,) for line in archivo)
            for row in rows:
                if not row:
                    continue
                termino = row[0].strip().lstrip("\ufeff")
                if not termino or termino.startswith("#") or termino.lower() in {"word", "vocab", "japanese", "texto"}:
                    continue
                encontrados = cursor.execute(
                    "SELECT id FROM word WHERE texto = ? OR lectura_kana = ?",
                    (termino, termino),
                ).fetchall()
                for word in encontrados:
                    cursor.execute("UPDATE word SET jlpt = ? WHERE id = ?", (nivel, word[0]))
                    cursor.execute(
                        "INSERT OR IGNORE INTO lista_word (lista_id, word_id) VALUES (?, ?)",
                        (lista_id, word[0]),
                    )
                    if tag_id:
                        cursor.execute(
                            "INSERT OR IGNORE INTO word_tag (word_id, tag_id) VALUES (?, ?)",
                            (word[0], tag_id),
                        )
                    actualizadas += 1
    return actualizadas


def main():
    parser = argparse.ArgumentParser(description="Carga JMdict y relaciones kanji de Nihongo Lab")
    parser.add_argument("--limit", type=int, default=0, help="Limita entradas para una prueba (0 = todas)")
    parser.add_argument("--kanjivg-dir", type=Path, help="Carpeta con SVG de KanjiVG descomprimidos")
    parser.add_argument("--jlpt-dir", type=Path, help="Carpeta con archivos N1..N5 en CSV, TSV o TXT")
    parser.add_argument("--no-download", action="store_true", help="No descarga JMdict si falta")
    args = parser.parse_args()

    print("Iniciando creación del esquema SQLite...")
    init_db()
    conn = get_connection()

    base_dir = Path(__file__).parent.parent
    rutas = descargas_requeridas(base_dir, no_download=args.no_download)
    jmdict_path = rutas["JMdict.gz"]
    
    insertar_palabras(conn, jmdict_path, args.limit)
    cargar_kanjidic(conn, rutas["kanjidic2.xml.gz"])
    crear_relaciones_kanji(conn)
    cargar_svg_kanjivg(conn, args.kanjivg_dir)
    asignadas = cargar_listas_jlpt(conn, args.jlpt_dir)
    conn.commit()
    total = conn.execute("SELECT COUNT(*) FROM word").fetchone()[0]
    relaciones = conn.execute("SELECT COUNT(*) FROM word_kanji").fetchone()[0]
    print(f"Carga terminada: {total} palabras, {relaciones} relaciones palabra-kanji y {asignadas} asignaciones JLPT.")
    conn.close()

if __name__ == "__main__":
    main()

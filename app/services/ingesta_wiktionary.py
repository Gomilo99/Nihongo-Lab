"""Ingesta de definiciones en español desde un volcado local de Wikcionario.

Formato admitido: JSONL (o JSONL comprimido con gzip) con el esquema que
producen ``wiktextract``/``kaikki.org``. Cada línea es un objeto JSON con, al
menos, ``word`` y ``senses``; opcionalmente ``lang``/``lang_code`` y
``translations``.

El proceso es offline y reproducible: no consulta la red y no invoca LLMs.
Solo rellena ``significado_es`` vacío y nunca pisa traducciones manuales
(``fuente_es = 'manual'``) ni filas marcadas como ``revisada = 1``.
"""

from __future__ import annotations

import gzip
import json
import sqlite3
from pathlib import Path
from typing import Any, Iterator

from app.data.db import get_connection
from app.services.traduccion_comun import guardar_traduccion

# Códigos/nombres de idioma que identifican entradas japonesas en los volcados.
_LANG_CODES_JA = {"ja"}
_LANG_NOMBRES_JA = {"japanese", "japonés", "japones"}

# Traducciones directas de la glosa base en inglés a español para gairaigo
# (préstamos en katakana). No incluye entradas dudosas: lo que no esté aquí
# queda pendiente, en lugar de inventar un significado.
_INGLES_ES_GAIRAIGO: dict[str, str] = {
    "computer": "computadora",
    "personal computer": "computadora personal",
    "television": "televisión",
    "radio": "radio",
    "camera": "cámara",
    "coffee": "café",
    "beer": "cerveza",
    "bread": "pan",
    "part-time job": "trabajo a tiempo parcial",
    "smartphone": "teléfono inteligente",
    "internet": "internet",
    "game": "juego",
    "animation": "animación",
    "anime": "anime",
    "cartoon": "dibujo animado",
    "pizza": "pizza",
    "hotel": "hotel",
    "taxi": "taxi",
    "bus": "autobús",
    "motorcycle": "motocicleta",
    "cigarette": "cigarrillo",
    "building": "edificio",
    "table": "mesa",
    "bed": "cama",
    "pen": "bolígrafo",
    "notebook": "cuaderno",
    "card": "tarjeta",
    "group": "grupo",
    "service": "servicio",
    "alcohol": "alcohol",
    "energy": "energía",
    "menu": "menú",
    "restaurant": "restaurante",
    "supermarket": "supermercado",
    "elevator": "ascensor",
    "toilet": "baño",
    "shower": "ducha",
    "door": "puerta",
    "button": "botón",
    "glass": "vidrio",
    "plastic": "plástico",
    "recycling": "reciclaje",
    "recycle": "reciclaje",
    "team": "equipo",
    "news": "noticias",
    "mail": "correo",
    "email": "correo electrónico",
    "file": "archivo",
    "page": "página",
    "site": "sitio",
    "data": "datos",
    "program": "programa",
    "system": "sistema",
    "mouse": "ratón",
    "keyboard": "teclado",
    "printer": "impresora",
    "cake": "pastel",
    "ice cream": "helado",
    "chocolate": "chocolate",
    "tomato": "tomate",
    "juice": "jugo",
    "wine": "vino",
}


def _abrir_texto(ruta: Path):
    """Abre un volcado JSONL en texto, descomprimiendo si procede."""
    if ruta.suffix == ".gz":
        return gzip.open(ruta, "rt", encoding="utf-8")
    return ruta.open("r", encoding="utf-8")


def _iter_entradas(ruta: Path) -> Iterator[dict[str, Any]]:
    """Genera cada objeto JSON del volcado, ignorando líneas vacías o comentarios."""
    if not ruta.exists():
        raise FileNotFoundError(f"No existe el volcado de Wikcionario: {ruta}")
    with _abrir_texto(ruta) as archivo:
        for numero, linea in enumerate(archivo, start=1):
            linea = linea.strip()
            if not linea or linea.startswith("#"):
                continue
            try:
                dato = json.loads(linea)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"JSON inválido en la línea {numero} de {ruta}: {exc}"
                ) from exc
            if isinstance(dato, dict):
                yield dato


def _es_entrada_japonesa(entrada: dict[str, Any]) -> bool:
    """Comprueba si la entrada describe una palabra japonesa."""
    codigo = str(entrada.get("lang_code") or "").strip().lower()
    nombre = str(entrada.get("lang") or "").strip().lower()
    return codigo in _LANG_CODES_JA or nombre in _LANG_NOMBRES_JA


def _glosas_entrada(entrada: dict[str, Any], maximo: int = 4) -> str:
    """Reúne las glosas en español de una entrada, sin repetir y con tope."""
    textos: list[str] = []
    for sentido in entrada.get("senses") or []:
        for glosa in sentido.get("glosses") or []:
            if isinstance(glosa, str) and glosa.strip():
                textos.append(glosa.strip())
    # Si el volcado trae traducciones explícitas al español, se priorizan.
    for traduccion in entrada.get("translations") or []:
        codigo = str(traduccion.get("lang_code") or "").strip().lower()
        palabra = traduccion.get("word")
        if codigo == "es" and isinstance(palabra, str) and palabra.strip():
            textos.append(palabra.strip())
    resultado: list[str] = []
    vistos: set[str] = set()
    for texto in textos:
        if texto in vistos:
            continue
        vistos.add(texto)
        resultado.append(texto)
        if len(resultado) >= maximo:
            break
    return "; ".join(resultado)


def es_katakana(texto: str) -> bool:
    """True si todo el texto son caracteres katakana (gairaigo)."""
    if not texto:
        return False
    for caracter in texto:
        codigo = ord(caracter)
        if 0x30A0 <= codigo <= 0x30FF:  # katakana + ー + ・
            continue
        if 0xFF66 <= codigo <= 0xFF9D:  # katakana de ancho medio
            continue
        return False
    return True


def _normalizar_glosa_en(glosa: str) -> str:
    """Normaliza una glosa inglesa para buscarla en el mapa de gairaigo."""
    texto = glosa.strip().lower()
    if "(" in texto:
        texto = texto.split("(", 1)[0]
    texto = texto.strip().strip(" .;,")
    for articulo in ("a ", "an ", "the "):
        if texto.startswith(articulo):
            texto = texto[len(articulo):]
    return texto.strip()


def _traducir_gairaigo(significado_en: str) -> str:
    """Traduce un gairaigo desde su glosa base en inglés, sin LLM."""
    for glosa in str(significado_en).split(";"):
        normalizada = _normalizar_glosa_en(glosa)
        if normalizada in _INGLES_ES_GAIRAIGO:
            return _INGLES_ES_GAIRAIGO[normalizada]
    return ""


class IngestaWiktionary:
    """Rellena ``significado_es`` desde un volcado local de Wikcionario."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def _indice_pendientes(self) -> dict[str, list[int]]:
        """Indexa por texto y lectura kana las palabras con español pendiente."""
        filas = self.conn.execute(
            """
            SELECT id, texto, lectura_kana
            FROM word
            WHERE (significado_es IS NULL OR significado_es = '')
              AND COALESCE(revisada, 0) = 0
            """
        ).fetchall()
        indice: dict[str, list[int]] = {}
        for word_id, texto, lectura in filas:
            for clave in (texto, lectura):
                if clave:
                    indice.setdefault(clave, []).append(word_id)
        return indice

    def ingerir(self, ruta_dump: Path, limite: int = 0) -> int:
        """Inserta traducciones directas desde el volcado.

        ``limite`` acota el número de entradas japonesas leídas (0 = todas).
        Devuelve el número de palabras actualizadas.
        """
        ruta_dump = Path(ruta_dump)
        indice = self._indice_pendientes()
        actualizadas = 0
        leidas = 0
        for entrada in _iter_entradas(ruta_dump):
            if not _es_entrada_japonesa(entrada):
                continue
            leidas += 1
            if limite and leidas > limite:
                break
            palabra = str(entrada.get("word") or "").strip()
            if not palabra:
                continue
            ids = indice.get(palabra)
            if not ids:
                continue
            definicion = _glosas_entrada(entrada)
            if not definicion:
                continue
            for word_id in ids:
                if guardar_traduccion(
                    self.conn, word_id, definicion, "wiktionary", solo_vacio=True
                ):
                    actualizadas += 1
        self.conn.commit()
        return actualizadas

    def resolver_gairaigo(self) -> int:
        """Traduce gairaigo en katakana desde su glosa base en inglés.

        Devuelve el número de palabras actualizadas. Las que no tienen una
        equivalencia conocida se dejan pendientes.
        """
        filas = self.conn.execute(
            """
            SELECT id, texto, significado_en
            FROM word
            WHERE significado_en IS NOT NULL AND significado_en != ''
              AND (significado_es IS NULL OR significado_es = '')
              AND COALESCE(revisada, 0) = 0
            """
        ).fetchall()
        actualizadas = 0
        for word_id, texto, significado_en in filas:
            if not es_katakana(texto or ""):
                continue
            traduccion = _traducir_gairaigo(significado_en)
            if traduccion and guardar_traduccion(
                self.conn, word_id, traduccion, "katakana_en", solo_vacio=True
            ):
                actualizadas += 1
        self.conn.commit()
        return actualizadas


def ingerir_wiktionary(ruta_dump: Path, limite: int = 0) -> int:
    """Atajo que abre su propia conexión y ejecuta la ingesta."""
    conn = get_connection()
    try:
        return IngestaWiktionary(conn).ingerir(ruta_dump, limite)
    finally:
        conn.close()


def resolver_gairaigo(conn: sqlite3.Connection) -> int:
    """Atajo sobre una conexión existente para resolver gairaigo."""
    return IngestaWiktionary(conn).resolver_gairaigo()

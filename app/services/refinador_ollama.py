"""Refinamiento de matices con un modelo local vía Ollama (opcional).

Se comunica por HTTP con Ollama en ``localhost`` usando ``qwen2.5:7b`` y
``context_length=16384``. Los datos se envían en lotes categorizados de 50 a
100 palabras y la respuesta debe ser un array JSON válido; si el parseo falla,
el lote se divide por la mitad y se reintenta.

Para las pruebas se puede inyectar ``llamar`` (``prompt -> str``) y evitar
cualquier llamada de red.
"""

from __future__ import annotations

import json
import sqlite3
import time
from typing import Any, Callable, Sequence

from app.services.traduccion_comun import guardar_matices, guardar_traduccion

Callback = Callable[[int, int], None]
CallbackError = Callable[[str], None]
LlamarFn = Callable[[str], str]


class ErrorOllama(Exception):
    """Fallo de red o de servidor al consultar Ollama."""


class ErrorJsonRespuesta(Exception):
    """La respuesta del modelo no contiene un array JSON válido."""


_INSTRUCCIONES_CATEGORIA: dict[str, str] = {
    "verbos": (
        "Para cada verbo indica su transitividad (transitivo, intransitivo o "
        "ambos) y su tipo (godan, ichidan o irregular)."
    ),
    "idiomas_expresiones": (
        "Traduce al español el significado retórico, idiomático o cultural "
        "de cada expresión, no su traducción literal."
    ),
    "culturales": (
        "Da una definición breve en español con el contexto cultural "
        "necesario para entenderla."
    ),
    "onomatopeyas": (
        "Clasifica la sensación o el sonido que representa cada onomatopeya "
        "y traduce esa idea al español."
    ),
}

_CABECERA_JSON = (
    "Eres un lexicógrafo japonés-español. Devuelve EXCLUSIVAMENTE un array "
    'JSON válido, sin texto adicional y sin bloques de código. Cada elemento '
    'debe tener exactamente las claves "id", "significado_es" y "matices". '
    'Usa el valor "id" tal y como se te indica.\n'
)

# Heurística sobre la columna `tipo` (POS de JMdict) para agrupar por categoría.
_FILTROS_CATEGORIA: dict[str, list[str]] = {
    "verbos": ["tipo LIKE 'v%'", "tipo LIKE '%, v%'", "tipo LIKE '%aux-v%'"],
    "idiomas_expresiones": ["tipo LIKE '%exp%'", "tipo LIKE '%int%'"],
    "onomatopeyas": ["tipo LIKE '%adv-to%'", "tipo LIKE '%onomatopeya%'"],
    "culturales": ["tipo LIKE '%n%'", "tipo LIKE '%pn%'", "tipo LIKE '%adj%'"],
}


def construir_prompt(categoria: str, palabras: Sequence[Any]) -> str:
    """Construye el prompt de un lote categorizado de palabras.

    Cada fila debe exponer por índice: id, texto, lectura_kana y
    significado_en.
    """
    instruccion = _INSTRUCCIONES_CATEGORIA.get(
        categoria, "Traduce al español el significado de cada palabra."
    )
    entradas = [
        {
            "id": fila[0],
            "palabra": fila[1],
            "lectura": fila[2],
            "significado_en": fila[3],
        }
        for fila in palabras
    ]
    return (
        _CABECERA_JSON
        + instruccion
        + "\nEntrada (JSON):\n"
        + json.dumps(entradas, ensure_ascii=False)
        + "\nSalida (JSON array):"
    )


def parsear_respuesta_json(crudo: str) -> list[dict]:
    """Extrae el array de objetos JSON de la respuesta del modelo."""
    texto = (crudo or "").strip()
    if texto.startswith("```"):
        texto = texto.strip("`")
        if texto.lower().startswith("json"):
            texto = texto[4:]
        texto = texto.strip()

    inicio, fin = texto.find("["), texto.rfind("]")
    if inicio != -1 and fin >= inicio:
        fragmento = texto[inicio : fin + 1]
    else:
        inicio, fin = texto.find("{"), texto.rfind("}")
        if inicio == -1 or fin < inicio:
            raise ErrorJsonRespuesta("La respuesta no contiene JSON.")
        fragmento = texto[inicio : fin + 1]

    try:
        datos = json.loads(fragmento)
    except ValueError as exc:
        raise ErrorJsonRespuesta(f"JSON inválido: {exc}") from exc

    if isinstance(datos, dict):
        datos = [datos]
    if not isinstance(datos, list):
        raise ErrorJsonRespuesta("La respuesta no es un array JSON.")
    elementos = [d for d in datos if isinstance(d, dict)]
    if not elementos:
        raise ErrorJsonRespuesta("El array JSON no contiene objetos.")
    return elementos


def dividir_lote(lote: list) -> tuple[list, list]:
    """Divide un lote a la mitad para el reintorno recursivo."""
    medio = len(lote) // 2
    return lote[:medio], lote[medio:]


class RefinadorOllama:
    """Refina significados y matices consultando un modelo local."""

    URL_POR_DEFECTO = "http://localhost:11434/api/generate"
    MODELO = "qwen2.5:7b"
    CONTEXT_LENGTH = 16384
    TAMANO_LOTE_POR_DEFECTO = 50
    TAMANO_LOTE_MAXIMO = 100

    def __init__(
        self,
        conn: sqlite3.Connection,
        url: str = URL_POR_DEFECTO,
        modelo: str = MODELO,
        llamar: LlamarFn | None = None,
        timeout: float = 120.0,
        reintentos: int = 3,
    ) -> None:
        self.conn = conn
        self.url = url
        self.modelo = modelo
        self.timeout = timeout
        self.reintentos = max(1, reintentos)
        self._llamar = llamar
        self.cancelado = False
        self.callback_progreso: Callback | None = None
        self.callback_error: CallbackError | None = None

    # ── Disponibilidad ───────────────────────────────────────────────────
    def disponible(self) -> bool:
        """True si hay una función inyectada o si Ollama responde en localhost."""
        if self._llamar is not None:
            return True
        try:
            import requests

            base = self.url.rsplit("/api/", 1)[0]
            respuesta = requests.get(f"{base}/api/tags", timeout=2)
            return respuesta.status_code == 200
        except Exception:
            return False

    def _peticion(self, prompt: str) -> str:
        if self._llamar is not None:
            return str(self._llamar(prompt))
        import requests

        carga = {
            "model": self.modelo,
            "prompt": prompt,
            "stream": False,
            "options": {"num_ctx": self.CONTEXT_LENGTH, "temperature": 0.2},
        }
        ultimo: Exception | None = None
        for intento in range(self.reintentos):
            try:
                respuesta = requests.post(self.url, json=carga, timeout=self.timeout)
                respuesta.raise_for_status()
                datos = respuesta.json()
                return str(datos.get("response", ""))
            except Exception as exc:
                ultimo = exc
                if intento < self.reintentos - 1:
                    time.sleep(2**intento)
        raise ErrorOllama(f"No se pudo consultar Ollama: {ultimo}")

    # ── Selección de pendientes ──────────────────────────────────────────
    def _seleccionar_por_categoria(self, categoria: str, limite: int):
        consulta = (
            "SELECT id, texto, lectura_kana, significado_en, tipo FROM word "
            "WHERE (significado_es IS NULL OR significado_es = '') "
            "AND significado_en IS NOT NULL AND significado_en != '' "
            "AND COALESCE(revisada, 0) = 0"
        )
        filtros = _FILTROS_CATEGORIA.get(categoria)
        if filtros:
            consulta += " AND (" + " OR ".join(filtros) + ")"
        consulta += " ORDER BY id LIMIT ?"
        return self.conn.execute(consulta, (limite,)).fetchall()

    # ── Refinamiento ─────────────────────────────────────────────────────
    def _mapear_resultados(
        self, palabras: Sequence[Any], datos: list[dict]
    ) -> dict[int, dict]:
        por_id: dict[int, dict] = {}
        for dato in datos:
            try:
                por_id[int(dato.get("id"))] = dato
            except (TypeError, ValueError):
                continue
        resultado: dict[int, dict] = {}
        for indice, fila in enumerate(palabras):
            word_id = int(fila[0])
            dato = por_id.get(word_id)
            if dato is None and indice < len(datos) and datos[indice].get("id") is None:
                dato = datos[indice]
            if dato:
                resultado[word_id] = dato
        return resultado

    def _refinar_recursivo(self, categoria: str, palabras: list) -> dict[int, dict]:
        if not palabras:
            return {}
        if self.cancelado:
            return {}
        prompt = construir_prompt(categoria, palabras)
        try:
            crudo = self._peticion(prompt)
        except ErrorOllama as exc:
            self._emitir_error(str(exc))
            return {}
        try:
            datos = parsear_respuesta_json(crudo)
        except ErrorJsonRespuesta:
            if len(palabras) == 1:
                self._emitir_error("Respuesta no válida; la palabra queda pendiente.")
                return {}
            izquierda, derecha = dividir_lote(palabras)
            resultado = self._refinar_recursivo(categoria, izquierda)
            resultado.update(self._refinar_recursivo(categoria, derecha))
            return resultado
        return self._mapear_resultados(palabras, datos)

    def _guardar_resultado(self, word_id: int, datos: dict) -> bool:
        significado = str(datos.get("significado_es") or "").strip()
        matices = str(datos.get("matices") or "").strip() or None
        if significado:
            return guardar_traduccion(
                self.conn, word_id, significado, "ollama", matices=matices
            )
        if matices:
            return guardar_matices(self.conn, word_id, matices)
        return False

    def refinar_lote(self, categoria: str, tamano_lote: int = 50) -> int:
        """Refina un lote pendiente de la categoría indicada."""
        if not self.disponible():
            self._emitir_error("Ollama no está accesible en localhost.")
            return 0
        tamano = max(1, min(tamano_lote, self.TAMANO_LOTE_MAXIMO))
        palabras = self._seleccionar_por_categoria(categoria, tamano)
        if not palabras:
            return 0

        self._emitir_progreso(0, len(palabras))
        resultados = self._refinar_recursivo(categoria, list(palabras))
        actualizadas = 0
        for word_id, datos in resultados.items():
            if self._guardar_resultado(word_id, datos):
                actualizadas += 1
        self.conn.commit()
        self._emitir_progreso(len(palabras), len(palabras))
        return actualizadas

    def refinar_palabra(self, word_id: int, categoria: str) -> bool:
        """Refina una sola palabra bajo demanda desde la interfaz."""
        fila = self.conn.execute(
            "SELECT id, texto, lectura_kana, significado_en FROM word WHERE id = ?",
            (word_id,),
        ).fetchone()
        if fila is None:
            return False
        if not self.disponible():
            self._emitir_error("Ollama no está accesible en localhost.")
            return False
        resultados = self._refinar_recursivo(categoria, [fila])
        datos = resultados.get(word_id)
        if not datos:
            return False
        guardado = self._guardar_resultado(word_id, datos)
        self.conn.commit()
        return guardado

    # ── Avisos ───────────────────────────────────────────────────────────
    def _emitir_progreso(self, hecho: int, total: int) -> None:
        if self.callback_progreso:
            self.callback_progreso(hecho, total)

    def _emitir_error(self, mensaje: str) -> None:
        if self.callback_error:
            self.callback_error(mensaje)

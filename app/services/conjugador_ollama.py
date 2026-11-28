"""Respaldo de conjugación con Ollama (qwen2.5:7b) para casos irregulares.

Solo se usa cuando el motor determinista marca `requiere_ia` o cuando el
usuario lo pide desde la interfaz. Es tolerante a fallos y nunca bloquea el
arranque de la aplicación: si Ollama no responde, devuelve ``None``.

Devuelve exactamente la misma estructura JSON que
`app.services.conjugaciones.ResultadoConjugacion` para que la persistencia sea
uniforme.
"""

from __future__ import annotations

import json
import os
import time
from typing import Optional

try:  # La versión cliente no incluye `requests`; el módulo debe seguir importable.
    import requests
except ImportError:  # pragma: no cover - build cliente sin red
    requests = None

from app.services.conjugaciones import METADATOS_FORMAS, _a_romaji

MODELO_POR_DEFECTO = "qwen2.5:7b"
HOST_POR_DEFECTO = "http://localhost:11434"

_INSTRUCCIONES = """Eres un experto en gramática japonesa para hispanohablantes.
Conjuga el verbo japonés y responde SOLO con un objeto JSON válido, sin texto
adicional. Esquema exacto:
{
  "clase": "godan|ichidan|suru|kuru",
  "grupo": 1,
  "conjugaciones": [
    {"clave": "diccionario", "escritura": "", "lectura": "", "espanol": ""}
  ]
}
Usa EXACTAMENTE estas claves, en este orden:
diccionario, masu, nai, masen, ta, mashita, nakatta, masen_deshita, te,
potencial, pasiva, causativa, volitiva, condicional_ba, condicional_tara,
imperativa, prohibitiva.
`escritura` es la forma con kanji y `lectura` la misma forma en kana.
`espanol` es el matiz traducido al español en pocas palabras.
No inventes conjugaciones de otros verbos. No incluyas comentarios."""


class ConjugadorOllama:
    """Cliente mínimo para pedir conjugaciones estructuradas a Ollama.

    El modelo se resuelve de forma diferida: primero el indicado en el
    constructor, luego la variable de entorno ``OLLAMA_MODEL`` y, si no está
    instalado, se elige automáticamente el mejor modelo conversacional
    disponible en el servidor (así no falla si solo hay variantes -coder).
    """

    def __init__(
        self,
        modelo: Optional[str] = None,
        host: Optional[str] = None,
        timeout: int = 90,
    ) -> None:
        self.host = (host or os.environ.get("OLLAMA_HOST") or HOST_POR_DEFECTO).rstrip("/")
        self.timeout = timeout
        self._modelo_config = (
            modelo or os.environ.get("OLLAMA_MODEL") or MODELO_POR_DEFECTO
        )
        self._modelo_resuelto: Optional[str] = None
        self.ultimo_error: Optional[str] = None

    @property
    def modelo(self) -> str:
        """Nombre del modelo a usar (resuelto si ya se consultó al servidor)."""
        return self._modelo_resuelto or self._modelo_config

    def modelos_disponibles(self, timeout: float = 3.0) -> list[str]:
        """Lista los modelos instalados; vacía si el servidor no responde."""
        if requests is None:
            return []
        try:
            respuesta = requests.get(f"{self.host}/api/tags", timeout=timeout)
            respuesta.raise_for_status()
            return [m.get("name", "") for m in respuesta.json().get("models", [])]
        except (requests.RequestException, ValueError):
            return []

    def resolver_modelo(self, forzar: bool = False) -> Optional[str]:
        """Devuelve un modelo válido instalado en el servidor."""
        if self._modelo_resuelto and not forzar:
            return self._modelo_resuelto
        disponibles = [m for m in self.modelos_disponibles() if m]
        if not disponibles:
            self.ultimo_error = (
                f"No se pudo conectar con Ollama en {self.host} "
                "(¿está en ejecución?)"
            )
            self._modelo_resuelto = None
            return None
        if self._modelo_config in disponibles:
            self._modelo_resuelto = self._modelo_config
        else:
            self._modelo_resuelto = self._elegir_modelo(disponibles)
        return self._modelo_resuelto

    @staticmethod
    def _elegir_modelo(disponibles: list[str]) -> str:
        """Prefiere un instruct general; si solo hay -coder, lo usa igual."""
        sin_embed = [m for m in disponibles if "embed" not in m.lower()]
        candidatos = sin_embed or disponibles
        preferidos = [
            m for m in candidatos
            if "qwen" in m.lower() and "instruct" in m.lower() and "coder" not in m.lower()
        ]
        qwen = [m for m in candidatos if "qwen" in m.lower()]
        return (preferidos or qwen or candidatos)[0]

    def disponible(self, timeout: float = 1.5) -> bool:
        """Comprueba si el servidor Ollama responde sin bloquear mucho."""
        if requests is None:
            return False
        try:
            respuesta = requests.get(f"{self.host}/api/tags", timeout=timeout)
            return respuesta.status_code == 200
        except requests.RequestException:
            return False

    def conjugar(
        self,
        verbo: str,
        lectura: Optional[str] = None,
        significado: Optional[str] = None,
    ) -> Optional[dict]:
        """Solicita las conjugaciones y devuelve el dict normalizado o None."""
        verbo = (verbo or "").strip()
        if not verbo or requests is None:
            return None
        self.ultimo_error = None
        modelo = self.resolver_modelo()
        if not modelo:
            return None
        lectura = (lectura or verbo).strip()
        pista = f"Significado aproximado en español: {significado}." if significado else ""
        prompt = (
            f"{_INSTRUCCIONES}\n\n"
            f"Verbo: {verbo}\nLectura: {lectura}\n{pista}"
        )
        try:
            respuesta = requests.post(
                f"{self.host}/api/generate",
                json={
                    "model": modelo,
                    "prompt": prompt,
                    "stream": False,
                    "format": "json",
                    "options": {"temperature": 0.2, "num_ctx": 16384},
                },
                timeout=self.timeout,
            )
            respuesta.raise_for_status()
            contenido = respuesta.json().get("response", "")
        except requests.HTTPError as exc:
            detalle = ""
            try:
                detalle = respuesta.json().get("error", "")
            except (ValueError, AttributeError):
                detalle = getattr(exc.response, "text", "") or ""
            status = exc.response.status_code if exc.response is not None else "?"
            self.ultimo_error = f"Ollama respondió {status}: {detalle}".strip()
            return None
        except (requests.RequestException, ValueError) as exc:
            self.ultimo_error = f"Error de conexión con Ollama: {exc}"
            return None

        datos = self._parsear(contenido)
        if datos is None:
            self.ultimo_error = "La respuesta de Ollama no era JSON válido."
            return None
        return self._normalizar(datos, verbo, lectura)

    # ── Interno ───────────────────────────────────────────────────────────────

    @staticmethod
    def _parsear(contenido: str) -> Optional[dict]:
        texto = (contenido or "").strip()
        if not texto:
            return None
        if texto.startswith("```"):
            texto = texto.strip("`")
            texto = texto.split("\n", 1)[-1] if "\n" in texto else texto
        try:
            datos = json.loads(texto)
        except json.JSONDecodeError:
            inicio, fin = texto.find("{"), texto.rfind("}")
            if inicio == -1 or fin <= inicio:
                return None
            try:
                datos = json.loads(texto[inicio : fin + 1])
            except json.JSONDecodeError:
                return None
        return datos if isinstance(datos, dict) else None

    @staticmethod
    def _normalizar(datos: dict, verbo: str, lectura: str) -> Optional[dict]:
        crudas = datos.get("conjugaciones")
        if isinstance(crudas, dict):  # el modelo pudo devolver un objeto indexado
            crudas = [{"clave": k, **(v if isinstance(v, dict) else {"escritura": v})}
                      for k, v in crudas.items()]
        if not isinstance(crudas, list):
            return None

        por_clave = {}
        for item in crudas:
            if not isinstance(item, dict):
                continue
            clave = item.get("clave")
            if clave in METADATOS_FORMAS:
                por_clave[clave] = item

        if "diccionario" not in por_clave:
            return None

        formas = []
        for clave, (etiqueta, categoria, nivel) in METADATOS_FORMAS.items():
            item = por_clave.get(clave)
            if not item:
                continue
            escritura = str(item.get("escritura") or "").strip()
            lectura_forma = str(item.get("lectura") or escritura).strip()
            if not escritura:
                continue
            formas.append(
                {
                    "clave": clave,
                    "etiqueta": etiqueta,
                    "categoria": categoria,
                    "nivel": nivel,
                    "escritura": escritura,
                    "lectura": lectura_forma,
                    "romaji": _a_romaji(lectura_forma),
                    "raiz": str(item.get("raiz") or "").strip(),
                    "sufijo": str(item.get("sufijo") or "").strip(),
                    "espanol": str(item.get("espanol") or "").strip(),
                }
            )
        if not formas:
            return None

        clase = str(datos.get("clase") or "").strip().lower()
        if clase not in ("godan", "ichidan", "suru", "kuru"):
            clase = "desconocida"
        try:
            grupo = int(datos.get("grupo") or 0)
        except (TypeError, ValueError):
            grupo = 0

        return {
            "version": 1,
            "verbo": verbo,
            "lectura": lectura,
            "romaji": _a_romaji(lectura),
            "clase": clase,
            "grupo": grupo,
            "generado_por": "ollama",
            "confianza": "media",
            "requiere_ia": False,
            "nota": "Generado por Ollama; revisar antes de confiar plenamente.",
            "conjugaciones": formas,
        }


def conjugar_con_reintentos(
    cliente: ConjugadorOllama,
    verbo: str,
    lectura: Optional[str] = None,
    significado: Optional[str] = None,
    intentos: int = 3,
) -> Optional[dict]:
    """Reintenta con retroceso exponencial; nunca lanza excepciones."""
    for intento in range(intentos):
        resultado = cliente.conjugar(verbo, lectura, significado)
        if resultado:
            return resultado
        if intento < intentos - 1:
            time.sleep(2 ** intento)
    return None

from __future__ import annotations

import os

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None


def traducir_ollama(texto: str, destino: str = "es") -> str:
    """Traduce mediante Ollama solo bajo una llamada explícita."""
    if requests is None or not texto.strip():
        raise RuntimeError("Ollama no está disponible en esta instalación.")
    idioma = "español" if destino == "es" else "inglés"
    host = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
    modelo = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")
    respuesta = requests.post(
        f"{host}/api/generate",
        json={
            "model": modelo,
            "prompt": (
                f"Traduce exactamente este texto al {idioma}. "
                "Mantén nombres propios, etiquetas y formato. "
                "Devuelve solo la traducción:\n\n" + texto
            ),
            "stream": False,
            "options": {"temperature": 0.2},
        },
        timeout=90,
    )
    respuesta.raise_for_status()
    return str(respuesta.json().get("response", "")).strip()


def traducir_deepl(texto: str, destino: str = "ES") -> str:
    """Traduce un párrafo con DeepL usando la clave configurada."""
    if not texto.strip():
        raise RuntimeError("No hay texto para traducir.")
    try:
        import deepl
    except ImportError as exc:
        raise RuntimeError("La biblioteca opcional de DeepL no está instalada.") from exc
    from app.ajustes import leer_ajuste
    clave = leer_ajuste("deepl_api_key", "")
    if not clave:
        raise RuntimeError("Configura la clave de DeepL en Ajustes.")
    resultado = deepl.Translator(clave).translate_text(
        texto,
        target_lang=destino.upper(),
    )
    return getattr(resultado, "text", "") or ""

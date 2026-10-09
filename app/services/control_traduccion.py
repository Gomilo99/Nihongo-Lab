"""Controlador único de los pipelines de traducción híbrida.

Coordina ``TraductorMarian``, ``RefinadorOllama`` y ``TraductorDeepL`` y expone
la API que consume la interfaz (``app/ui``). Convive con ``TraductorFondo``
(Argos/deep-translator) sin reemplazarlo.

Los métodos directos son síncronos y emiten señales Qt de progreso; para no
bloquear la interfaz se ofrecen envoltorios ``lanzar_*`` que los ejecutan en un
hilo propio y permiten ``cancelar()``.
"""

from __future__ import annotations

import sqlite3
import threading
from typing import Callable

from PySide6.QtCore import QObject, Signal

from app.entorno import en_modo_cliente
from app.services.refinador_ollama import RefinadorOllama
from app.services.traduccion_deepl import TraductorDeepL
from app.services.traduccion_marian import TraductorMarian


class ControlTraduccion(QObject):
    """Punto de entrada de la UI a los servicios de traducción."""

    progreso = Signal(int, int)
    traduccion_actualizada = Signal(int, str)
    error = Signal(str)

    def __init__(
        self,
        db_conn: sqlite3.Connection,
        db_path: str | None = None,
        marian: TraductorMarian | None = None,
        ollama: RefinadorOllama | None = None,
        deepl: TraductorDeepL | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.db_conn = db_conn
        self.db_path = db_path
        self.modo_cliente = en_modo_cliente()
        self.cancelado = False
        self._hilos: list[threading.Thread] = []

        self.marian = marian or TraductorMarian(db_conn)
        self.ollama = ollama or RefinadorOllama(db_conn)
        self.deepl = deepl or TraductorDeepL(db_conn)
        for servicio in (self.marian, self.ollama):
            servicio.callback_progreso = self._emitir_progreso
            servicio.callback_error = self.error.emit

    # ── Métodos individuales ─────────────────────────────────────────────
    def retranslate_word_deepl(self, word_id: int) -> bool:
        """Re-traduce una palabra con DeepL (acción manual)."""
        if not self._permitido():
            return False
        try:
            resultado = self.deepl.retraducir_palabra(word_id)
        except Exception as exc:
            self.error.emit(f"DeepL: {exc}")
            return False
        if resultado:
            self._emitir_actualizada(word_id)
        elif getattr(self.deepl, "ultimo_error", ""):
            self.error.emit(self.deepl.ultimo_error)
        return resultado

    def retranslate_word_ollama(self, word_id: int, categoria: str) -> bool:
        """Refina una palabra con Ollama bajo la categoría indicada."""
        if not self._permitido():
            return False
        try:
            resultado = self.ollama.refinar_palabra(word_id, categoria)
        except Exception as exc:
            self.error.emit(f"Ollama: {exc}")
            return False
        if resultado:
            self._emitir_actualizada(word_id)
        return resultado

    # ── Trabajos por lotes ───────────────────────────────────────────────
    def run_marianmt_pipeline(self, limite: int = 1000) -> int:
        """Traduce las glosas pendientes con MarianMT y devuelve el total."""
        if not self._permitido():
            return 0
        self._reiniciar_cancelacion()
        try:
            return self.marian.traducir_pendientes(limite=limite)
        except Exception as exc:
            self.error.emit(f"MarianMT: {exc}")
            return 0

    def run_ollama_batch_pipeline(self, categoria: str, tamano_lote: int = 50) -> int:
        """Refina un lote de la categoría indicada y devuelve el total."""
        if not self._permitido():
            return 0
        self._reiniciar_cancelacion()
        try:
            return self.ollama.refinar_lote(categoria, tamano_lote=tamano_lote)
        except Exception as exc:
            self.error.emit(f"Ollama: {exc}")
            return 0

    # ── Ejecución en segundo plano ───────────────────────────────────────
    def lanzar_marianmt(self, limite: int = 1000) -> threading.Thread:
        return self._lanzar(self.run_marianmt_pipeline, limite)

    def lanzar_ollama_batch(
        self, categoria: str, tamano_lote: int = 50
    ) -> threading.Thread:
        return self._lanzar(self.run_ollama_batch_pipeline, categoria, tamano_lote)

    def lanzar_retranslate_deepl(self, word_id: int) -> threading.Thread:
        return self._lanzar(self.retranslate_word_deepl, word_id)

    def lanzar_retranslate_ollama(
        self, word_id: int, categoria: str
    ) -> threading.Thread:
        return self._lanzar(self.retranslate_word_ollama, word_id, categoria)

    def _lanzar(self, funcion: Callable, *args) -> threading.Thread:
        hilo = threading.Thread(target=funcion, args=args, daemon=True)
        self._hilos.append(hilo)
        hilo.start()
        return hilo

    def cancelar(self) -> None:
        """Detiene los pipelines que estén en curso."""
        self.cancelado = True
        self.marian.cancelado = True
        self.ollama.cancelado = True

    # ── Estado para la interfaz ──────────────────────────────────────────
    def estado_deepl(self) -> str:
        usados = self.deepl.caracteres_usados()
        return f"DeepL: {usados}/{self.deepl.limite_mensual} caracteres usados este mes"

    def estado_modelos(self) -> str:
        # Comprobación barata (sin importar torch ni hacer red) para no bloquear
        # la interfaz al abrir los ajustes.
        import importlib.util

        marian = (
            "instalado"
            if importlib.util.find_spec("transformers")
            and importlib.util.find_spec("torch")
            else "no instalado"
        )
        deepl = "instalado" if importlib.util.find_spec("deepl") else "no instalado"
        url_ollama = getattr(self.ollama, "url", "http://localhost:11434")
        return f"MarianMT: {marian} · DeepL: {deepl} · Ollama: {url_ollama}"

    # ── Internos ─────────────────────────────────────────────────────────
    def _permitido(self) -> bool:
        if self.modo_cliente:
            self.error.emit("No disponible en la versión cliente (solo datos locales).")
            return False
        return True

    def _reiniciar_cancelacion(self) -> None:
        self.cancelado = False
        self.marian.cancelado = False
        self.ollama.cancelado = False

    def _emitir_progreso(self, hecho: int, total: int) -> None:
        self.progreso.emit(hecho, total)

    def _emitir_actualizada(self, word_id: int) -> None:
        fila = self.db_conn.execute(
            "SELECT significado_es FROM word WHERE id = ?", (word_id,)
        ).fetchone()
        if fila is not None:
            self.traduccion_actualizada.emit(word_id, fila[0] or "")

"""Controlador único de los pipelines de traducción híbrida.

Coordina ``TraductorMarian``, ``RefinadorOllama`` y ``TraductorDeepL`` y expone
la API que consume la interfaz (``app/ui``).

- MarianMT: traducción base rápida inglés → español (offline, opcional).
- Ollama: refinamiento de matices por categorías (local, opcional).
- DeepL: re-traducción de precisión bajo demanda (API Free, opcional).

Los métodos directos son síncronos y emiten señales Qt de progreso; para no
bloquear la interfaz se ofrecen envoltorios ``lanzar_*`` que los ejecutan en un
hilo propio y permiten ``cancelar()``.
"""

from __future__ import annotations

import sqlite3
import threading
from typing import Callable

from PySide6.QtCore import QObject, Signal, Slot

from app.entorno import en_modo_cliente
from app.data.db import get_db_path
from app.services.refinador_ollama import RefinadorOllama
from app.services.traduccion_deepl import TraductorDeepL, LIMITE_MENSUAL_DEFAULT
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
        # Leer límite de DeepL desde ajustes (por defecto 500k, configurable a 1M para Pro)
        from app.ajustes import leer_ajuste
        limite_deepl = leer_ajuste("deepl_limite_mensual", LIMITE_MENSUAL_DEFAULT)
        self.deepl = deepl or TraductorDeepL(db_conn, limite_mensual=limite_deepl)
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
            fila = self.db_conn.execute(
                "SELECT significado_es FROM word WHERE id = ?", (word_id,)
            ).fetchone()
            if fila is not None:
                self._emitir_actualizada(word_id, fila[0] or "")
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
            fila = self.db_conn.execute(
                "SELECT significado_es FROM word WHERE id = ?", (word_id,)
            ).fetchone()
            if fila is not None:
                self._emitir_actualizada(word_id, fila[0] or "")
        return resultado

    def traducir_prioritaria(self, word_id: int, texto_en: str) -> None:
        """Traduce una glosa inglesa a español con MarianMT (rápido, offline).

        Se ejecuta en un hilo aparte para no bloquear la UI y emite
        ``traduccion_actualizada`` cuando termina.
        """
        if not self._permitido() or not texto_en:
            return
        if not self.marian.disponible():
            self.error.emit("MarianMT no está instalado (faltan transformers/torch).")
            return
        db_path = self.db_path or str(get_db_path())

        def _worker(db_path=db_path):
            from app.data.db import get_connection
            from app.services.traduccion_comun import guardar_traduccion
            conn = get_connection(db_path)
            try:
                # Usa el método interno de MarianMT con caché (necesita conexión propia)
                marian_local = TraductorMarian(conn)
                # Copiar el callback de progreso/error si existe
                marian_local.callback_progreso = self.marian.callback_progreso
                marian_local.callback_error = self.marian.callback_error
                # Si teníamos función de traducción inyectada, usarla
                if self.marian._traducir_fn is not None:
                    marian_local._traducir_fn = self.marian._traducir_fn
                traduccion = marian_local._traducir_con_cache([texto_en])[0]
            except Exception as exc:
                self.error.emit(f"MarianMT: {exc}")
                conn.close()
                return
            if not traduccion:
                conn.close()
                return
            try:
                if guardar_traduccion(conn, word_id, traduccion, "marianmt"):
                    conn.commit()
                    self._emitir_actualizada(word_id, traduccion)
            finally:
                conn.close()

        hilo = threading.Thread(target=_worker, daemon=True)
        self._hilos.append(hilo)
        hilo.start()

    # ── Trabajos por lotes ───────────────────────────────────────────────
    def run_marianmt_pipeline(self, limite: int = 0) -> int:
        """Traduce las glosas pendientes con MarianMT y devuelve el total.

        ``limite=0`` (por defecto) significa sin límite.
        """
        if not self._permitido():
            return 0
        self._reiniciar_cancelacion()
        try:
            # limite=0 -> sin límite (pasar None a MarianMT)
            return self.marian.traducir_pendientes(limite=limite if limite > 0 else 0)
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
        """Re-traduce con DeepL en un hilo con conexión propia.

        SQLite no admite compartir la conexión entre hilos, así que el worker
        abre su propia conexión (igual que hace ``traducir_prioritaria``).
        """
        return self._lanzar(self._worker_retranslate_deepl, word_id)

    def lanzar_retranslate_ollama(
        self, word_id: int, categoria: str
    ) -> threading.Thread:
        """Refina con Ollama en un hilo con conexión propia."""
        return self._lanzar(self._worker_retranslate_ollama, word_id, categoria)

    def _worker_retranslate_deepl(self, word_id: int) -> None:
        conn = self._conexion_de_hilo()
        if conn is None:
            return
        try:
            servicio = TraductorDeepL(
                conn,
                clave=self.deepl.clave,
                limite_mensual=self.deepl.limite_mensual,
            )
            # Conserva el traductor inyectado (tests / doubles).
            servicio._traducir_fn = self.deepl._traducir_fn
            if servicio.retraducir_palabra(word_id):
                self._emitir_actualizada(word_id, servicio.ultimo_texto())
            elif servicio.ultimo_error:
                self.error.emit(servicio.ultimo_error)
        except Exception as exc:  # pragma: no cover - defensivo
            self.error.emit(f"DeepL: {exc}")
        finally:
            conn.close()

    def _worker_retranslate_ollama(self, word_id: int, categoria: str) -> None:
        conn = self._conexion_de_hilo()
        if conn is None:
            return
        try:
            servicio = RefinadorOllama(
                conn,
                url=self.ollama.url,
                modelo=self.ollama.modelo,
                timeout=self.ollama.timeout,
                reintentos=self.ollama.reintentos,
            )
            # Conserva la llamada inyectada (tests / doubles).
            servicio._llamar = self.ollama._llamar
            if servicio.refinar_palabra(word_id, categoria):
                fila = conn.execute(
                    "SELECT COALESCE(significado_es, '') FROM word WHERE id = ?",
                    (word_id,),
                ).fetchone()
                self._emitir_actualizada(word_id, fila[0] if fila else "")
        except Exception as exc:  # pragma: no cover - defensivo
            self.error.emit(f"Ollama: {exc}")
        finally:
            conn.close()

    def _conexion_de_hilo(self):
        """Abre una conexión propia para un worker (SQLite no la comparte)."""
        from app.data.db import get_connection

        try:
            return get_connection(self.db_path or None)
        except Exception as exc:  # pragma: no cover - defensivo
            self.error.emit(f"No se pudo abrir la base de datos: {exc}")
            return None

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
        """Estado de DeepL con uso real de la API si está disponible."""
        try:
            uso_real = self.deepl.obtener_uso_real()
            usados = uso_real.get("count", self.deepl.caracteres_usados())
            limite = uso_real.get("limit", self.deepl.limite_mensual)
            return f"DeepL: {usados}/{limite} caracteres usados este mes"
        except Exception:
            usados = self.deepl.caracteres_usados()
            return f"DeepL: {usados}/{self.deepl.limite_mensual} caracteres usados este mes (local)"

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
        # DeepL: comprobar si el paquete está instalado Y hay clave API configurada
        deepl_instalado = importlib.util.find_spec("deepl") is not None
        tiene_clave = bool(self.deepl._obtener_clave())
        if deepl_instalado and tiene_clave:
            deepl = "instalado"
        elif deepl_instalado:
            deepl = "instalado (sin clave API)"
        else:
            deepl = "no instalado"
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

    def _emitir_actualizada(self, word_id: int, traduccion: str) -> None:
        # Seguro para hilos: programa la emisión en el hilo principal (cola de eventos)
        from PySide6.QtCore import QMetaObject, Qt, Q_ARG
        QMetaObject.invokeMethod(
            self, "_emitir_actualizada_impl",
            Qt.ConnectionType.QueuedConnection,
            Q_ARG(int, word_id), Q_ARG(str, traduccion)
        )

    @Slot(int, str)
    def _emitir_actualizada_impl(self, word_id: int, traduccion: str) -> None:
        self.traduccion_actualizada.emit(word_id, traduccion)

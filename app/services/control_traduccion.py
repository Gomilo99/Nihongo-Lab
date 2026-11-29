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

from PySide6.QtCore import QCoreApplication, QMetaObject, QObject, QThread, Qt, Q_ARG, Signal, Slot

from app.entorno import en_modo_cliente
from app.data.db import get_db_path
from app.services.refinador_ollama import RefinadorOllama
from app.services.traduccion_deepl import TraductorDeepL, LIMITE_MENSUAL_DEFAULT
from app.services.traduccion_marian import TraductorMarian, contar_pendientes


class ControlTraduccion(QObject):
    """Punto de entrada de la UI a los servicios de traducción."""

    progreso = Signal(int, int)
    progreso_marian = Signal(int, int)
    marianmt_finalizado = Signal(int)
    traduccion_actualizada = Signal(int, str)
    traduccion_fallida = Signal(int, str)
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
        self._lock = threading.Lock()
        self._marian_lock = threading.Lock()
        self._hilos: list[threading.Thread] = []
        self._hilo_marian: threading.Thread | None = None
        self._hilo_ollama: threading.Thread | None = None
        self._servicios_activos: list[object] = []

        self.marian = marian or TraductorMarian(db_conn)
        self.ollama = ollama or RefinadorOllama(db_conn)
        # Leer límite de DeepL desde ajustes (por defecto 500k, configurable a 1M para Pro)
        from app.ajustes import leer_ajuste
        limite_deepl = leer_ajuste("deepl_limite_mensual", LIMITE_MENSUAL_DEFAULT)
        self.deepl = deepl or TraductorDeepL(db_conn, limite_mensual=limite_deepl)
        for servicio in (self.marian, self.ollama):
            servicio.callback_progreso = self._emitir_progreso
            servicio.callback_error = self._emitir_error

    # ── Métodos individuales ─────────────────────────────────────────────
    def retranslate_word_deepl(self, word_id: int) -> bool:
        """Re-traduce una palabra con DeepL (acción manual)."""
        if not self._permitido():
            return False
        try:
            resultado = self.deepl.retraducir_palabra(word_id)
        except Exception as exc:
            self._emitir_error(f"DeepL: {exc}")
            return False
        if resultado:
            fila = self.db_conn.execute(
                "SELECT significado_es FROM word WHERE id = ?", (word_id,)
            ).fetchone()
            if fila is not None:
                self._emitir_actualizada(word_id, fila[0] or "")
        elif getattr(self.deepl, "ultimo_error", ""):
            self._emitir_error(self.deepl.ultimo_error)
        return resultado

    def retranslate_word_ollama(self, word_id: int, categoria: str) -> bool:
        """Refina una palabra con Ollama bajo la categoría indicada."""
        if not self._permitido():
            return False
        try:
            resultado = self.ollama.refinar_palabra(word_id, categoria)
        except Exception as exc:
            self._emitir_error(f"Ollama: {exc}")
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
            msg = "MarianMT no está instalado (faltan transformers/torch)."
            self._emitir_error(msg)
            self._emitir_fallida(word_id, msg)
            return

        def _worker():
            from app.services.traduccion_comun import guardar_traduccion
            conn = self._conexion_de_hilo()
            if conn is None:
                self._emitir_fallida(word_id, "No se pudo abrir la base de datos.")
                return
            marian_local = TraductorMarian(conn, tamano_lote=self.marian.tamano_lote)
            marian_local.callback_progreso = self._emitir_progreso
            marian_local.callback_error = self._emitir_error
            if self.marian._traducir_fn is not None:
                marian_local._traducir_fn = self.marian._traducir_fn
            self._registrar_servicio(marian_local)
            try:
                with self._marian_lock:
                    if self.marian._modelo is not None and self.marian._tokenizer is not None:
                        marian_local._modelo = self.marian._modelo
                        marian_local._tokenizer = self.marian._tokenizer
                    errores_local: list[str] = []
                    marian_local.callback_error = lambda msg: (
                        errores_local.append(msg),
                        self._emitir_error(msg),
                    )
                    traduccion = marian_local._traducir_con_cache([texto_en])[0]
                    if marian_local._modelo is not None and self.marian._modelo is None:
                        self.marian._modelo = marian_local._modelo
                        self.marian._tokenizer = marian_local._tokenizer
                conn.commit()
            except Exception as exc:
                msg = f"MarianMT: {exc}"
                self._emitir_error(msg)
                self._emitir_fallida(word_id, msg)
                return
            finally:
                self._desregistrar_servicio(marian_local)

            if not traduccion:
                conn.close()
                msg = errores_local[-1] if errores_local else "No se obtuvo traducción de MarianMT."
                self._emitir_fallida(word_id, msg)
                return
            try:
                if guardar_traduccion(conn, word_id, traduccion, "marianmt"):
                    conn.commit()
                    self._emitir_actualizada(word_id, traduccion)
                else:
                    fila = conn.execute(
                        "SELECT COALESCE(significado_es, '') FROM word WHERE id = ?",
                        (word_id,),
                    ).fetchone()
                    if fila and fila[0]:
                        self._emitir_actualizada(word_id, fila[0])
                    else:
                        self._emitir_fallida(word_id, "No se pudo guardar la traducción.")
            except Exception as exc:
                msg = f"MarianMT: {exc}"
                self._emitir_error(msg)
                self._emitir_fallida(word_id, msg)
            finally:
                conn.close()

        self._lanzar(_worker)

    # ── Trabajos por lotes ───────────────────────────────────────────────
    def run_marianmt_pipeline(self, limite: int = 0) -> int:
        """Traduce las glosas pendientes con MarianMT y devuelve el total.

        ``limite=0`` (por defecto) significa sin límite.
        """
        if not self._permitido():
            return 0
        self._reiniciar_cancelacion()
        try:
            return self.marian.traducir_pendientes(limite=limite if limite > 0 else 0)
        except Exception as exc:
            self._emitir_error(f"MarianMT: {exc}")
            return 0

    def contar_pendientes_marian(self) -> int:
        """Glosas inglesas pendientes que MarianMT podría rellenar ahora mismo."""
        try:
            return contar_pendientes(self.db_conn)
        except Exception:  # pragma: no cover - defensivo
            return 0

    def run_ollama_batch_pipeline(self, categoria: str, tamano_lote: int = 50) -> int:
        """Refina un lote de la categoría indicada y devuelve el total."""
        if not self._permitido():
            return 0
        self._reiniciar_cancelacion()
        try:
            return self.ollama.refinar_lote(categoria, tamano_lote=tamano_lote)
        except Exception as exc:
            self._emitir_error(f"Ollama: {exc}")
            return 0

    # ── Ejecución en segundo plano ───────────────────────────────────────
    def lanzar_marianmt(self, limite: int = 0) -> threading.Thread:
        """Lanza MarianMT en segundo plano; ``limite=0`` traduce todos los pendientes."""
        with self._lock:
            # Si se detuvo el lote, no reaprovechar el hilo cancelado: el nuevo
            # worker se encarga de reactivar las banderas en _reiniciar_cancelacion.
            if (
                self._hilo_marian is not None
                and self._hilo_marian.is_alive()
                and not self.cancelado
            ):
                return self._hilo_marian
            hilo = self._lanzar_sin_lock(self._worker_marianmt, limite)
            self._hilo_marian = hilo
            return hilo

    def lanzar_ollama_batch(
        self, categoria: str, tamano_lote: int = 50
    ) -> threading.Thread:
        with self._lock:
            if self._hilo_ollama is not None and self._hilo_ollama.is_alive():
                return self._hilo_ollama
            hilo = self._lanzar_sin_lock(self._worker_ollama_batch, categoria, tamano_lote)
            self._hilo_ollama = hilo
            return hilo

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

    def _worker_marianmt(self, limite: int = 0) -> None:
        guardadas = 0
        if not self._permitido():
            self._emitir_marianmt_finalizado(0)
            return
        self._reiniciar_cancelacion()
        conn = self._conexion_de_hilo()
        if conn is None:
            self._emitir_marianmt_finalizado(0)
            return
        servicio = TraductorMarian(
            conn,
            traducir_fn=self.marian._traducir_fn,
            tamano_lote=self.marian.tamano_lote,
        )
        servicio.callback_progreso = self._emitir_progreso_marian
        servicio.callback_error = self._emitir_error
        self._registrar_servicio(servicio)
        try:
            with self._marian_lock:
                if self.marian._modelo is not None and self.marian._tokenizer is not None:
                    servicio._modelo = self.marian._modelo
                    servicio._tokenizer = self.marian._tokenizer
                guardadas = servicio.traducir_pendientes(
                    limite=limite if limite > 0 else 0
                )
                if servicio._modelo is not None and self.marian._modelo is None:
                    self.marian._modelo = servicio._modelo
                    self.marian._tokenizer = servicio._tokenizer
        except Exception as exc:  # pragma: no cover - defensivo
            self._emitir_error(f"MarianMT: {exc}")
        finally:
            self._desregistrar_servicio(servicio)
            conn.close()
            self._emitir_marianmt_finalizado(guardadas)

    def _worker_ollama_batch(self, categoria: str, tamano_lote: int = 50) -> None:
        if not self._permitido():
            return
        self._reiniciar_cancelacion()
        conn = self._conexion_de_hilo()
        if conn is None:
            return
        servicio = RefinadorOllama(
            conn,
            url=self.ollama.url,
            modelo=self.ollama.modelo,
            llamar=self.ollama._llamar,
            timeout=self.ollama.timeout,
            reintentos=self.ollama.reintentos,
        )
        servicio.callback_progreso = self._emitir_progreso
        servicio.callback_error = self._emitir_error
        self._registrar_servicio(servicio)
        try:
            servicio.refinar_lote(categoria, tamano_lote=tamano_lote)
        except Exception as exc:  # pragma: no cover - defensivo
            self._emitir_error(f"Ollama: {exc}")
        finally:
            self._desregistrar_servicio(servicio)
            conn.close()

    def _worker_retranslate_deepl(self, word_id: int) -> None:
        if not self._permitido():
            self._emitir_fallida(word_id, "No disponible en la versión cliente.")
            return
        conn = self._conexion_de_hilo()
        if conn is None:
            self._emitir_fallida(word_id, "No se pudo abrir la base de datos.")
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
            else:
                msg = servicio.ultimo_error or "DeepL no actualizó la traducción."
                if servicio.ultimo_error:
                    self._emitir_error(servicio.ultimo_error)
                self._emitir_fallida(word_id, msg)
        except Exception as exc:  # pragma: no cover - defensivo
            msg = f"DeepL: {exc}"
            self._emitir_error(msg)
            self._emitir_fallida(word_id, msg)
        finally:
            conn.close()

    def _worker_retranslate_ollama(self, word_id: int, categoria: str) -> None:
        if not self._permitido():
            self._emitir_fallida(word_id, "No disponible en la versión cliente.")
            return
        conn = self._conexion_de_hilo()
        if conn is None:
            self._emitir_fallida(word_id, "No se pudo abrir la base de datos.")
            return
        servicio = RefinadorOllama(
            conn,
            url=self.ollama.url,
            modelo=self.ollama.modelo,
            timeout=self.ollama.timeout,
            reintentos=self.ollama.reintentos,
        )
        # Conserva la llamada inyectada (tests / doubles).
        servicio._llamar = self.ollama._llamar
        errores_local: list[str] = []
        servicio.callback_error = lambda msg: (
            errores_local.append(msg),
            self._emitir_error(msg),
        )
        self._registrar_servicio(servicio)
        try:
            if servicio.refinar_palabra(word_id, categoria):
                fila = conn.execute(
                    "SELECT COALESCE(significado_es, '') FROM word WHERE id = ?",
                    (word_id,),
                ).fetchone()
                self._emitir_actualizada(word_id, fila[0] if fila else "")
            else:
                msg = errores_local[-1] if errores_local else "Ollama no actualizó la traducción."
                self._emitir_fallida(word_id, msg)
        except Exception as exc:  # pragma: no cover - defensivo
            msg = f"Ollama: {exc}"
            self._emitir_error(msg)
            self._emitir_fallida(word_id, msg)
        finally:
            self._desregistrar_servicio(servicio)
            conn.close()

    def _resolver_db_path(self) -> str | None:
        if self.db_path:
            return self.db_path
        try:
            fila = self.db_conn.execute("PRAGMA database_list").fetchone()
            if fila is not None and len(fila) >= 3 and fila[2]:
                return str(fila[2])
        except Exception:
            pass
        return None

    def _conexion_de_hilo(self):
        """Abre una conexión propia para un worker (SQLite no la comparte)."""
        from app.data.db import get_connection

        ruta = self._resolver_db_path()
        if ruta is None:
            # Si db_conn es :memory:, no se puede reabrir en otro hilo.
            try:
                fila = self.db_conn.execute("PRAGMA database_list").fetchone()
                if fila is not None and len(fila) >= 3 and not fila[2]:
                    self._emitir_error("La base de datos en memoria no admite hilos secundarios.")
                    return None
            except Exception:
                pass
            ruta = str(get_db_path())
        try:
            return get_connection(ruta)
        except Exception as exc:  # pragma: no cover - defensivo
            self._emitir_error(f"No se pudo abrir la base de datos: {exc}")
            return None

    def _lanzar(self, funcion: Callable, *args) -> threading.Thread:
        with self._lock:
            return self._lanzar_sin_lock(funcion, *args)

    def _lanzar_sin_lock(self, funcion: Callable, *args) -> threading.Thread:
        self._hilos = [h for h in self._hilos if h.is_alive()]
        hilo = threading.Thread(target=funcion, args=args, daemon=True)
        self._hilos.append(hilo)
        hilo.start()
        return hilo

    def _registrar_servicio(self, servicio: object) -> None:
        with self._lock:
            if self.cancelado and hasattr(servicio, "cancelado"):
                servicio.cancelado = True
            self._servicios_activos.append(servicio)

    def _desregistrar_servicio(self, servicio: object) -> None:
        with self._lock:
            self._servicios_activos = [
                s for s in self._servicios_activos if s is not servicio
            ]

    def cancelar(self) -> None:
        """Detiene los pipelines que estén en curso."""
        with self._lock:
            self.cancelado = True
            self.marian.cancelado = True
            self.ollama.cancelado = True
            for servicio in self._servicios_activos:
                if hasattr(servicio, "cancelado"):
                    servicio.cancelado = True

    # ── Estado para la interfaz ──────────────────────────────────────────
    def estado_deepl(self, consultar_api: bool = False) -> str:
        """Estado de DeepL (local por defecto para no bloquear el arranque)."""
        if consultar_api:
            try:
                uso_real = self.deepl.obtener_uso_real()
                usados = uso_real.get("count", self.deepl.caracteres_usados())
                limite = uso_real.get("limit", self.deepl.limite_mensual)
                return f"DeepL: {usados}/{limite} caracteres usados este mes"
            except Exception:
                pass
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
            self._emitir_error("No disponible en la versión cliente (solo datos locales).")
            return False
        return True

    def _reiniciar_cancelacion(self) -> None:
        with self._lock:
            self.cancelado = False
            self.marian.cancelado = False
            self.ollama.cancelado = False

    def _invocar_en_hilo_principal(self, slot_nombre: str, emit_directo, *args) -> None:
        if QCoreApplication.instance() is None or QThread.currentThread() == self.thread():
            emit_directo(*args)
            return
        q_args = [Q_ARG(type(arg), arg) for arg in args]
        try:
            QMetaObject.invokeMethod(
                self,
                slot_nombre,
                Qt.ConnectionType.QueuedConnection,
                *q_args,
            )
        except RuntimeError:
            pass

    def _emitir_progreso(self, hecho: int, total: int) -> None:
        self._invocar_en_hilo_principal(
            "_emitir_progreso_impl", self.progreso.emit, int(hecho), int(total)
        )

    def _emitir_progreso_marian(self, hecho: int, total: int) -> None:
        """Progreso exclusivo del lote MarianMT (no se mezcla con Ollama)."""
        self._emitir_progreso(hecho, total)
        self._invocar_en_hilo_principal(
            "_emitir_progreso_marian_impl", self.progreso_marian.emit,
            int(hecho), int(total),
        )

    def _emitir_marianmt_finalizado(self, guardadas: int) -> None:
        self._invocar_en_hilo_principal(
            "_emitir_marianmt_finalizado_impl", self.marianmt_finalizado.emit,
            int(guardadas),
        )

    def _emitir_error(self, mensaje: str) -> None:
        self._invocar_en_hilo_principal(
            "_emitir_error_impl", self.error.emit, str(mensaje)
        )

    def _emitir_actualizada(self, word_id: int, traduccion: str) -> None:
        self._invocar_en_hilo_principal(
            "_emitir_actualizada_impl",
            self.traduccion_actualizada.emit,
            int(word_id),
            str(traduccion),
        )

    def _emitir_fallida(self, word_id: int, mensaje: str) -> None:
        self._invocar_en_hilo_principal(
            "_emitir_fallida_impl",
            self.traduccion_fallida.emit,
            int(word_id),
            str(mensaje),
        )

    @Slot(int, int)
    def _emitir_progreso_impl(self, hecho: int, total: int) -> None:
        self.progreso.emit(hecho, total)

    @Slot(int, int)
    def _emitir_progreso_marian_impl(self, hecho: int, total: int) -> None:
        self.progreso_marian.emit(hecho, total)

    @Slot(int)
    def _emitir_marianmt_finalizado_impl(self, guardadas: int) -> None:
        self.marianmt_finalizado.emit(guardadas)

    @Slot(str)
    def _emitir_error_impl(self, mensaje: str) -> None:
        self.error.emit(mensaje)

    @Slot(int, str)
    def _emitir_actualizada_impl(self, word_id: int, traduccion: str) -> None:
        self.traduccion_actualizada.emit(word_id, traduccion)

    @Slot(int, str)
    def _emitir_fallida_impl(self, word_id: int, mensaje: str) -> None:
        self.traduccion_fallida.emit(word_id, mensaje)

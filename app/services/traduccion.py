import queue
import sqlite3
import threading
import time

from PySide6.QtCore import QObject, Signal


class TraductorFondo(QObject):
    """Traduce glosas inglesas a español sin bloquear la interfaz."""

    progreso = Signal(int, int)
    traduccion_actualizada = Signal(int, str)
    error = Signal(str)

    def __init__(self, db_path):
        super().__init__()
        self.db_path = db_path
        self.cola_prioridad = queue.Queue()
        self.activo = False
        self.traduccion_masiva = False
        self.hilo = None
        self._cache = {}
        self._translator = None
        self._argos_translator = None

    def iniciar(self):
        if not self.activo:
            self.activo = True
            self.hilo = threading.Thread(target=self._worker, daemon=True)
            self.hilo.start()

    def detener(self):
        self.activo = False
        if self.hilo and self.hilo is not threading.current_thread():
            self.hilo.join(timeout=3)

    def activar_traduccion_masiva(self):
        self.traduccion_masiva = True
        self.iniciar()
        conn = sqlite3.connect(self.db_path)
        pendientes = conn.execute(
            "SELECT COUNT(*) FROM word WHERE (significado_es IS NULL OR significado_es = '') AND significado_en != ''"
        ).fetchone()[0]
        conn.close()
        self.progreso.emit(0, pendientes)

    def desactivar_traduccion_masiva(self):
        self.traduccion_masiva = False

    def solicitar_traduccion_prioritaria(self, word_id, texto_ingles):
        if texto_ingles:
            self.iniciar()
            self.cola_prioridad.put((word_id, texto_ingles))

    def _traducir_texto(self, texto_en):
        conn = sqlite3.connect(self.db_path)
        cached = conn.execute(
            "SELECT texto_es FROM traduccion_cache WHERE texto_en = ?", (texto_en,)
        ).fetchone()
        conn.close()
        if cached:
            self._cache[texto_en] = cached[0]
            return cached[0]
        if texto_en in self._cache:
            return self._cache[texto_en]
        try:
            if self._argos_translator is None:
                import argostranslate.translate
                self._argos_translator = argostranslate.translate
            translated = self._argos_translator.translate(texto_en, "en", "es") or ""
            if translated:
                self._cache[texto_en] = translated
                return translated
        except Exception:
            self._argos_translator = False
        try:
            if self._translator is None:
                from deep_translator import GoogleTranslator
                self._translator = GoogleTranslator(source="en", target="es")
            translated = self._translator.translate(texto_en) or ""
            self._cache[texto_en] = translated
            return translated
        except Exception as exc:
            self.error.emit(f"No se pudo traducir: {exc}")
            return ""

    def _guardar(self, conn, word_id, traduccion, fuente):
        if not traduccion:
            return False
        conn.execute(
            "UPDATE word SET significado_es = ?, fuente_es = ? WHERE id = ?",
            (traduccion, fuente, word_id),
        )
        texto_en = conn.execute("SELECT significado_en FROM word WHERE id = ?", (word_id,)).fetchone()
        if texto_en and texto_en[0]:
            conn.execute(
                "INSERT OR REPLACE INTO traduccion_cache (texto_en, texto_es, fuente) VALUES (?, ?, ?)",
                (texto_en[0], traduccion, fuente),
            )
        conn.commit()
        self.traduccion_actualizada.emit(word_id, traduccion)
        return True

    def _worker(self):
        conn = sqlite3.connect(self.db_path)
        completadas = 0
        total = 0
        while self.activo:
            try:
                word_id, texto_ingles = self.cola_prioridad.get_nowait()
                traduccion = self._traducir_texto(texto_ingles)
                self._guardar(conn, word_id, traduccion, "traduccion_auto")
                continue
            except queue.Empty:
                pass

            if not self.traduccion_masiva:
                time.sleep(0.25)
                continue

            pendiente = conn.execute(
                """
                SELECT id, significado_en FROM word
                WHERE (significado_es IS NULL OR significado_es = '')
                  AND significado_en != ''
                LIMIT 1
                """
            ).fetchone()
            if not pendiente:
                self.traduccion_masiva = False
                continue
            if total == 0:
                total = conn.execute(
                    "SELECT COUNT(*) FROM word WHERE (significado_es IS NULL OR significado_es = '') AND significado_en != ''"
                ).fetchone()[0]
            traduccion = self._traducir_texto(pendiente[1])
            if self._guardar(conn, pendiente[0], traduccion, "traduccion_auto"):
                completadas += 1
                self.progreso.emit(completadas, total)
            else:
                time.sleep(1)
        conn.close()

"""Re-traducción de precisión con DeepL (API Free/Pro, opcional).

Solo debe usarse para re-traducciones manuales bajo demanda o para el lote
prioritario de expresiones de frecuencia alta (JLPT N5/N4). Controla la cuota
mensual de caracteres guardando el consumo por mes en ``deepl_uso``.

La librería ``deepl`` se importa de forma diferida; para las pruebas se puede
inyectar ``traducir_fn`` (``texto -> texto``).
"""

from __future__ import annotations

import sqlite3
import time
from datetime import datetime
from typing import Callable, Optional

from app.services.traduccion_comun import guardar_traduccion

LIMITE_MENSUAL_DEFAULT = 500_000
LIMITE_MENSUAL_PRO = 1_000_000

TraducirFn = Callable[[str], str]


class ErrorCuotaDeepL(Exception):
    """La cuota mensual de DeepL se ha agotado."""


class ErrorDeepL(Exception):
    """Fallo de red, autorización o servidor al consultar DeepL."""


class TraductorDeepL:
    """Traduce un texto EN→ES con DeepL controlando la cuota mensual."""

    def __init__(
        self,
        conn: sqlite3.Connection,
        traducir_fn: TraducirFn | None = None,
        clave: str | None = None,
        limite_mensual: int = LIMITE_MENSUAL_DEFAULT,
        reintentos: int = 3,
    ) -> None:
        self.conn = conn
        self._traducir_fn = traducir_fn
        self.clave = clave
        self.limite_mensual = limite_mensual
        self.reintentos = max(1, reintentos)
        self.ultimo_error = ""
        self._cliente = None
        self._ultimo_texto_ = ""

    # ── Cuota ────────────────────────────────────────────────────────────
    def mes_actual(self) -> str:
        return datetime.now().strftime("%Y-%m")

    def caracteres_usados(self, mes: str | None = None) -> int:
        fila = self.conn.execute(
            "SELECT caracteres FROM deepl_uso WHERE fecha = ?",
            (mes or self.mes_actual(),),
        ).fetchone()
        return int(fila[0]) if fila else 0

    def caracteres_restantes(self) -> int:
        return max(0, self.limite_mensual - self.caracteres_usados())

    def _registrar_consumo(self, caracteres: int) -> None:
        self.conn.execute(
            """
            INSERT INTO deepl_uso (fecha, caracteres) VALUES (?, ?)
            ON CONFLICT(fecha) DO UPDATE
                SET caracteres = caracteres + excluded.caracteres
            """,
            (self.mes_actual(), caracteres),
        )

    # ── Cliente ──────────────────────────────────────────────────────────
    def _obtener_clave(self) -> str:
        return self.clave or _clave_entorno() or _clave_ajustes()

    def disponible(self) -> bool:
        """True si hay un traductor inyectado o si la librería ``deepl`` está disponible y hay clave API."""
        if self._traducir_fn is not None:
            return True
        try:
            import deepl  # noqa: F401
            return bool(self._obtener_clave())
        except Exception:
            return False

    def obtener_uso_real(self) -> dict:
        """Obtiene el uso real de caracteres desde la API de DeepL."""
        try:
            import deepl
            clave = self._obtener_clave()
            if not clave:
                return {"count": 0, "limit": self.limite_mensual, "remaining": self.limite_mensual}
            cliente = deepl.Translator(self._obtener_clave())
            usage = cliente.get_usage()
            return {
                "count": usage.character.count,
                "limit": usage.character.limit,
                "remaining": usage.character.limit - usage.character.count
            }
        except Exception:
            return {"count": 0, "limit": self.limite_mensual, "remaining": self.limite_mensual}

    def disponible(self) -> bool:
        """True si hay un traductor inyectado o si la librería ``deepl`` está."""
        if self._traducir_fn is not None:
            return True
        try:
            import deepl  # noqa: F401

            return bool(self._obtener_clave())
        except Exception:
            return False

    def obtener_uso_real(self) -> dict:
        """Obtiene el uso real de caracteres desde la API de DeepL."""
        try:
            import deepl
            clave = self._obtener_clave()
            if not clave:
                return {"count": 0, "limit": self.limite_mensual, "remaining": self.limite_mensual}
            cliente = deepl.Translator(self._obtener_clave())
            usage = cliente.get_usage()
            return {
                "count": usage.character.count,
                "limit": usage.character.limit,
                "remaining": usage.character.limit - usage.character.count
            }
        except Exception:
            return {"count": 0, "limit": self.limite_mensual, "remaining": self.limite_mensual}

    def _obtener_cliente(self):
        if self._cliente is not None:
            return self._cliente
        import deepl

        clave = self._obtener_clave()
        if not clave:
            raise ErrorDeepL("Falta la clave de API de DeepL. Configúrala en Ajustes o variable DEEPL_AUTH_KEY.")
        self._cliente = deepl.Translator(clave)
        return self._cliente

    def _traducir(self, texto: str) -> str:
        if self._traducir_fn is not None:
            return str(self._traducir_fn(texto))

        import deepl

        ultimo: Exception | None = None
        for intento in range(self.reintentos):
            try:
                cliente = self._obtener_cliente()
                resultado = cliente.translate_text(
                    texto, source_lang="EN", target_lang="ES"
                )
                return getattr(resultado, "text", "") or ""
            except deepl.QuotaExceededException as exc:
                raise ErrorCuotaDeepL(str(exc)) from exc
            except deepl.AuthorizationException as exc:
                raise ErrorDeepL(str(exc)) from exc
            except Exception as exc:
                ultimo = exc
                if intento < self.reintentos - 1:
                    time.sleep(2**intento)
        raise ErrorDeepL(f"No se pudo traducir con DeepL: {ultimo}")

    # ── API pública ──────────────────────────────────────────────────────
    def retraducir_palabra(self, word_id: int) -> bool:
        """Re-traduce una palabra desde su glosa inglesa. False si no procede."""
        self.ultimo_error = ""
        fila = self.conn.execute(
            "SELECT significado_en FROM word WHERE id = ?", (word_id,)
        ).fetchone()
        if fila is None or not fila[0]:
            self.ultimo_error = "La palabra no tiene glosa en inglés para traducir."
            return False
        texto = str(fila[0])

        if len(texto) > self.caracteres_restantes():
            self.ultimo_error = (
                "Cuota de DeepL agotada este mes "
                f"({self.caracteres_usados()}/{self.limite_mensual} caracteres)."
            )
            return False

        try:
            traduccion = self._traducir(texto)
        except ErrorCuotaDeepL:
            self.ultimo_error = "DeepL informó que la cuota se agotó."
            return False
        except ErrorDeepL as exc:
            self.ultimo_error = str(exc)
            return False

        if not traduccion:
            self.ultimo_error = "DeepL devolvió una traducción vacía."
            return False

        self._registrar_consumo(len(texto))
        guardado = guardar_traduccion(self.conn, word_id, traduccion, "deepl")
        self.conn.commit()
        self.ultimo_texto_ = traduccion
        return guardado

    def ultimo_texto(self) -> str:
        """Traducción devuelta en la última llamada (para emitir la señal)."""
        return getattr(self, "ultimo_texto_", "") or ""

    def retraducir_lote_prioritario(self, limite: int = 50) -> int:
        """Re-traduce expresiones N5/N4, el lote de mayor prioridad."""
        filas = self.conn.execute(
            """
            SELECT id FROM word
            WHERE jlpt IN (5, 4)
              AND tipo LIKE '%exp%'
              AND significado_en IS NOT NULL AND significado_en != ''
              AND COALESCE(revisada, 0) = 0
              AND (fuente_es IS NULL OR fuente_es != 'manual')
            ORDER BY id
            LIMIT ?
            """,
            (limite,),
        ).fetchall()
        total = 0
        for (word_id,) in filas:
            if self.caracteres_restantes() <= 0:
                self.ultimo_error = "Cuota de DeepL agotada este mes."
                break
            if self.retraducir_palabra(word_id):
                total += 1
        return total


def _clave_entorno() -> str:
    import os

    return (
        os.environ.get("DEEPL_AUTH_KEY")
        or os.environ.get("DEEPL_API_KEY")
        or ""
    )


def _clave_ajustes() -> str:
    try:
        from app.ajustes import leer_ajuste
        return leer_ajuste("deepl_api_key", "") or ""
    except Exception:
        return ""

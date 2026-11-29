"""Traducción base rápida inglés → español con MarianMT (offline, opcional).

Usa ``transformers`` y ``torch`` de forma diferida: si no están instalados, el
servicio queda inactivo y avisa, sin impedir que la aplicación arranque. Para
las pruebas se puede inyectar ``traducir_fn`` y evitar así cualquier modelo.
"""

from __future__ import annotations

import sqlite3
from typing import Callable, Sequence

from app.services.traduccion_comun import guardar_traduccion

Callback = Callable[[int, int], None]
CallbackError = Callable[[str], None]
TraducirFn = Callable[[Sequence[str]], Sequence[str]]

# Una sola definición de «pendiente» para el contador de la UI y el pipeline.
SQL_PENDIENTES = """
    SELECT id, significado_en FROM word
    WHERE (significado_es IS NULL OR significado_es = '')
      AND significado_en IS NOT NULL AND significado_en != ''
      AND COALESCE(revisada, 0) = 0
"""


def contar_pendientes(conn: sqlite3.Connection) -> int:
    """Número de glosas inglesas todavía sin español aptas para MarianMT."""
    fila = conn.execute(
        "SELECT COUNT(*) FROM (" + SQL_PENDIENTES + ")"
    ).fetchone()
    return int(fila[0]) if fila else 0


class TraductorMarian:
    """Traduce ``significado_en`` pendiente hacia ``significado_es`` en lotes."""

    NOMBRE_MODELO = "Helsinki-NLP/opus-mt-en-es"

    def __init__(
        self,
        conn: sqlite3.Connection,
        traducir_fn: TraducirFn | None = None,
        tamano_lote: int = 64,
    ) -> None:
        self.conn = conn
        self.tamano_lote = tamano_lote
        self._traducir_fn = traducir_fn
        self._modelo = None
        self._tokenizer = None
        self._disponible: bool | None = None
        self.cancelado = False
        self.callback_progreso: Callback | None = None
        self.callback_error: CallbackError | None = None

    # ── Disponibilidad y carga del modelo ────────────────────────────────
    def disponible(self) -> bool:
        """True si hay un traductor inyectado o si transformers/torch están."""
        if self._traducir_fn is not None:
            return True
        if self._disponible is not None:
            return self._disponible
        import importlib.util

        self._disponible = (
            importlib.util.find_spec("transformers") is not None
            and importlib.util.find_spec("torch") is not None
        )
        return self._disponible

    def _ruta_modelo(self) -> str:
        """Usa la copia local preparada en el primer arranque, si existe."""
        try:
            from app.services.modelos_offline import ruta_local_modelo

            return ruta_local_modelo() or self.NOMBRE_MODELO
        except Exception:
            return self.NOMBRE_MODELO

    def _cargar_modelo(self) -> None:
        if self._modelo is not None:
            return
        from transformers import MarianMTModel, MarianTokenizer

        modelo = self._ruta_modelo()
        self._tokenizer = MarianTokenizer.from_pretrained(modelo)
        self._modelo = MarianMTModel.from_pretrained(modelo)
        try:
            import torch

            if torch.cuda.is_available():
                self._modelo.to("cuda")
        except Exception:
            pass

    def _traducir_lote(self, textos: Sequence[str]) -> list[str]:
        """Traduce una lista de textos. Usa el modelo local o el inyectado."""
        if self._traducir_fn is not None:
            return list(self._traducir_fn(list(textos)))
        self._cargar_modelo()
        import torch

        entradas = self._tokenizer(
            list(textos), return_tensors="pt", padding=True, truncation=True,
            max_length=512,
        )
        dispositivo = "cpu"
        try:
            if next(self._modelo.parameters()).is_cuda:
                dispositivo = "cuda"
        except StopIteration:
            pass
        entradas = {clave: valor.to(dispositivo) for clave, valor in entradas.items()}
        with torch.no_grad():
            generados = self._modelo.generate(**entradas)
        return self._tokenizer.batch_decode(generados, skip_special_tokens=True)

    # ── Selección y caché ────────────────────────────────────────────────
    def _pendientes(self, limite: int):
        return self.conn.execute(
            SQL_PENDIENTES + " ORDER BY id LIMIT ?",
            (limite,),
        ).fetchall()

    def _traducir_con_cache(self, textos: list[str]) -> list[str]:
        """Rellena desde ``traduccion_cache`` y solo traduce lo que falte."""
        resultados: list[str] = []
        faltantes: list[str] = []
        vistos: set[str] = set()
        for texto in textos:
            fila = self.conn.execute(
                "SELECT texto_es FROM traduccion_cache WHERE texto_en = ?", (texto,)
            ).fetchone()
            if fila and fila[0]:
                resultados.append(fila[0])
            else:
                resultados.append("")
                if texto not in vistos:
                    vistos.add(texto)
                    faltantes.append(texto)
        if not faltantes:
            return resultados
        try:
            traducidos = list(self._traducir_lote(faltantes) or [])
        except Exception as exc:
            self._emitir_error(f"No se pudo traducir con MarianMT: {exc}")
            return resultados
        mapa = dict(zip(faltantes, traducidos))
        for indice, texto in enumerate(textos):
            if not resultados[indice]:
                resultados[indice] = mapa.get(texto, "") or ""
        for texto in faltantes:
            valor = mapa.get(texto, "") or ""
            if valor:
                self.conn.execute(
                    "INSERT OR REPLACE INTO traduccion_cache "
                    "(texto_en, texto_es, fuente) VALUES (?, ?, ?)",
                    (texto, valor, "marianmt"),
                )
        return resultados

    # ── API pública ──────────────────────────────────────────────────────
    def traducir_pendientes(
        self, limite: int = 0, tamano_lote: int | None = None
    ) -> int:
        """Traduce las glosas inglesas pendientes y devuelve cuántas guardó.

        ``limite=0`` (por defecto) significa sin límite.
        """
        if not self.disponible():
            self._emitir_error(
                "MarianMT no está instalado (faltan transformers/torch)."
            )
            return 0
        lote = max(1, tamano_lote or self.tamano_lote)
        # limite=0 -> sin límite (pasar -1 a SQLite para no limitar)
        filas = self._pendientes(limite if limite > 0 else -1)
        total = len(filas)
        if total == 0:
            return 0

        actualizadas = 0
        self._emitir_progreso(0, total)
        for inicio in range(0, total, lote):
            if self.cancelado:
                break
            grupo = filas[inicio : inicio + lote]
            traducciones = self._traducir_con_cache([fila[1] for fila in grupo])
            for (word_id, _), traduccion in zip(grupo, traducciones):
                if traduccion and guardar_traduccion(
                    self.conn, word_id, traduccion, "marianmt"
                ):
                    actualizadas += 1
            self.conn.commit()
            self._emitir_progreso(min(inicio + lote, total), total)
        return actualizadas

    # ── Avisos ───────────────────────────────────────────────────────────
    def _emitir_progreso(self, hecho: int, total: int) -> None:
        if self.callback_progreso:
            self.callback_progreso(hecho, total)

    def _emitir_error(self, mensaje: str) -> None:
        if self.callback_error:
            self.callback_error(mensaje)

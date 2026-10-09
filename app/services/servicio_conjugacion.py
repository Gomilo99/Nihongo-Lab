"""Fachada de conjugaciones: une el motor determinista, la caché SQLite y
el respaldo con Ollama.

Es el único punto de entrada que debería usar la interfaz. Mantiene el orden
de capas del proyecto: la interfaz no hace SQL ni llamadas de red.
"""

from __future__ import annotations

import sqlite3
from typing import Optional

from app.data.repositorio_conjugaciones import (
    cargar_conjugaciones,
    guardar_conjugaciones,
)
from app.services.conjugaciones import ConjugadorVerbal
from app.services.conjugador_ollama import (
    ConjugadorOllama,
    conjugar_con_reintentos,
)


class ServicioConjugacionVerbal:
    """Coordina generación, caché y enriquecimiento por IA."""

    def __init__(
        self,
        motor: Optional[ConjugadorVerbal] = None,
        ollama: Optional[ConjugadorOllama] = None,
    ) -> None:
        self.motor = motor or ConjugadorVerbal()
        self.ollama = ollama or ConjugadorOllama()

    def obtener(
        self,
        conn: sqlite3.Connection,
        word_id: Optional[int],
        verbo: str,
        lectura: Optional[str] = None,
        significado: Optional[str] = None,
        tipo: Optional[str] = None,
        refrescar: bool = False,
        usar_ollama: bool = False,
    ) -> dict:
        """Devuelve las conjugaciones, usando la caché salvo `refrescar`."""
        if not refrescar and word_id is not None:
            guardado = cargar_conjugaciones(conn, word_id)
            if guardado and guardado.get("conjugaciones"):
                return guardado

        resultado = self.motor.conjugar(verbo, lectura, tipo, significado)
        datos = resultado.como_diccionario()

        if usar_ollama and (resultado.requiere_ia or not resultado.conjugaciones):
            mejorado = conjugar_con_reintentos(
                self.ollama, verbo, lectura, significado
            )
            if mejorado:
                datos = mejorado

        if word_id is not None:
            guardar_conjugaciones(conn, word_id, datos)
        return datos

    def enriquecer_con_ollama(
        self,
        conn: sqlite3.Connection,
        word_id: Optional[int],
        verbo: str,
        lectura: Optional[str] = None,
        significado: Optional[str] = None,
    ) -> Optional[dict]:
        """Fuerza el uso de Ollama y guarda el resultado si lo consigue."""
        datos = conjugar_con_reintentos(self.ollama, verbo, lectura, significado)
        if not datos:
            return None
        if word_id is not None:
            guardar_conjugaciones(conn, word_id, datos)
        return datos

    def disponible_ollama(self) -> bool:
        return self.ollama.disponible()

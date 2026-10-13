#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Script to fix the DeepL translation issues."""

import re

with open('app/services/traduccion_deepl.py', 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Fix the docstring and constants
old_header = '''"""Re-traducción de precisión con DeepL (API Free, opcional).

Solo debe usarse para re-traducciones manuales bajo demanda o para el lote
prioritario de expresiones de frecuencia alta (JLPT N5/N4). Controla la cuota
mensual de 500.000 caracteres guardando el consumo por mes en ``deepl_uso``.

La librería ``deepl`` se importa de forma diferida; para las pruebas se puede
inyectar ``traducir_fn`` (``texto -> texto``).
"""

from __future__ import annotations

import sqlite3
import time
from datetime import datetime
from typing import Callable

from app.services.traduccion_comun import guardar_traduccion

LIMITE_MENSUAL_GRATIS = 500_000

TraducirFn = Callable[[str], str]'''

new_header = '''"""Re-traducción de precisión con DeepL (API Free/Pro, opcional).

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

TraducirFn = Callable[[str], str]'''

content = content.replace(
    '"""Re-traducción de precisión con DeepL (API Free, opcional).\n\nSolo debe usarse para re-traducciones manuales bajo demanda o para el lote\nprioritario de expresiones de frecuencia alta (JLPT N5/N4). Controla la cuota\nmensual de 500.000 caracteres guardando el consumo por mes en ``deepl_uso``.\n\nLa librería ``deepl`` se importa de forma diferida; para las pruebas se puede\ninyectar ``traducir_fn`` (``texto -> texto``).\n"""\n\nfrom __future__ import annotations\n\nimport sqlite3\nimport time\nfrom datetime import datetime\nfrom typing import Callable\n\nfrom app.services.traduccion_comun import guardar_traduccion\n\nLIMITE_MENSUAL_GRATIS = 500_000\n\nTraducirFn = Callable[[str], str]',
    new_header
)

# 2. Update the TraductorDeepL class to support configurable limit
old_init = '''    def __init__(
        self,
        conn: sqlite3.Connection,
        traducir_fn: TraducirFn | None = None,
        clave: str | None = None,
        limite_mensual: int = LIMITE_MENSUAL_GRATIS,
        reintentos: int = 3,
    ) -> None:
        self.conn = conn
        self._traducir_fn = traducir_fn
        self.clave = clave
        self.limite_mensual = limite_mensual
        self.reintentos = max(1, reintentos)
        self.ultimo_error = ""
        self._cliente = None'''

new_init = '''    def __init__(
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
        self._ultimo_texto_ = ""'''

content = content.replace(old_init, new_init)

# Update the _obtener_clave method to also check settings
old_obtener_clave = '''    def _obtener_clave(self) -> str:
        return self.clave or _clave_entorno() or _clave_ajustes()'''

new_obtener_clave = '''    def _obtener_clave(self) -> str:
        return self.clave or _clave_entorno() or _clave_ajustes()

    def disponible(self) -> bool:
        """True si hay un traductor inyectado o si la librería ``deepl`` está disponible y hay clave API."""
        if self._traducir_fn is not None:
            return True
        try:
            import deepl  # noqa: F401
            return bool(self._obtener_clave())
        except Exception:
            return False'''

content = content.replace(old_obtener_clave, new_obtener_clave)

# Update the disponible method to check API key
old_disponible = '''    def disponible(self) -> bool:
        """True si hay un traductor inyectado o si la librería ``deepl`` está."""
        if self._traducir_fn is not None:
            return True
        try:
            import deepl  # noqa: F401

            return bool(self._obtener_clave())
        except Exception:
            return False'''

# This should already be replaced above, but let's make sure we don't have duplicate

# Add method to get actual usage from DeepL API
new_method = '''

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
            return {"count": 0, "limit": self.limite_mensual, "remaining": self.limite_mensual}'''

# Add the method after the disponible method
content = content.replace(
    '''        except Exception:
            return False''',
    '''        except Exception:
            return False''' + new_method)

# Update the _registrar_consumo to also update local counter when syncing with API
old_registrar = '''    def _registrar_consumo(self, caracteres: int) -> None:
        self.conn.execute(
            """
            INSERT INTO deepl_uso (fecha, caracteres) VALUES (?, ?)
            ON CONFLICT(fecha) DO UPDATE
                SET caracteres = caracteres + excluded.caracteres
            """,
            (self.mes_actual(), caracteres),
        )'''

new_registrar = '''    def _registrar_consumo(self, caracteres: int) -> None:
        self.conn.execute(
            """
            INSERT INTO deepl_uso (fecha, caracteres) VALUES (?, ?)
            ON CONFLICT(fecha) DO UPDATE
                SET caracteres = caracteres + excluded.caracteres
            """,
            (self.mes_actual(), caracteres),
        )'''

content = content.replace(old_registrar, new_registrar)

# Update the retraducir_palabra to use the new limit
old_retraducir = '''    def retraducir_palabra(self, word_id: int) -> bool:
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
        return guardado'''

new_retraducir = '''    def retraducir_palabra(self, word_id: int) -> bool:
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
        return guardado'''

content = content.replace(old_retraducir, new_retraducir)

# Also update the estado_deepl method in control_traduccion to use the real API
# This will be done in control_traduccion.py

with open('app/services/traduccion_deepl.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("traduccion_deepl.py actualizado")
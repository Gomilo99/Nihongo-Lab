"""Panel desplegable de conjugaciones para la ficha de palabra.

Diseño (acordeón + pestañas):

* Cabecera pulsable que muestra el grupo verbal y pliega/despliega el cuerpo.
* Pestañas de vista rápida: ``Básico`` (presente/pasado/て), ``Avanzado``
  (potencial/pasivo/causativo/condicional) y ``Cortesía`` (formal/informal).
* Casilla para resaltar visualmente la raíz y los sufijos conjugados.
* Botón de respaldo con IA (Ollama) cuando el motor determinista marca el
  verbo como irregular o dudoso. La llamada de red corre en un hilo aparte.

El acceso a datos se delega en ``ServicioConjugacionVerbal`` y en el
repositorio; este widget no ejecuta SQL directamente salvo la persistencia del
resultado de la IA, que hace mediante el repositorio.
"""

from __future__ import annotations

from html import escape

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.data.repositorio_conjugaciones import guardar_conjugaciones
from app.services.conjugador_ollama import (
    ConjugadorOllama,
    conjugar_con_reintentos,
)
from app.services.conjugaciones import es_verbo
from app.entorno import en_modo_cliente
from app.services.servicio_conjugacion import ServicioConjugacionVerbal
from app.ui.styles import active_palette

PESTANAS = (
    ("basico", "Básico"),
    ("avanzado", "Avanzado"),
    ("cortesia", "Cortesía"),
    ("todo", "Todo"),
)


class _HiloOllama(QThread):
    """Ejecuta la consulta de red a Ollama sin bloquear la interfaz."""

    completado = Signal(object, dict)
    fallido = Signal(object, str)

    def __init__(self, cliente: ConjugadorOllama, word_id, verbo, lectura, significado, parent=None):
        super().__init__(parent)
        self._cliente = cliente
        self._word_id = word_id
        self._verbo = verbo
        self._lectura = lectura
        self._significado = significado

    def run(self):  # pragma: no cover - requiere red
        if self.isInterruptionRequested():
            return
        try:
            datos = conjugar_con_reintentos(
                self._cliente, self._verbo, self._lectura, self._significado
            )
        except Exception as exc:  # noqa: BLE001 - nunca debe romper la UI
            if not self.isInterruptionRequested():
                self.fallido.emit(self._word_id, f"Error al consultar Ollama: {exc}")
            return
        if self.isInterruptionRequested():
            return
        if datos:
            self.completado.emit(self._word_id, datos)
        else:
            self.fallido.emit(
                self._word_id,
                self._cliente.ultimo_error
                or "Ollama no devolvió conjugaciones válidas.",
            )


class PanelConjugacion(QWidget):
    """Acordeón de conjugaciones con filtros y resaltado raíz/sufijo."""

    def __init__(self, db_conn, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
        self.servicio = ServicioConjugacionVerbal()
        self._datos: dict | None = None
        self._word_id: int | None = None
        self._pestana = "basico"
        self._cortesia = "todas"
        self._destacar = True
        self._hilo: _HiloOllama | None = None

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(8)

        self.cabecera = QPushButton("▸ Conjugaciones")
        self.cabecera.setCheckable(True)
        self.cabecera.setChecked(False)
        self.cabecera.setProperty("class", "ConjugationHeader")
        self.cabecera.toggled.connect(self._alternar)
        raiz.addWidget(self.cabecera)

        self.cuerpo = QWidget()
        cuerpo_layout = QVBoxLayout(self.cuerpo)
        cuerpo_layout.setContentsMargins(0, 0, 0, 0)
        cuerpo_layout.setSpacing(8)

        # Pestañas de vista rápida (control segmentado).
        self._pestanas: dict[str, QPushButton] = {}
        fila_pestanas = QHBoxLayout()
        fila_pestanas.setSpacing(4)
        for clave, texto in PESTANAS:
            boton = QPushButton(texto)
            boton.setCheckable(True)
            boton.setProperty("class", "ConjugationTab")
            boton.setChecked(clave == "basico")
            boton.clicked.connect(
                lambda _=False, c=clave: self._cambiar_pestana(c)
            )
            self._pestanas[clave] = boton
            fila_pestanas.addWidget(boton)
        fila_pestanas.addStretch()
        cuerpo_layout.addLayout(fila_pestanas)

        # Sub-filtro de cortesía (solo visible en la pestaña Cortesía).
        self.fila_cortesia = QHBoxLayout()
        self.fila_cortesia.setSpacing(4)
        self._botones_cortesia: dict[str, QPushButton] = {}
        for clave, texto in (("todas", "Todas"), ("formal", "Formal"),
                             ("informal", "Informal")):
            boton = QPushButton(texto)
            boton.setCheckable(True)
            boton.setProperty("class", "ConjugationSubTab")
            boton.setChecked(clave == "todas")
            boton.clicked.connect(
                lambda _=False, c=clave: self._cambiar_cortesia(c)
            )
            self._botones_cortesia[clave] = boton
            self.fila_cortesia.addWidget(boton)
        self.fila_cortesia.addStretch()
        contenedor_cortesia = QWidget()
        contenedor_cortesia.setLayout(self.fila_cortesia)
        contenedor_cortesia.setVisible(False)
        self.contenedor_cortesia = contenedor_cortesia
        cuerpo_layout.addWidget(contenedor_cortesia)

        opciones = QHBoxLayout()
        self.chk_destacar = QCheckBox("Resaltar raíz / sufijo")
        self.chk_destacar.setChecked(True)
        self.chk_destacar.toggled.connect(self._toggle_destacar)
        opciones.addWidget(self.chk_destacar)
        opciones.addStretch()
        self.btn_ollama = QPushButton("Generar con IA (Ollama)")
        self.btn_ollama.setProperty("class", "ActionBtn")
        self.btn_ollama.clicked.connect(self._consultar_ia)
        # La versión cliente no usa red: se oculta el respaldo con IA.
        if en_modo_cliente() or self.servicio.ollama is None:
            self.btn_ollama.setVisible(False)
        opciones.addWidget(self.btn_ollama)
        cuerpo_layout.addLayout(opciones)

        self.aviso = QLabel()
        self.aviso.setProperty("class", "Secondary")
        self.aviso.setWordWrap(True)
        cuerpo_layout.addWidget(self.aviso)

        self.lista = QVBoxLayout()
        self.lista.setSpacing(6)
        cuerpo_layout.addLayout(self.lista)

        self.cuerpo.setVisible(False)
        raiz.addWidget(self.cuerpo)
        self.setVisible(False)

    # ── API pública ───────────────────────────────────────────────────────────

    def mostrar_para(self, word_id, verbo, lectura=None, significado=None, tipo=None):
        """Carga y muestra las conjugaciones si la palabra es un verbo."""
        if not es_verbo(tipo):
            self.limpiar()
            return
        self._word_id = word_id
        self._datos = self.servicio.obtener(
            self.db_conn, word_id, verbo, lectura, significado, tipo
        )
        self.setVisible(True)
        self._actualizar_cabecera()
        self._render()

    def limpiar(self):
        self._datos = None
        self._word_id = None
        self.setVisible(False)
        while self.lista.count():
            item = self.lista.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def refrescar_tema(self):
        """Re-pinta con la paleta del tema activo (claro/oscuro/sistema)."""
        if self._datos:
            self._actualizar_cabecera()
            self._render()

    # ── Construcción de la vista ──────────────────────────────────────────────

    def _actualizar_cabecera(self):
        datos = self._datos or {}
        grupo = datos.get("grupo") or 0
        clase = datos.get("clase") or "desconocida"
        flecha = "▾" if self.cabecera.isChecked() else "▸"
        self.cabecera.setText(
            f"{flecha} Conjugaciones · Grupo {grupo} ({clase})"
        )
        nota = datos.get("nota")
        origen = datos.get("generado_por")
        texto = []
        if origen:
            texto.append(f"Origen: {origen}")
        if nota:
            texto.append(nota)
        self.aviso.setText(" · ".join(texto))

    def _formas_filtradas(self):
        datos = self._datos or {}
        formas = datos.get("conjugaciones", [])
        if self._pestana == "basico":
            return [f for f in formas if f.get("categoria") == "basico"]
        if self._pestana == "avanzado":
            return [f for f in formas if f.get("categoria") == "avanzado"]
        if self._pestana == "cortesia":
            if self._cortesia == "todas":
                return formas
            return [f for f in formas if f.get("nivel") == self._cortesia]
        return formas

    def _render(self):
        while self.lista.count():
            item = self.lista.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        formas = self._formas_filtradas()
        if not formas:
            vacio = QLabel("No hay formas para este filtro.")
            vacio.setProperty("class", "Secondary")
            self.lista.addWidget(vacio)
            return
        for forma in formas:
            self.lista.addWidget(self._crear_fila(forma))

    def _crear_fila(self, forma: dict) -> QFrame:
        palette = active_palette()
        fila = QFrame()
        fila.setProperty("class", "ConjugationRow")
        layout = QHBoxLayout(fila)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(12)

        etiqueta = QLabel(forma.get("etiqueta") or forma.get("clave") or "")
        etiqueta.setProperty("class", "Secondary")
        etiqueta.setFixedWidth(170)
        etiqueta.setWordWrap(True)
        layout.addWidget(etiqueta)

        forma_label = QLabel(self._html_forma(forma, palette))
        forma_label.setTextFormat(Qt.RichText)
        forma_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        forma_label.setMinimumWidth(180)
        layout.addWidget(forma_label)

        lectura = QLabel(
            f"{forma.get('lectura') or '—'}  ·  {forma.get('romaji') or '—'}"
        )
        lectura.setProperty("class", "Secondary")
        lectura.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(lectura)

        espanol = QLabel(forma.get("espanol") or "")
        espanol.setProperty("class", "ConjugationSense")
        espanol.setWordWrap(True)
        espanol.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(espanol, 1)
        return fila

    def _html_forma(self, forma: dict, palette: dict) -> str:
        escritura = forma.get("escritura") or ""
        if not self._destacar:
            return escape(escritura)
        raiz = forma.get("raiz") or ""
        sufijo = forma.get("sufijo") or ""
        if not sufijo or (raiz + sufijo != escritura):
            return escape(escritura)
        color_raiz = palette.get("text_main", "#2B2B2B")
        color_sufijo = palette.get("accent", "#E03C31")
        return (
            f'<span style="color:{color_raiz}">{escape(raiz)}</span>'
            f'<span style="color:{color_sufijo}; font-weight:bold">'
            f'{escape(sufijo)}</span>'
        )

    # ── Interacción ───────────────────────────────────────────────────────────

    def _alternar(self, activo: bool):
        self.cuerpo.setVisible(activo)
        self._actualizar_cabecera()

    def _cambiar_pestana(self, clave: str):
        self._pestana = clave
        for k, boton in self._pestanas.items():
            boton.setChecked(k == clave)
        self.contenedor_cortesia.setVisible(clave == "cortesia")
        self._render()

    def _cambiar_cortesia(self, clave: str):
        self._cortesia = clave
        for k, boton in self._botones_cortesia.items():
            boton.setChecked(k == clave)
        self._render()

    def _toggle_destacar(self, activo: bool):
        self._destacar = activo
        self._render()

    def _consultar_ia(self):
        if self._datos is None or self._hilo is not None or self.servicio.ollama is None:
            return
        self.btn_ollama.setEnabled(False)
        self.aviso.setText(
            f"Consultando a Ollama ({self.servicio.ollama.modelo})…"
        )
        self._hilo = _HiloOllama(
            self.servicio.ollama,
            self._word_id,
            self._datos.get("verbo"),
            self._datos.get("lectura"),
            None,
            parent=self,
        )
        self._hilo.completado.connect(self._ia_completada)
        self._hilo.fallido.connect(self._ia_fallida)
        self._hilo.finished.connect(self._ia_finalizada)
        self._hilo.start()

    def _ia_completada(self, word_id, datos: dict):
        if word_id is not None:
            guardar_conjugaciones(self.db_conn, word_id, datos)
        if self._word_id == word_id:
            self._datos = datos
            self._actualizar_cabecera()
            self._render()

    def _ia_fallida(self, word_id, mensaje: str):
        if self._word_id == word_id:
            self.aviso.setText(mensaje)

    def _ia_finalizada(self):
        self.btn_ollama.setEnabled(True)
        if self._hilo is not None:
            self._hilo.deleteLater()
            self._hilo = None

    def detener_tareas(self):
        """Espera brevemente a que termine el hilo de Ollama antes de cerrar."""
        if self._hilo is not None and self._hilo.isRunning():
            self._hilo.requestInterruption()
            self._hilo.wait(2500)

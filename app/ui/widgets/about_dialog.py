"""Diálogo «Acerca de Nihongo Lab».

Reúne en un solo lugar la autoría, las licencias de los datos y las fuentes, el
detalle de los servicios de IA, las condiciones de privacidad y los avisos de
terceros. También genera un diagnóstico textual que el usuario puede copiar al
reportar un error (nunca incluye la clave API de DeepL).
"""

from __future__ import annotations

import platform

from PySide6 import QtCore
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
)

from app import version
from app.ajustes import leer_ajuste
from app.data.db import get_db_path
from app.entorno import directorio_datos, ruta_avisos, ruta_logo
from app.services import modelos_offline
from app.services.traduccion_comun import PRIORIDAD_FUENTES
from app.services.traduccion_marian import contar_pendientes


def _numero(valor: int) -> str:
    return f"{valor:,}".replace(",", ".")


def _documento(cuerpo: str) -> str:
    """Envolve el HTML de una pestaña con estilo usable en cualquier tema."""
    return (
        '<div style="line-height:150%;">\n'
        f"{cuerpo}\n"
        "</div>"
    )


class AboutDialog(QDialog):
    """Créditos completos, licencias, privacidad y diagnóstico de la build."""

    def __init__(self, db_conn, control_traduccion=None, parent=None):
        super().__init__(parent)
        self.db_conn = db_conn
        self.control = control_traduccion
        self.setWindowTitle(f"Acerca de {version.NOMBRE}")
        self.setMinimumSize(560, 460)
        self.resize(700, 580)
        self.setModal(True)
        self._construir()

    # ── Interfaz ──────────────────────────────────────────────────────────
    def _construir(self) -> None:
        layout = QVBoxLayout(self)

        cabecera = QHBoxLayout()
        self.logo = QLabel()
        self.logo.setAlignment(Qt.AlignCenter)
        pixmap = QPixmap(str(ruta_logo()))
        if not pixmap.isNull():
            self.logo.setPixmap(
                pixmap.scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
        cabecera.addWidget(self.logo)

        titulo = QLabel(f"<h2>{version.NOMBRE}</h2>")
        self.lbl_version = QLabel(version.etiqueta_version())
        self.lbl_version.setProperty("class", "Secondary")
        datos = QVBoxLayout()
        datos.addWidget(titulo)
        datos.addWidget(self.lbl_version)
        cabecera.addLayout(datos)
        cabecera.addStretch()
        layout.addLayout(cabecera)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._visor(self._html_resumen()), "Resumen")
        self.tabs.addTab(self._visor(self._html_fuentes()), "Datos y licencias")
        self.tabs.addTab(self._visor(self._html_ia()), "Traducción e IA")
        self.tabs.addTab(self._visor(self._html_privacidad()), "Privacidad")
        self.tabs.addTab(self._visor(self._html_avisos()), "Avisos")
        layout.addWidget(self.tabs, stretch=1)

        botones = QHBoxLayout()
        self.btn_diagnostico = QPushButton("Copiar diagnóstico")
        self.btn_diagnostico.clicked.connect(self.copiar_diagnostico)
        botones.addWidget(self.btn_diagnostico)
        botones.addStretch()
        self.btn_cerrar = QPushButton("Cerrar")
        self.btn_cerrar.clicked.connect(self.accept)
        botones.addWidget(self.btn_cerrar)
        layout.addLayout(botones)

    @staticmethod
    def _visor(html: str) -> QTextBrowser:
        visor = QTextBrowser()
        visor.setOpenExternalLinks(True)
        visor.setHtml(_documento(html))
        return visor

    # ── Contenido ─────────────────────────────────────────────────────────
    def _html_resumen(self) -> str:
        info = version.build_info()
        commit = str(info.get("commit", ""))[:12] or "no disponible (ejecución desde fuentes)"
        return f"""
        <p><b>Hecho por {version.AUTOR}</b> con ayuda de IA. Algunas traducciones
        pueden tener errores: revisa siempre el significado en español antes de
        darlo por bueno.</p>
        <p>Licencia del código: <b>{version.LICENCIA}</b>
        (<a href="{version.REPOSITORIO}/blob/main/LICENSE">ver LICENSE</a>).
        Logotipo: {version.AUTOR}.</p>
        <h3>Estado de los datos</h3>
        <ul>
          <li>Palabras: {_numero(self._contar('word'))}</li>
          <li>Kanji: {_numero(self._contar('kanji'))}</li>
          <li>Frases: {_numero(self._contar('oracion'))}</li>
          <li>Glosas inglesas pendientes de español:
              {_numero(self._pendientes())}</li>
          <li>Commit de la build: {commit}</li>
        </ul>
        <h3>Enlaces</h3>
        <ul>
          <li><a href="{version.REPOSITORIO}">Repositorio y código fuente</a></li>
          <li><a href="{version.ISSUES}">Reportar un error o una traducción</a></li>
          <li><a href="{version.DOCUMENTACION}">Documentación y guía de desarrollo</a></li>
        </ul>
        """

    def _html_fuentes(self) -> str:
        return """
        <h3>Diccionario y kanji</h3>
        <ul>
          <li><b>JMdict</b> y <b>KANJIDIC2</b> — Electronic Dictionaries Research
              Group (EDRDG), Creative Commons BY-SA 3.0.</li>
          <li><b>JmdictFurigana</b> — desglose de lectura, derivado de JMdict,
              Creative Commons BY-SA.</li>
          <li><b>Wikcionario</b> (volcado offline de kaikki.org/wiktextract) —
              Creative Commons BY-SA 3.0; origen de las definiciones en español
              de la ingesta local.</li>
          <li><b>Tatoeba</b> — frases con licencia CC BY 2.0 FR.</li>
          <li><b>KanjiVG</b> — trazos de kanji, Creative Commons BY-SA 3.0.</li>
          <li><b>Listas JLPT</b> de las carpetas <code>data/jlpt/N?.csv</code>:
              listas comunitarias curadas para el proyecto; <b>no son oficiales</b>.
              JMdict no clasifica por nivel y los niveles nunca se inventan.</li>
        </ul>
        <h3>Tipografía</h3>
        <p>Klee One, Yuji Syuku, Noto Sans JP y Noto Serif JP, bajo SIL Open Font
        License 1.1. Se usan si están instaladas en el sistema; no se empaquetan.</p>
        <p>La relación completa de bibliotecas, modelos y licencias está en la
        pestaña <b>Avisos</b>.</p>
        """

    def _html_ia(self) -> str:
        modelo = modelos_offline.modelo_por_id(modelos_offline.ID_MARIAN) or {}
        revision = str(modelo.get("revision", modelos_offline.REVISION_MARIAN))[:12]
        licencia_modelo = modelo.get("licencia", "apache-2.0")
        if version.perfil() == "cliente":
            estado_modelo = "no incluido en la versión cliente"
        elif modelos_offline.esta_listo(modelo):
            estado_modelo = "descargado y listo"
        else:
            estado_modelo = "pendiente de descarga (build completa)"
        prioridades = "".join(
            f"<li><code>{fuente}</code>: {prioridad}</li>"
            for fuente, prioridad in sorted(
                PRIORIDAD_FUENTES.items(), key=lambda item: -item[1]
            )
        )
        return f"""
        <h3>Motores</h3>
        <ul>
          <li><b>MarianMT</b> — <code>Helsinki-NLP/opus-mt-en-es</code>,
              revisión <code>{revision}</code>, licencia {licencia_modelo}.
              Traduce las glosas inglés → español sin conexión una vez descargado.
              Estado: {estado_modelo}.</li>
          <li><b>Ollama</b> + <code>qwen2.5:7b</code> — refinado local opcional
              (Ollama MIT, Qwen Apache-2.0). El modelo no se distribuye con la app.</li>
          <li><b>DeepL</b> — re-traducción bajo demanda con la clave del usuario,
              sujeta a los términos y la cuota de DeepL.</li>
        </ul>
        <h3>Fiabilidad de las traducciones</h3>
        <p>El campo <code>fuente_es</code> indica el origen de cada traducción.
        Cuanto mayor el número, más autoridad; las traducciones <b>manuales</b>
        y las entradas <b>revisadas</b> nunca se sobrescriben:</p>
        <ul>{prioridades}</ul>
        <p><b>Aviso:</b> las traducciones automáticas y los refinados con IA
        pueden contener errores. Verifica el significado antes de usarlo.</p>
        """

    def _html_privacidad(self) -> str:
        if version.perfil() == "cliente":
            conexiones = (
                "<li><b>Ninguna.</b> Esta build no incluye servicios de red: no "
                "descarga modelos, no consulta DeepL ni contacta con Ollama.</li>"
            )
        else:
            conexiones = """
              <li><b>Hugging Face</b>, solo la primera vez, para descargar el
                  modelo MarianMT (o se incluye en la build si se compiló con
                  <code>--incluir-modelos</code>).</li>
              <li><b>Ollama</b> en <code>localhost</code>, solo si pulsas los
                  botones de refinado.</li>
              <li><b>DeepL</b>, solo si configuras tu clave y usas esa función.</li>
            """
        return f"""
        <h3>Datos guardados</h3>
        <p>Todo se guarda en tu equipo: <code>nihongo_lab.db</code> (frases,
        listas, etiquetas, progreso y traducciones) y
        <code>ajustes.json</code> (tema y preferencias). La clave de DeepL se
        guarda en ese mismo archivo local y <b>nunca se incluye en los builds</b>.
        Las etiquetas y traducciones que añadas no se envían a ningún servidor.</p>
        <p>Carpeta de datos de esta instalación:
        <code>{directorio_datos()}</code></p>
        <h3>Conexiones salientes</h3>
        <p><b>No hay telemetría ni análisis de uso.</b> En la build completa
        solo pueden producirse estas conexiones, siempre iniciadas por una
        acción explícita o por la descarga inicial del modelo:</p>
        <ul>{conexiones}</ul>
        <p>El botón «Copiar diagnóstico» solo copia al portapapeles datos de
        versión y estado; nunca copia la clave API ni contenido de tus listas.</p>
        """

    def _html_avisos(self) -> str:
        ruta = ruta_avisos()
        try:
            texto = ruta.read_text(encoding="utf-8")
        except OSError:
            return (
                "<p>No se encontró el archivo de avisos en la instalación.</p>"
                f"<p>Ruta esperada: <code>{ruta}</code></p>"
            )
        # Se reutiliza el Markdown como texto preformateado: es legible, no
        # depende de un parser externo y funciona en cualquier tema.
        fugado = (
            texto.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        )
        return f"<pre style='white-space:pre-wrap;'>{fugado}</pre>"

    # ── Datos y diagnóstico ───────────────────────────────────────────────
    def _contar(self, tabla: str) -> int:
        try:
            return int(
                self.db_conn.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0]
            )
        except Exception:  # pragma: no cover - defensivo
            return 0

    def _pendientes(self) -> int:
        try:
            if self.control is not None and hasattr(
                self.control, "contar_pendientes_marian"
            ):
                return self.control.contar_pendientes_marian()
            return contar_pendientes(self.db_conn)
        except Exception:  # pragma: no cover - defensivo
            return 0

    def diagnostico(self) -> str:
        """Texto para reportar incidencias; no incluye secretos ni datos del usuario."""
        info = version.build_info()
        marian = "no disponible (cliente)"
        if self.control is not None:
            try:
                marian = (
                    "instalado" if self.control.marian.disponible() else "no instalado"
                )
            except Exception:  # pragma: no cover - defensivo
                marian = "estado desconocido"
        deepl = (
            "clave configurada"
            if leer_ajuste("deepl_api_key", "")
            else "sin configurar"
        )
        url_ollama = (
            getattr(self.control.ollama, "url", "no disponible")
            if self.control is not None
            else "no disponible (cliente)"
        )
        lineas = [
            f"{version.NOMBRE} {version.etiqueta_version()}",
            f"Commit: {str(info.get('commit', 'desconocido'))[:12]}",
            f"Generado: {info.get('generado_en', 'desde fuentes')}",
            f"Python: {platform.python_version()} · Qt: {QtCore.__version__}",
            f"Plataforma: {platform.platform()}",
            f"Base de datos: {get_db_path()}",
            f"Palabras: {self._contar('word')} · Kanji: {self._contar('kanji')}"
            f" · Frases: {self._contar('oracion')}",
            f"Pendientes EN→ES: {self._pendientes()}",
            f"MarianMT: {marian}",
            f"DeepL: {deepl} · Ollama: {url_ollama}",
        ]
        return "\n".join(lineas)

    def copiar_diagnostico(self) -> None:
        texto = self.diagnostico()
        try:
            QApplication.clipboard().setText(texto)
            self.btn_diagnostico.setText("Copiado ✓")
        except Exception:  # pragma: no cover - portapapeles no disponible
            self.btn_diagnostico.setText("No se pudo copiar")

# Documentación técnica — Nihongo Lab

> Estudio de japonés offline-first con diccionario (JMdict + KANJIDIC2), tarjetas niveladas, kanji con gráfico derivado, frases, listas personalizadas, conjugaciones verbales deterministas con respaldo Ollama y traducción de glosas inglés → español: base completada con MarianMT en la 1.2.0 y refinos opcionales con Ollama/DeepL.

Fecha de revisión de esta documentación: noviembre de 2026 (estado de la versión 1.2.0).
Fuente: lectura directa del repositorio y de la base local. Cualquier discrepancia debe corregirse en este documento o en el código, nunca en ambos.

Para instalación desde fuentes, empaquetado, versiones y modelos offline, véase [GUIA_DESARROLLO.md](GUIA_DESARROLLO.md). Para el usuario final, [README](../README.md).

---

## Índice

1. [Resumen y stack tecnológico](#1-resumen-y-stack-tecnológico)
2. [Estructura del repositorio](#2-estructura-del-repositorio)
3. [Arquitectura por capas](#3-arquitectura-por-capas)
4. [Entorno y rutas (`app/entorno.py`)](#4-entorno-y-rutas)
5. [Configuración (`app/ajustes.py`)](#5-configuración)
6. [Acceso a datos y esquema SQLite](#6-acceso-a-datos-y-esquema-sqlite)
7. [Traducción híbrida](#7-traducción-híbrida)
8. [Conjugaciones verbales](#8-conjugaciones-verbales)
9. [Interfaz de usuario](#9-interfaz-de-usuario)
10. [Flujos principales](#10-flujos-principales)
11. [Scripts de utilidad](#11-scripts-de-utilidad)
12. [Empaquetado (PyInstaller / Nuitka)](#12-empaquetado)
13. [Pruebas (pytest)](#13-pruebas)
14. [Modo cliente vs. modo completo](#14-modo-cliente-vs-modo-completo)
15. [Notas de mantenimiento e incoherencias detectadas](#15-notas-de-mantenimiento)
16. [Atribuciones y licencias](#16-atribuciones-y-licencias)
17. [Estado 1.2.0: traducción completada y publicación](#17-estado-120-traducción-completada-y-publicación)

---

## 1. Resumen y stack tecnológico

Aplicación de escritorio construida con **Python 3.11 + PySide6 + SQLite**. Funciona 100 % offline una vez cargada la base de datos. Un mismo código base genera dos binarios:

- **Nihongo Lab** (completo): incluye servicios de red (Ollama, DeepL, MarianMT opcional) y búsqueda en línea de KanjiVG.
- **Nihongo Lab Cliente** (ligero): sin bibliotecas de red, sin modelos; todo el comportamiento de red y de traducción se desactiva.

Dependencias en `requirements.txt`:

| Paquete | Versión mínima | Uso |
| --- | --- | --- |
| PySide6 | >= 6.6.0 | GUI (QtWidgets/QtGui/QtCore) |
| pykakasi | >= 2.2.1 | Conversión de kana → rōmaji |
| jaconv | >= 0.4.0 | Conversión hiragana ↔ katakana |
| SudachiPy + sudachidict-core | >= 0.6.8 | Análisis morfológico (granularidad A) |
| requests | >= 2.31.0 | Ollama API y DeepL API |
| tqdm | >= 4.66.1 | Barras de progreso en scripts |
| pytest | >= 8 | Pruebas |

Dependencias opcionales (no fallan si faltan; solo activan prestaciones):

- `transformers` + `torch` + `sentencepiece` → TraductorMarian (`Helsinki-NLP/opus-mt-en-es`).
- `deepl` → TraductorDeepL (requiere además clave API).
- `ollama` local → refuerzo de conjugaciones y refinado de traducciones.

`requirements-build.txt` require `pyinstaller>=6.11` y `nuitka>=2.4` (además de un compilador C para Nuitka).

Licencia: **MIT**, Copyright (c) 2026 Jesús Hernández (Gomilo99), también publicado como «Yisus H» (ver `LICENSE`).

---

## 2. Estructura del repositorio

```
Nihongo Lab/
├── run_app.py                  # Punto de entrada: from app.main import main; main()
├── app/
│   ├── main.py                 # Arranque de la aplicación
│   ├── version.py              # VERSION, autoría, licencia, enlaces y build_info
│   ├── entorno.py              # Rutas (frozen/dev), datos, modo cliente
│   ├── ajustes.py              # Configuración persistente (ajustes.json)
│   ├── data/
│   │   ├── db.py               # Conexión, PRAGMAS, migraciones, semilla
│   │   ├── esquema.sql         # Esquema SQL completo de referencia
│   │   └── repositorio_conjugaciones.py   # Persistencia de conjugaciones
│   ├── services/
│   │   ├── traduccion_comun.py # Prioridades de fuentes y guardado genérico
│   │   ├── control_traduccion.py    # Coordinador de traducción (QObject + hilos)
│   │   ├── traduccion_marian.py     # MarianMT (Helsinki-NLP opus-mt-en-es)
│   │   ├── traduccion_deepl.py      # DeepL API (con cuota mensual)
│   │   ├── refinador_ollama.py      # Refinado de matices vía Ollama
│   │   ├── ingesta_wiktionary.py    # Ingesta offline de kaikki/wiktextract
│   │   ├── conjugaciones.py         # Motor determinista de conjugación
│   │   ├── conjugador_ollama.py     # Respuesta de conjugaciones vía Ollama
│   │   └── servicio_conjugacion.py  # Fachada de conjugación (caché + IA)
│   ├── ui/
│   │   ├── main_window.py      # Ventana principal y navegación
│   │   ├── styles.py           # Temas (washi, sakura, sumi, ...) y QSS
│   │   └── widgets/
│   │       ├── sidebar.py          # Navegación lateral colapsable
│   │       ├── randomizer.py       # Barajador de palabras
│   │       ├── detail_card.py      # Ficha de palabra
│   │       ├── cards.py            # Delegados QStyledItemDelegate
│   │       ├── flow_layout.py      # Layout fluido
│   │       ├── conjugation_panel.py # Panel de conjugaciones
│   │       ├── catalog_views.py    # Vista de kanji y de listas
│   │       ├── dictionary_view.py  # Diccionario integral + barra de pendientes
│   │       ├── traduccion_pendiente.py # Botón MarianMT, contador, progreso y detener
│   │       ├── about_dialog.py     # Créditos, licencias, IA, privacidad y diagnóstico
│   │       ├── phrases_view.py     # Frases (oraciones)
│   │       ├── kanji_graph.py      # Ficha de kanji con palabras y frases
│   │       ├── kanji_edit_dialog.py # Diálogo de edición de kanji
│   │       └── add_word_dialog.py  # Diálogo de alta/edición de palabra
│   └── ui/assets/              # SVG de flechas para QSpinBox (tema claro/oscuro)
├── scripts/
│   ├── cargar_datos.py         # Descarga JMdict/KANJIDIC2 y llena la BD
│   ├── conjugar_verbos.py      # CLI para conjugar verbos (determinista)
│   ├── ingerir_wiktionary.py   # CLI de ingesta de Wikcionario
│   ├── preparar_modelos.py     # Descarga/adopta MarianMT en build_seed\modelos
│   ├── construir_exe.py        # Empaquetado PyInstaller/Nuitka
│   └── verificar_paquete.py    # Verificación del artefacto en carpeta limpia
├── data/
│   ├── jlpt/                   # N1.csv … N5.csv (semillas de niveles)
│   └── raw/                    # JMdict.gz, kanjidic2.xml.gz (descargas)
├── docs/
│   ├── GUIA_DESARROLLO.md                # Instalación, build, semilla y publicación
│   ├── DOCUMENTACION_TECNICA.md          # Este documento
│   ├── prompt_traduccion_hibrida.md      # Diseño original (referencia histórica)
│   └── prompt_conjugaciones_y_frases.md  # Diseño original (referencia histórica)
├── art/Logo_日本語.png         # Icono, sidebar y «Acerca de»
├── THIRD_PARTY_NOTICES.md      # Licencias (fuente canónica, se empaqueta)
├── build_seed/                 # nihongo_lab.db.gz (BD semilla comprimida)
├── tests/                      # Suite pytest (ver §13)
├── nihongo_lab.db              # Base de datos local con las traducciones (ignorada)
├── ajustes.json                # Configuración del usuario (ignorada por git)
├── README.md, Requerimientos.md
└── requirements*.txt
```

Archivos ignorados por git (`.gitignore`): `build_seed/`, `ajustes.json`, `modo_cliente.flag`, `nihongo_lab.db`, `*.db`, `nihongo_lab.db-shm`, `nihongo_lab.db-wal`, `*.spec`, `*.manifest`, `dist/`, `build/`, `data/raw/`, `.venv/`, `.env/`. La BD y la semilla **no** se versionan: se regeneran en local y se distribuyen en el Release.

> ⚠️ **Seguridad**: `ajustes.json` contiene la clave API de DeepL en texto plano. Está ignorada por git y **no se empaqueta**; no obstante, si se entrega una carpeta de usuario junto al `.exe`, la clave viaja con ella. La clave es personal y no debe compartirse; `AboutDialog.diagnostico()` nunca la muestra.

---

## 3. Arquitectura por capas

Regla de oro del proyecto (fijada en el diseño original y reiterada por las convenciones):

> **Lógica en `app/services`. Datos en `app/data`. Interfaz en `app/ui/widgets`.**
> Las vistas no ejecutan SQL ni hacen red; los servicios no construyen widgets.

| Capa | Carpeta | Responsabilidad |
| --- | --- | --- |
| Presentación | `app/ui`, `app/ui/widgets` | Widgets PySide6, señales, temas. |
| Servicios | `app/services` | Lógica de negocio: traducción, conjugación, ingesta, segmentación. |
| Datos | `app/data` | SQLite (esquema, migraciones, conexión, repositorios). |
| Infraestructura | `app/entorno.py`, `app/ajustes.py` | Rutas, detección de empaquetado, configuración. |

Consecuencias prácticas verificables en el código:

- Las vistas reciben `db_conn` desde `main.py` y lo propagan; ejecutan SQL únicamente mediante helpers locales con consultas parametrizadas (p. ej. `conjugation_panel.py`, `detail_card.py`), nunca con SQL embebido duplicado en cada widget.
- Los widgets disparan señales (`word_selected`, `kanji_selected`, `edit_requested`, `back_requested`) que `MainWindow` enruta por el `QStackedWidget`.
- La traducción se coordina desde `ControlTraduccion` (`app/services/control_traduccion.py`), que también conecta señales Qt hacia la UI.

---

## 4. Entorno y rutas

`app/entorno.py`:

| Función | Comportamiento |
| --- | --- |
| `es_frozen()` | `True` si se ejecuta bajo PyInstaller (`getattr(sys, "frozen", False)`). |
| `directorio_recursos()` | Frozen → `sys._MEIPASS` (carpeta de extracción del onefile); desarrollo → raíz del proyecto (`Path(__file__).resolve().parents[2]`). Aquí se buscan `esquema.sql`, `nihongo_lab.db.gz`, `modo_cliente.flag`, SVGs y fuentes. |
| `_base_portable()` | Frozen → carpeta del `.exe`; desarrollo → `directorio_recursos()`. |
| `_es_escribible(carpeta)` | Comprueba escritura creando y borrando el fichero furtivo `.nihongo_escritura`. |
| `directorio_datos()` | Resuelve dónde vivirán `nihongo_lab.db` y `ajustes.json`: (1) variable `NIHONGO_DATOS` si se define; (2) `_base_portable()` si es escribible (carpeta portátil junto al ejecutable); (3) `%APPDATA%\NihongoLab` como respaldo. El resultado se cachea en una variable global. |
| `en_modo_cliente()` | `True` si `NIHONGO_CLIENTE ∈ {1, true, si, sì, yes}` o si existe el archivo `modo_cliente.flag` en `directorio_recursos()`. Este flag se crea automáticamente al empaquetar en modo cliente. |

---

## 5. Configuración

`app/ajustes.py` mantiene un JSON liviano junto a los datos:

- `ruta_ajustes()` → `directorio_datos() / "ajustes.json"`.
- Valores por defecto: `{"tema": "auto", "traduccion_masiva": False, "deepl_api_key": ""}`.
- API: `cargar_ajustes()`, `leer_ajuste(clave, por_defecto)`, `escribir_ajuste(clave, valor)`.
- `escribir_ajuste` es **atómico**: escribe `ajustes.json.tmp` y luego `os.replace(...)`. Nunca lanza excepciones hacia la UI (envuelve en `try/except` y devuelve `None`).

Teclas conocidas usadas por la aplicación:

| Clave | Tipo | Uso |
| --- | --- | --- |
| `tema` | str | `auto` \| nombre de tema (`washi`, `sumi`, `sakura`, `matcha`, `umi`, ...). |
| `traduccion_masiva` | bool | Check «traducción automática IL→ES» en Ajustes (ver nota en §15). |
| `deepl_api_key` | str | Clave DeepL configurada por el usuario en Ajustes. |

---

## 6. Acceso a datos y esquema SQLite

### 6.1 Conexión y PRAGMAS (`app/data/db.py`)

`get_connection(db_path=None)` devuelve `sqlite3.Connection` con `row_factory=sqlite3.Row`, `timeout=10` y aplica siempre:

```
PRAGMA journal_mode = WAL
PRAGMA synchronous = NORMAL
PRAGMA busy_timeout = 10000
PRAGMA foreign_keys = ON
PRAGMA temp_store = MEMORY
```

`get_db_path()` = `directorio_datos() / "nihongo_lab.db"`.

### 6.2 Semilla comprimida

Si la BD no existe (o existe vacía), `_copia_semilla(destino)` la restaura desde `nihongo_lab.db.gz` (recursos) o desde un `nihongo_lab.db` previo. La semilla se genera en `build_seed/nihongo_lab.db.gz` (≈ 52,7 MB comprimido en 1.2.0; la BD descomprimida ≈ 150 MB) y **no está en el repo**: se produce en local con las traducciones ya aplicadas y se empaqueta en cada build (ver §12). Contiene 218.876 palabras con `significado_es` y 0 pendientes EN → ES.

### 6.3 Arranque (`init_db`)

1. Garantiza la semilla/archivo de BD.
2. `conn.executescript(esquema.sql)` (esquema completo de referencia).
3. Inserta (si faltan) los tags de nivel JLPT: `JLPT N5 … JLPT N1` con colores asignados.
4. Aplica migraciones idempotentes (`_migrate`).
5. Hace *checkpoint* del WAL y cierra.

### 6.4 Migraciones (`_migrate`) — idempotentes

```text
- Índice idx_word_tipo
- Columnas matices, revisada, actualizado_en en word  (si faltan)
- Índice idx_word_fuente_es
- Tabla deepl_uso (gasto mensual de caracteres DeepL)
- Tablas conjugacion_verbo + conjugacion_forma + índices
- Índice idx_oracion_word_word_id (+ columna dependencia en oracion_word)
- Tabla oracion_tag
- Tabla tag_word (word_tag) → se rellena a partir de word.tag separado por comas si estaba vacía
- Deduplicación de listas con el mismo nombre (uq_id_lista_nombre)
- Limpieza de huérfanos de word (según _WORD_DEPENDENTS) y de conjugacion_forma
```

`_WORD_DEPENDENTS` mapea cada tabla que referencia `word_id` (para borrado consistente):

```text
word_kanji, word_tag, lista_word, oracion_word, historial_busqueda,
progreso, word_part, conjugacion_verbo
```

Otros helpers: `_column_exists(conn, tabla, columna)` y `registrar_palabra_consultada(conn, word_id)` (upsert en `historial_busqueda` con `fecha_consulta`).

### 6.5 Esquema (`app/data/esquema.sql`)

Tablas (todas las columnas en español salvo `word` heredada de JMdict):

**`word`** — palabra/diccionario (columna `id` = seq de JMdict):

| Columna | Tipo | Notas |
| --- | --- | --- |
| `id` | INTEGER PK | `seq` de JMdict |
| `texto` | TEXT | canónico del lema (kanji o kana) |
| `lectura_kana` | TEXT | lectura en kana |
| `romaji` | TEXT | rōmaji (pykakasi) |
| `tipo` | TEXT | p. ej. `v5k`, `n`, `a-ku`, ... |
| `jlpt` | INTEGER | 1..5 (NULL si no aplica) |
| `significado_en` | TEXT | glosa inglesa de JMdict |
| `significado_es` | TEXT | glosa española (relleno progresivo) |
| `fuente_es` | TEXT | procedencia del español (ver §7) |
| `usually_kana` | TEXT | p. ej. `usually written using kana alone` |
| `nota` | TEXT | notas de uso |
| `matices` | TEXT | matices/nuances (refinado) |
| `revisada` | INTEGER | 0/1, traducción revisada por humano |
| `actualizado_en` | TEXT | fecha de última actualización |
| `fecha_creacion` | TEXT | `CURRENT_TIMESTAMP` |

**`deepl_uso`** `(fecha TEXT PK 'YYYY-MM', caracteres INTEGER)` — contador de la cuota mensual DeepL.

**`kanji`**: `id` INTEGER PK, `caracter` TEXT UNIQUE, `onyomi`, `kunyomi`, `significado_en`, `significado_es`, `trazos` INTEGER, `jlpt` INTEGER, `grado` INTEGER, `svg_kanjivg` TEXT (trazo SVG).

**`word_kanji`** `(word_id, kanji_id, posicion, lectura_en_palabra, PK(word_id,kanji_id))` — CF a `word` y `kanji`.

**`word_part`** `(id PK Auto, word_id, segmento, lectura, es_kanji INTEGER, orden)` — partes/furigana de la palabra.

**`conjugacion_verbo`** — cabecera de conjugación:

| Columna | Notas |
| --- | --- |
| `word_id` INTEGER PK | CF a `word` |
| `verbo` TEXT | forma de diccionario |
| `lectura` TEXT | |
| `clase` TEXT | `GODAN`/`ICHIDAN`/`SURU`/`KURU`/`DESCONOCIDA` |
| `grupo` INTEGER | 1, 2, 3, 3, 0 |
| `significado` TEXT | significado base usado para las traducciones |
| `generado_por` TEXT | `motor` \| `ollama` |
| `confianza` TEXT | alta/media/baja |
| `nota` TEXT | |
| `actualizado_en` TEXT | |
| `forma_diccionario` TEXT | forma canónica |

**`conjugacion_forma`** `(id PK, word_id FK, forma TEXT, lectura TEXT, romaji TEXT, significado_es TEXT, categoria TEXT, cortesia TEXT, generado_por TEXT)` — una fila por forma conjugada (¡17 en total, ver §8.1!).

**`listas`** → `lista` `(id PK, nombre TEXT UNIQUE, descripcion, fecha_creacion)`.

**`lista_word`** `(lista_id FK, word_id FK, fecha_guardado, PK(lista_id, word_id))`.

**`oraciones`**: `id` PK, `texto_ja`, `texto_es`, `origen` (`mia`/`tatoeba`/...), `corregida` INTEGER, `nota`, `fuente`, `fecha_creacion`. Índice `idx_oraciones_texto`.

**`oracion_word`**: `oracion_id` FK, `word_id` FK, `forma_observada`, `lectura_observada`, `lema`, `origen_relacion` (default `'automatico'`, valor `'manual'` para ediciones), `confianza`, PK(oracion_id, word_id).

**`oracion_lista`** `(oracion_id FK, lista_id FK)` — frases dentro de listas.

**`oracion_tag`** `(oracion_id FK, tag_id FK, PK(...))` — etiquetas de frases.

**`traduccion_cache`** `(texto_en TEXT PK, texto_es TEXT)` — caché de traducción (MarianMT) para no recalcular.

**`progreso`** `(word_id PK FK, estado TEXT, revisado INTEGER, veces_visto INTEGER, fecha_estudio)`.

**`historial_busqueda`** `(id PK, word_id FK, fecha_consulta TEXT)` + índice.

**`tag`** `(id PK, nombre TEXT, color TEXT)` + **`word_tag`** `(word_id FK, tag_id FK, PK(...))` — etiquetas de palabras (los tags JLPT son filas de `tag` con colores).

Índices de referencia en `esquema.sql`: `idx_word_tipo`, `idx_word_lectura_kana`, `idx_word_significado_en` (FTS complementaria no usada), `idx_word_fuente_es`, `idx_kanji_onyomi`, `idx_kanji_kunyomi`, `idx_conjugacion_verbo` (word_id/formas), `idx_conjugacion_forma_word_id`, `idx_oracion_lista`, `idx_historial_busqueda_word_id`, `idx_lista_word_word_id`.

---

## 7. Traducción híbrida

### 7.1 Hall de la casa: `traduccion_comun.py`

Fácilmente verificable es el ranking de fuentes. El español de `word.significado_es` se puebla por varias vías, y no todas tienen la misma autoridad:

```python
PRIORIDAD_FUENTES = {
    "manual":        100,   # revisado por humano
    "deepl":          80,
    "ollama":         60,
    "jmdict":         50,   # glosa ES presente en JMdict
    "wiktionary":     40,   # ingesta offline de Wikcionario
    "katakana_en":    30,   # gairaigo resuelto sin LLM
    "marianmt":       20,
    "traduccion_auto":10,
}
```

`guardar_traduccion(conn, word_id, significado_es, fuente, matices=None, solo_vacio=False)`:

- **Nunca** sobrescribe una traducción marcada `revisada=1`.
- Si la fila ya tiene `significado_es` y la fuente actual tiene mayor prioridad que la nueva, no hace nada (a menos que `solo_vacio=True`, que solo toca filas vacías).
- Escribe `fuente_es`, `matices`, `actualizado_en`.

`guardar_matices(conn, word_id, matices)` conserva los matices sin tocar el significado.

Valores de `word.fuente_es` (convención del proyecto): `jmdict`, `wiktionary`, `katakana_en`, `marianmt`, `ollama`, `deepl`, `traduccion_auto`, `manual`. La base 1.2.0 también conserva 2.054 filas históricas con `traduccion_auto_fondo`, que no está en el diccionario de prioridades y por tanto se trata con prioridad 0. Distribución real de fuentes: `marianmt` 182.495, `jmdict` 34.308, `traduccion_auto_fondo` 2.054, `manual` 7, `traduccion_auto` 7 y `deepl` 5.

### 7.2 `TraductorMarian` (`traduccion_marian.py`)

- Modelo `Helsinki-NLP/opus-mt-en-es`, import diferido de `transformers`/`torch`; si no están instalados, `disponible()` es `False` y no rompe la app.
- `traducir_fn` **inyectable** (`Sequence[str] → Sequence[str]`) para testear sin el modelo.
- `tamano_lote` por defecto 64, modo batch, soporte CPU/GPU.
- `SQL_PENDIENTES` es la definición única de «pendiente»: `significado_en` no vacío, `significado_es` vacío/NULL y `COALESCE(revisada, 0) = 0`. `contar_pendientes(conn)` alimenta el contador de la UI y el pipeline.
- `traducir_pendientes(limite=0, tamano_lote=None)`: con `limite=0` traduce **todos** los pendientes; consulta primero `traduccion_cache`, traduce el resto y guarda con `guardar_traduccion(..., "marianmt")`.
- Callbacks `callback_progreso(actual, total)` y `callback_error(str)`; flag `cancelado` para abortar entre lotes. En 1.2.0 el contador inicial es 0: las 182.495 traducciones ya están aplicadas en la semilla.

### 7.3 `RefinadorOllama` (`refinador_ollama.py`)

- Conversa con **Ollama local** (`http://localhost:11434/api/generate`, modelo `qwen2.5:7b`, `num_ctx=16384`, `temperature=0.2`, sin streaming).
- Trabaja por **lotes categorizados** (50–100 palabras por petición) con prompts específicos por categoría (`_INSTRUCCIONES_CATEGORIA`): `verbos`, `idiomas_expresiones`, `culturales`, `onomatopeyas`.
- Exige salida JSON estricta (`_CABECERA_JSON`); si el JSON no parsea, `_refinar_recursivo` **divide el lote a la mitad** y reintenta (recursión hasta llegar a 1).
- `llamar(prompt)` inyectable (`str → str`) para pruebas sin red.
- Guarda resultados con `guardar_traduccion(..., "ollama")` y `guardar_matices`.
- `disponible()` consulta `/api/tags`; excepciones `ErrorOllama` y `ErrorJsonRespuesta`.

### 7.4 `TraductorDeepL` (`traduccion_deepl.py`)

- API oficial de DeepL (`PyDeepLX`), traducción **EN → ES**.
- Cuota mensual gratuita: `LIMITE_MENSUAL_GRATIS = 500_000` caracteres, contados en `deepl_uso` (`mes_actual()` = `'YYYY-MM'`, `caracteres_consumidos()`). `ErrorCuotaDeepL` cuando se agota.
- Clave: parámetro de constructor → `DEEPL_AUTH_KEY`/`DEEPL_API_KEY` del entorno → `ajustes.json` (`deepl_api_key`).
- Reintentos (3, backoff 2^n) ante errores HTTP; `_traducir(texto)` inyectable.
- `retraducir_palabra(word_id)` (re-traducción bajo demanda de una ficha) y `retraducir_lote_prioritario(limite=50)` (N5/N4/expresiones prioritarias).
- Excepciones: `ErrorDeepL`, `ErrorCuotaDeepL`.

### 7.5 `ControlTraduccion` (`control_traduccion.py`) — coordinador

```python
class ControlTraduccion(QObject):
    progreso = Signal(int, int)              # (actual, total) genérico
    progreso_marian = Signal(int, int)       # (actual, total) del botón de pendientes
    traduccion_actualizada = Signal(int, str)  # (word_id, significado_es)
    marianmt_finalizado = Signal(int)        # guardadas al terminar/cancelar
    error = Signal(str)
```

- Recibe en el constructor `db_conn`, `db_path`, `marian`, `ollama`, `deepl` y `parent`.
- `self.modo_cliente = en_modo_cliente()` → el guard `_permitido()` bloquea operaciones de red en modo cliente.
- Conecta los *callbacks* de progreso/error de Marian y Ollama a las señales Qt.
- Lanza trabajos largos en **hilos `threading.Thread(daemon=True)`** vía `_lanzar(...)`; cada hilo abre su **propia conexión SQLite** (nunca comparten `db_conn` con el hilo de Qt). `cancelar()` marca `self.cancelado=True`, espera los hilos y cierra.
- Métodos *síncronos* (emitir señales / guardar): `retranslate_word_deepl`, `retranslate_word_ollama`, `traducir_prioritaria` (traduce la ficha actual con Marian single-shot), `run_marianmt_pipeline(limite=0)`, `run_ollama_batch_pipeline(categoria, tamano_lote=50)`, `contar_pendientes_marian()`.
- Envoltorios asíncronos: `lanzar_marianmt(limite=0)` (todos los pendientes), `lanzar_ollama_batch`, `lanzar_retranslate_deepl`, `lanzar_retranslate_ollama`.
- `TraduccionPendienteBar` conecta `progreso_marian`/`marianmt_finalizado`, muestra el contador devuelto por `contar_pendientes_marian()` y ofrece «Detener» mediante `cancelar()`. Se muestra en Diccionario y Ajustes solo en la build completa.
- Estado: `estado_deepl()` (clave configurada / cuota restante) y `estado_modelos()` (comprueba `transformers`, `torch`, `deepl` e `ollama` sin bloquear, con timeouts).

### 7.6 Ingesta de Wikcionario (`ingesta_wiktionary.py`)

- Lee volímenes JSONL/JSONL.gz de **kaikki.org / wiktextract** (formato japonés) sin conexión.
- Detecta entradas en japonés (`_LANG_CODES_JA = {"ja"}`, `_LANG_NOMBRES_JA`).
- Para cada lema que exista en `word` **con español vacío**, guarda las glosas con `guardar_traduccion(..., fuente="wiktionary", solo_vacio=True)`.
- **Gairaigo**: palabras katakana cuyo equivalente inglés están en `_INGLES_ES_GAIRAIGO` (60+ entradas: computer→computadora, coffee→café, beer→cerveza, television→televisión…) se resuelven sin LLM y se guardan con `fuente_es="katakana_en"` (`es_katakana()`, `resolver_gairaigo(conn)`).
- Idempotente: nunca pisa `revisada` ni `manual`.

### 7.7 Flujo de traducción en la 1.2.0

La semilla distribuida ya contiene el español resuelto, por lo que el arranque no lanza traducciones en segundo plano:

```
Semilla 1.2.0 (218.876 con español; 182.495 marianmt; 0 pendientes)
       → usuario añade una palabra / aparece una glosa nueva
       → botón MarianMT (build completa): lanzar_marianmt(limite=0) hasta 0 pendientes
       → opcional: Ingesta Wikcionario (solo_vacio) y gairaigo (katakana_en)
       → opcional: refinado Ollama (por lotes/categorías, matices)
       → opcional: DeepL bajo demanda (N5/N4 y ficha individual)
       → revisión humana → manual (100)
```

Las vías opcionales respetan siempre `revisada=1` y la prioridad de fuentes; la build cliente no las expone.

---

## 8. Conjugaciones verbales

### 8.1 Motor determinista (`app/services/conjugaciones.py`)

Módulo **puro** (sin BD ni red): mismo resultado siempre, compatible Python 3.11.

- `ClaseVerbal` enum: `GODAN`, `ICHIDAN`, `SURU`, `KURU`, `DESCONOCIDA` → `GRUPO_POR_CLASE = {GODAN:1, ICHIDAN:2, SURU:3, KURU:3, DESCONOCIDA:0}`.
- `METADATOS_FORMAS`: las **17 formas** con `(etiqueta, categoría del panel, cortesía)`:

```text
diccionario        → etiqueta "形: diccionario"      (básico, informal)
masu               → "形: -ます (formal)"             (básico, formal)
nai                → "形: -ない"                       (básico, informal)
masen              → "形: -ません (formal)"            (básico, formal)
ta                 → "形: -た"                         (básico, informal)
mashita            → "形: -ました (formal)"            (básico, formal)
nakatta            → "形: -なかった"                   (básico, informal)
masen_deshita      → "形: -ませんでした (formal)"       (básico, formal)
te                 → "形: -て"                         (básico, informal)
potencial          → "形: -れる (potencial)"           (avanzado)
pasiva             → "形: -られる (pasiva)"            (avanzado)
causativa          → "形: -せる (causativa)"           (avanzado)
volitiva           → "形: -たい / -よう"               (avanzado)
condicional_ba     → "形: -ba (condicional)"          (avanzado)
condicional_tara   → "形: -たら"                       (avanzado)
imperativa         → "形: -ろ / -え"                   (avanzado)
prohibitiva        → "形: -な"                         (avanzado)
```

- `clasificar_verbo(escritura, lectura, tipo)` devuelve `(clase, confianza, requiere_ia)`; usa terminaciones godan (`く`,`ぐ`,`す`,`つ`,`ぬ`,`ぶ`,`む`,`る`), excepción `行く`→especial, y supletivo `ある` (negativo `ない`).
- Vocales/radicales: `_FORMAS_*` por tipo y tablas de eufonía para `て/た` con sus excepciones (書いて, 飲んで, 買って, 行って…).
- `き`/`こ`/`く` para `来る`; `する` → `します/しない/しよう/...`.
- Salida por forma: `{forma, lectura, romaji, categoria, cortesia, significado_es}` — el `significado_es` se genera automáticamente con pequeñas heurísticas de español (`_esp_*`: participio, gerundio, presente, pasado, subjuntivo 2ª/3ª, imperativo) usando el `significado` base + `_MATICES_ES`.
- Conversor de rōmaji: pykakasi (import opcional; degrada a sin rōmaji si no existe).
- **`VerbConjugationService` es un alias de `ConjugadorVerbal`** (compatibilidad).

Unidades en `ResultadoConjugacion` y `FormaConjugada`, serializables a JSON (los diccionarios que consumen `PanelConjugacion` y el caché de BD).

### 8.2 Respaldo Ollama (`app/services/conjugador_ollama.py`)

- `ConjugadorOllama`, host `http://localhost:11434`, modelo `qwen2.5:7b`.
- Instrucciones en JSON con el **esquema exacto de las 17 claves** en orden; temperatura 0.2, `num_ctx=16384`, timeout 90 s.
- `conjugar(verbo, lectura, significado)` → dict normalizado (rellena claves ausentes con valores de `METADATOS_FORMAS`, marca `generado_por: "ollama"`, `confianza: "media"`).
- `conjugar_con_reintentos(..., intentos=3)` para robustez.
- `requests` se importa de forma tolerante: en modo cliente la librería no existe y el servicio queda inactivo.

### 8.3 Fachada con caché (`app/services/servicio_conjugacion.py`)

```python
ServicioConjugacionVerbal(motor=ConjugadorVerbal(), ollama=ConjugadorOllama(), permitir_ia=not en_modo_cliente())

obtener(conn, word_id, verbo, lectura=None, significado=None, tipo=None,
        refrescar=False, usar_ollama=False) -> dict
```

- Si no `refrescar`, consulta el **caché en BD** (`repositorio_conjugaciones.cargar_conjugaciones`).
- Si no hay caché: conjuga con el motor determinista y guarda.
- `usar_ollama=True` (o `requiere_ia`) y disponible → intenta Ollama con reintentos y guarda.
- `enriquecer_con_ollama(...)` actualiza la cabecera y las formas en BD.
- `disponible_ollama()` para la UI.

**Interfaz**: los widgets (PanelConjugacion, scripts) deben pasar SIEMPRE por esta fachada, nunca llamar a Ollama directamente.

### 8.4 Persistencia (`app/data/repositorio_conjugaciones.py`)

- `guardar_conjugaciones(conn, word_id, datos)`: UPSERT en `conjugacion_verbo` y DELETE + re-INSERT de `conjugacion_forma` (idempotente, sin duplicados).
- `cargar_conjugaciones(conn, word_id)` → estructura JSON `{version, verbo, lectura, clase, grupo, significado, generado_por, confianza, nota, actualizado_en, forma_diccionario, conjugaciones: [...]}`.
- `eliminar_conjugaciones(conn, word_id)`.

---

## 9. Interfaz de usuario

### 9.1 Ventana principal (`app/ui/main_window.py`)

```python
MainWindow(db_conn, translator_service, control_traduccion=None)
```

> El arranque normal llama `MainWindow(db_conn, control_traduccion)` y el constructor guarda ese objeto en `self.control_traduccion` (véase §15.1, ya resuelto).

Elementos:

- `QStackedWidget` con las vistas: `random`, `dict`, `kanji`, `phrase`, `lists`, `practice`, `settings` (la ficha de palabra y la de kanji se muestran mediante `navigate_detail`/`navigate_kanji_graph` dentro del mismo stack).
- `Sidebar` a la izquierda (navegación, logotipo y `version.etiqueta_version()`). Tamaño mínimo 600×400; tamaño inicial 1100×700.
- Conexiones de señales de traducción (si `translator_service` existe): `progreso → _translation_progress` (barra de estado), `error → _translation_error`, `traduccion_actualizada → detail_view.update_translation`.
- `create_settings_view()`: selector de tema (`auto` + 7 temas), widgets de traducción (check «traducción automática IL→ES» legado, botón «Traducir pendientes (EN → ES) con MarianMT» con contador/progreso/detener y `limite=0`, botón de Ollama por lotes, estado de modelos, clave DeepL), sección «Acerca de» con el logotipo, los créditos «Hecho por Jesús Hernández (Gomilo99) con ayuda de IA. Algunas traducciones pueden tener errores.», la versión y el botón «Ver créditos completos…», que abre `AboutDialog`.
- `TraduccionPendienteBar` se muestra además en el Diccionario (build completa): contador `contar_pendientes_marian()` (0 en la semilla 1.2.0), barra de progreso (`progreso_marian`), botón «Detener» y refresco de resultados al terminar (`marianmt_finalizado`). En la versión cliente queda oculta.
- `Sidebar` y la ventana principal usan `app.entorno.ruta_logo()` (`art/Logo_日本語.png`) como logotipo/icono; el archivo se empaqueta en ambos backends.
- `apply_theme(theme_name)`: aplica QSS + paleta; notifica a `PanelConjugacion.refrescar_tema()`.
- Atajo `Ctrl+E` → editar (ficha de palabra o diccionario).

### 9.2 `app/ui/styles.py`

- `THEMES`: `washi` (claro), `sumi`, `sakura`, `matcha`, `umi` (oscuros), `momiji`, `murasaki`.
- Cada tema define: `bg_main`, `bg_card`, `bg_vocab`, `bg_sidebar`, `text_main`, `text_secondary`, `accent`, `accent_hover`, `border`, `kanji_grid`.
- `TEMAS_OSCUROS = {"sumi", "umi"}`; el modo `auto` decide observando el sistema (`_sistema_es_oscuro()` con heurística de registro de Windows, usada por `resolver_tema()`).
- `get_stylesheet(theme_name)` devuelve el QSS completo y las flechas de spinbox desde `app/ui/assets/*.svg` (claro/oscuro).
- `active_palette` centraliza los colores para que los delegados de `cards.py` y el panel de conjugación pinten las mismas gamas.

### 9.3 Widgets (`app/ui/widgets/`)

| Archivo | Responsabilidad |
| --- | --- |
| `sidebar.py` | `Sidebar(QWidget)`, ancho 220 px colapsable a 72 px, botón «☰», señal `navigation_requested(str)` con los ids de navegación `random`, `dict`, `kanji`, `phrases`, `lists`, `practice`, `settings`, `WA_StyledBackground`. |
| `flow_layout.py` | Puerto PySide6 del clásico `FlowLayout` de Qt (salto de línea automático). |
| `randomizer.py` | Barajador: filtro por nivel (`Todos`, N5..N1), cantidad 1–20, botón «Sacar palabras», tarjetas en `FlowLayout`, señal `word_selected(word_id)`. SQL `ORDER BY RANDOM() LIMIT n`. |
| `detail_card.py` | Ficha de palabra: caja «Hanche», metadatos (tipo/JLPT/lectura/romaji), significado ES/EN, matices, tags (con `QColorDialog`), añadir a lista, **fila de precisión** con botones DeepL/Ollama (ver §15), `PanelConjugacion`, chips de kanji, frases asociadas. Señales `back_requested`, `kanji_selected`, `edit_requested`. `update_translation(word_id, es)`. Atajo `Ctrl+E`. |
| `cards.py` | **Delegados `QStyledItemDelegate`** (rendimiento): `WordCardDelegate` (altura configurable; por defecto `WORD_CARD_HEIGHT=132`), `KanjiCardDelegate`, `PhraseCardDelegate`. Pintado manual de tarjetas con `ROW_ROLE` (datos en el rol), `LEVEL_COLORS` (5..1), familias de fuentes (`DISPLAY_FAMILIES`, `BODY_FAMILIES`, `PHRASE_JA_FAMILIES`) y elipsis con `wrapped_height()`. **Motivo del diseño**: la versión inicial con widgets anidados tardaba ~8 s en cambiar de tema y ~3 s en refrescar; ahora cada fila se pinta en un instante. |
| `conjugation_panel.py` | Acordeón + pestañas `Básico/Avanzado/Cortesía/Todo`; subpestañas de cortesía (todas/formal/informal). Destaque de raíz/desinencias; botón «Ollama» (oculto en modo cliente) que lanza `_HiloOllama(QThread)` con señales `completado(dict)`/`fallido(str)`. Delega en `ServicioConjugacionVerbal`. |
| `catalog_views.py` | **`KanjiIndexView`**: búsqueda (debounce 220 ms), filtro JLPT, orden (ascendente/trazos/jlpt), delegado de kanji, editar kanji (`KanjiEditDialog`), flashcards. **`ListsView`**: panel doble de listas con creación, búsquedas y delegado de palabras. |
| `dictionary_view.py` | **`DictionaryView`**: modo «Japonés»/«Inglés», búsqueda con debounce, filtros (máx. caracteres, JLPT, tipo, fila inicial de kana, orden, relevancia), barra `TraduccionPendienteBar`, `QSplitter` con vista previa, «Mostrar más» (+500), doble clic abre la ficha (`word_selected`). |
| `traduccion_pendiente.py` | **`TraduccionPendienteBar`**: botón «Traducir pendientes (EN → ES) con MarianMT», contador de glosas sin español, progreso dedicado (`progreso_marian`), «Detener» y señal `traduccion_finalizada(int)`. |
| `about_dialog.py` | **`AboutDialog(QDialog)`**: cinco pestañas (Resumen, Datos y licencias, Traducción e IA, Privacidad, Avisos). Lee `THIRD_PARTY_NOTICES.md`, muestra recuentos de la BD, estado del modelo y `diagnostico()` copiable al portapapeles sin incluir la clave de DeepL. El texto de privacidad y el estado de MarianMT cambian con `version.perfil()`. |
| `app/version.py` | Fuente única de `VERSION`, autor, licencia, repositorio, perfil de build (`en_modo_cliente()`) y `build_info.json` opcional generado por el empaquetador. Usada por barra lateral, ventana, «Acerca de», `--verificar` y el manifiesto del build. |
| `phrases_view.py` | **`PhrasesView`**: listado de frases con búsqueda, filtro de origen (`Todas`/`mia`/`tatoeba`/`corregida`), orden, formulario de alta, etiquetas, tarjetas `PhraseCardDelegate`. El ligado de palabras se hace con `INSERT INTO oracion_word SELECT ... WHERE instr(word.texto, ?) OR instr(word.lectura_kana, ?)` (segmentación simplificada; ver §15). |
| `kanji_graph.py` | Ficha de kanji: significado, onyomi/kunyomi, trazos, nivel, lista de palabras agrupadas por JLPT, lista de frases, botón editar (`KanjiEditDialog`). |
| `kanji_edit_dialog.py` | `KanjiEditDialog(QDialog)`: edita `kanji` (carácter, onyomi, kunyomi, significado ES/EN, trazos, JLPT, grado, SVG KanjiVG). Señal `kanji_guardado(int)`. |
| `add_word_dialog.py` | Alta/edición de palabra. `JMdictSearcher` (exacto → prefijo → significado), `FuriganaAligner` (heurística: kanji + okurigana) y `WordCandidate`. Escribe `word` y `word_part`. `abrir_dialogo_nueva_palabra(...)` helper. |

### 9.4 Temas

`ajustes.json` guarda `tema`. `MainWindow` aplica `get_stylesheet(theme)` + paleta y propaga `refrescar_tema()` al panel de conjugación para que las pestañas/células usen el color del tema activo. Temas disponibles: `auto`, `washi`, `sumi`, `sakura`, `matcha`, `umi`, `momiji`, `murasaki`.

---

## 10. Flujos principales

### 10.1 Arranque

```
run_app.py → app.main.main()
  1. init_db()            (semilla + esquema + tags JLPT + migraciones)
  2. get_connection(db_path)      → db_conn
  3. si no modo cliente:
        traductor_marian = TraductorMarian(...)
        traductor_ollama  = RefinadorOllama(conn, ...)
        traductor_deepl   = TraductorDeepL(conn, ...)
        control = ControlTraduccion(db_conn, db_path, marian, ollama, deepl, parent=None)
  4. QApplication + MainWindow(db_conn, control)   # ⚠️ 2.º argumento → translator_service
  5. app.exec()
  6. control.cancelar(); db_conn.close()
```

### 10.2 Traducción bajo demanda

`detail_card.py` / `dictionary_view.py`, al mostrar una palabra con fuente de menor prioridad, ofrecen «Traducir con DeepL» / «Refinar con Ollama». El arranque normal pasa `control_traduccion` a `MainWindow` (ver §15.1), así que los botones funcionan en la build completa; en cliente son `None` y quedan ocultos. En la 1.2.0 las palabras de la semilla ya tienen español, por lo que este flujo es opcional.

### 10.3 Conjugación

Ficha de palabra → `PanelConjugacion` → `ServicioConjugacionVerbal.obtener(conn, word_id, verbo, ...)` → caché BD → si falta, motor determinista → guardar; si el usuario pulsa **Ollama**: hilo Qt + `conjugar_con_reintentos` → guardar y repintar.

### 10.4 Diccionario / Kanji / Frases / Listas

- **Diccionario**: consultas parametrizadas por `INSTR` sobre `texto`/`lectura_kana`/`significado_en`, orden por longitud y relevancia, paginado con «Mostrar más».
- **Kanji**: `kanji` + `word_kanji` + `kanjivg` opcional (búsqueda en línea solo en build completa).
- **Frases**: alta/edición de `oraciones` con etiquetas y ligado automático a `word` (ver §15.4).
- **Listas**: CRUD de `lista` + `lista_word` (+ `oracion_lista`); se siembran con las listas JLPT al cargar datos.

---

## 11. Scripts de utilidad

### 11.1 `scripts/cargar_datos.py`

```
python scripts\cargar_datos.py [--no-download] [--jmdict PATH] [--jlpt-dir data\jlpt]
                               [--only-es] [--sobreescribir-es] [--full-preguntas]
```

- Descarga `JMdict.gz` y `kanjidic2.xml.gz` desde `https://www.edrdg.org/pub/Nihongo/...` a `data/raw/`.
- `parse_jmdict_stream`: lee el XML comprimido por streaming (parser `iterparse`) e inserta `word`, `word_part`, `kanji`, `word_kanji`.
- `cargar_kanjidic(conn)`: llena `kanji` (trazos, grado, lectura, jlpt mapeado desde la escala antigua de kanjidic2 a la moderna: `_JLPT_MAP = {"4": 5, "3": 4, "2": 3, "1": 2}` → antiguo N4→5, N3→4, N2→3, N1→2).
- `cargar_listas_jlpt(conn, jlpt_dir, ...)`: lee `N1.csv..N5.csv`, fija `word.jlpt`, crea/actualiza las listas «JLPT Nx» + tag + `word_tag`.
- `glosas_idioma(elem, idioma)`: extiende la glosa JMdict en el idioma pedido (con namespace `xml:lang`).
- `actualizar_glosas_es`: rellena/sobrescribe `significado_es` desde glosas `spa` de JMdict (solo si tiene sentido, sin tocar revisiones manuales salvo `--sobreescribir-es`); nunca escribe textos inventados.
- `loader()` / helpers internos con `tqdm`.

### 11.2 `scripts/conjugar_verbos.py`

```
python scripts\conjugar_verbos.py 書く [--lectura かく] [--tipo v5k] [--significado "escribir"]
                                     [--json] [--todos] [--limite 50] [--refrescar] [--sin-guardar]
```

- Modo determinista (sin Ollama): busca en `word` o en todos los verbos (`--todos`), conjuga con la fachada y guarda en BD (o `--sin-guardar`).
- Salida legible o JSON (`--json`).

### 11.3 `scripts/ingerir_wiktionary.py`

```
python scripts\ingerir_wiktionary.py --dump ruta.jsonl[.gz] [--limit 5000] [--solo-gairaigo]
```

- `init_db()` + `IngestaWiktionary.ingerir(dump_path, limite)` (fuente `wiktionary`) y `resolver_gairaigo(conn)` (fuente `katakana_en`). Idempotente.

### 11.4 `scripts/construir_exe.py` — ver §12.

---

## 12. Empaquetado (PyInstaller / Nuitka)

`scripts/construir_exe.py` unifica dos perfiles y dos backends:

```
python scripts\construir_exe.py [ --perfil desarrollo|cliente | --cliente ]
                               [ --backend pyinstaller|nuitka ]
                               [ --modo onedir|onefile ]
                               [ --consola ] [ --sin-db ] [ --db RUTA ]
                               [ --incluir-modelos ] [ --upx ] [ --firmar ]
                               [ --dry-run ] [ --verificar ]
```

- **Perfil desarrollo**: incluye los servicios de traducción (opcionales) y el manifiesto de modelos; en el primer arranque descarga MarianMT si falta.
- **Perfil cliente**: `modo_cliente.flag` en la raíz de recursos; excluye además `requests`, `tqdm`, `numpy` y los nombres heredados `argostranslate`/`deep_translator` (ya no son dependencias activas). No descarga modelos ni muestra la barra de pendientes.
- **`EXCLUIR_COMUN`**: `tkinter`, `matplotlib`, `IPython`, `pytest`, `sudachipy`/`sudachidicts`, `transformers`, `torch`, `huggingface_hub` y la pila Qt no usada (WebEngine, Quick/QML, 3D, Multimedia, Charts, DataVisualization, Pdf, Sql, Test, Designer).
- **Backend PyInstaller**: `--onedir` por defecto (o `--onefile`), `--noupx` por defecto, `--add-data` con separador `;` (Windows) para `app/ui/assets`, `art/Logo_日本語.png`, `app/data/esquema.sql`, `THIRD_PARTY_NOTICES.md`, `build_info.json`, semilla, `empaquetado.flag`, `modelos_manifest.json` y el flag de cliente. `preparar_recursos()` genera `build_info.json` con `app.version.VERSION`, perfil, backend, fecha UTC y commit corto (`git rev-parse`); ambos backends lo empaquetan y el manifiesto registra la versión.
- **Backend Nuitka**: sintaxis `--opcion=valor` (obligatoria en Nuitka 4.x): `--mode=standalone`, `--enable-plugins=pyside6`, `--output-dir=`, `--output-filename=`, `--output-folder-name=`, `--include-data-dir=` y `--include-data-files=` (plural), `--windows-console-mode=disable` y `--nofollow-import-to=` para las exclusiones. Solo `onedir` (en `onefile` los recursos se extraen a una ruta temporal). Requiere compilador C; con `--assume-yes-for-downloads` Nuitka puede descargar uno compatible.
- `preparar_semilla()`: `PRAGMA wal_checkpoint(TRUNCATE)` + gzip nivel 6 → `build_seed/nihongo_lab.db.gz` (~52,7 MB en 1.2.0, con 0 pendientes); se registra `sha256` en `manifiesto_<perfil>.json`. La semilla y la BD están ignoradas por git: se generan en local y se adjuntan al Release, no al repositorio.
- `empaquetado.flag`: marcador leído por `app/entorno.py::es_frozen()`, necesario porque Nuitka no define `sys.frozen`.
- Salidas: `dist\Nihongo Lab\Nihongo Lab.exe` y `dist\Nihongo Lab Cliente\Nihongo Lab Cliente.exe` (o directamente en `dist\` con `--modo onefile`).

### Modelos y primera carga

`app/services/modelos_offline.py` define el manifiesto (revisión fija `5bc4493…` de `Helsinki-NLP/opus-mt-en-es`), descarga secuencial con `urllib`, reintentos, `.part` atómicos y un `estado.json` con tamaños y SHA-256. Si `transformers` ya descargó el modelo, `adoptar_cache_hf()` localiza el snapshot en `HF_HOME`/`HF_HUB_CACHE`/`~/.cache/huggingface/hub`, verifica los archivos y reutiliza esa ruta sin copiar los 300 MB (`origen: hf_cache` en el marcador). `app/ui/modelos_inicio.py` muestra el progreso sin importar `torch`; `TraductorMarian._ruta_modelo()` usa la ruta adoptada o local y cae al id de Hugging Face si no existe. `scripts/preparar_modelos.py --verificar` adopta y valida la caché existente.

### Antivirus y verificación en máquina limpia

`onedir` + sin UPX + sin ofuscación + sin `ajustes.json` empaquetado reducen los falsos positivos; `--firmar` usa `signtool` con `NIHONGO_CERT_SHA1`. `run_app.py --verificar` genera un informe JSON (también en `verificacion.json`, porque en builds `--windowed` `sys.stdout` es `None`). `scripts/verificar_paquete.py` lo ejecuta con `NIHONGO_DATOS` temporal y variables de entorno limpias y valida semilla, esquema, recursos (incluidos logo, avisos y `build_info.json`), PySide6 y perfil. `tests/test_empaquetado.py` cubre semilla, argumentos de ambos backends, marcador de entorno y modo cliente sin red; `tests/test_about_dialog.py` cubre los créditos y el diagnóstico; `tests/test_traduccion_pendiente_ui.py` cubre el contador/progreso/detener del botón MarianMT.

---

## 13. Pruebas

Suite en `tests/` con pytest. `conftest.py` añade la raíz a `sys.path` y expone `crear_base_temporal(ruta)` (BD temporal con `esquema.sql` completo, `row_factory=sqlite3.Row`).

| Fixture | Descripción |
| --- | --- |
| `crear_base_temporal` | BD SQLite en `tmp_path` con esquema completo. |

Casos por archivo:

| Archivo | Cubre |
| --- | --- |
| `test_about_dialog.py` | Créditos con fuentes/licencias/IA/privacidad; diagnóstico sin clave DeepL; cliente sin conexiones; apertura desde Ajustes; etiqueta con `build_info`. |
| `test_conjugaciones.py` | Casos deterministas parametrizados (verbo, lectura, tipo, esperado); ある supletivo; raíces de 来る; clasificación por tipo+heurística; alias `VerbConjugationService`; español conjugado y primer sentido; todas las formas con rōmaji y español; caché que no duplica; guardado idempotente; borrado; normalización Ollama sin red. |
| `test_control_traduccion.py` | Prioridad manual>deepl; prioridad deepl>ollama>marian; pipeline MarianMT por lotes; división de lote de Ollama ante JSON inválido; cuota DeepL bloquea; `traducir_prioritaria` en hilo; `cancelar` detiene pipelines; `estado_modelos` sin bloquear; modo cliente bloquea operaciones. |
| `test_empaquetado.py` | Semilla comprimida, argumentos PyInstaller/Nuitka, exclusión de red en cliente, manifiesto con SHA-256, marcador frozen, adopción de caché HF y parseo de `--verificar`. |
| `test_guardado_edicion.py` | Persistencia de ediciones de palabras y campos relacionados. |
| `test_ingesta_wiktionary.py` | Rellena vacíos y no pisa manuales; `resolver_gairaigo` traduce katakana; `es_katakana`. |
| `test_migraciones.py` | Migración agrega columnas y es idempotente. |
| `test_refinador_ollama.py` | Parseo JSON con bloques/ruido; JSON inválido; prompt por categoría; lote que se divide a la mitad al fallar; palabra individual. |
| `test_regresiones_crashes.py` | Regresiones de interfaz y arranque que antes provocaban fallos. |
| `test_traduccion_deepl.py` | Bloquea al agotar cuota; registra consumo y guarda; no pisa manual pero consume. |
| `test_traduccion_marian.py` | Traduce pendientes y respeta manuales; usa caché sin recalcular. |
| `test_traduccion_pendiente_ui.py` | Contador, progreso, cancelación y conexión de la barra de MarianMT. |
| `test_ui_precision.py` | `categoria_sugerida_por_tipo_y_texto` (categoría para refinado). |

Ejecutar: `python -m pytest -q` (desde la raíz del proyecto, con el `.venv` activado). En 1.2.0: **76 pruebas, todas pasan**.

---

## 14. Modo cliente vs. modo completo

| Capacidad | Completo | Cliente |
| --- | --- | --- |
| Glosas ES de la semilla 1.2.0 | Sí (218.876; 0 pendientes) | Sí (misma semilla) |
| Botón «Traducir pendientes» y barra de progreso | Sí | No (oculto) |
| Motores MarianMT/Ollama/DeepL | Sí, opcionales | No (bibliotecas excluidas) |
| Conjugación con respaldo Ollama | Sí | Solo determinista (`permitir_ia` = `not en_modo_cliente()`) |
| Búsqueda en línea de KanjiVG | Sí | No |
| Red en general | requests disponible | requests **excluido** |
| `modo_cliente.flag` | No | Creado durante el build |

El flag de modo cliente se detecta con `en_modo_cliente()` y se propaga a los servicios (`ControlTraduccion._permitido()`, `ServicioConjugacionVerbal.permitir_ia`), que devuelven estado «Servicios no disponibles» y no emiten peticiones.

---

## 15. Notas de mantenimiento

Incoherencias/legado observados al documentar. Se documentan **tal cual** están en el código, sin modificarlo.

### 15.1 Cableado de `MainWindow` (resuelto)

 Antes el control llegaba como `translator_service` y `self.control_traduccion` quedaba `None`. El código actual usa una única firma:

```python
# app/main.py (arranque normal)
MainWindow(db_conn, control_traduccion)
# app/ui/main_window.py
def __init__(self, db_conn, control_traduccion=None):
    self.control_traduccion = control_traduccion
```

Por tanto las señales de traducción, la fila de precisión de las fichas y los botones por lotes de Ajustes/Diccionario funcionan en la build completa; en la versión cliente `control_traduccion` es `None` y esos controles quedan ocultos o desactivados.

### 15.2 Check «traducción automática» y API legada

El check de Ajustes ya no llama a los métodos inexistentes `activar_traduccion_masiva`/`desactivar_traduccion_masiva` del diseño original: usa `lanzar_marianmt(limite=0)` / `cancelar()`. El diseño antiguo preveía un `TraductorFondo` que ya no existe en `app/services`.

### 15.3 Legado de traducción (documentación histórica)

Los prompts de diseño y `Requerimientos.md` describen un respaldo con `argostranslate` / `deep-translator` y un `TraductorFondo` que ya no existen. El flujo activo es `TraductorMarian` + `ControlTraduccion`, con Ollama y DeepL como refinos opcionales; el único consumidor de `traduccion_cache` es MarianMT. El README y esta guía ya reflejan el estado real.

### 15.4 Segmentación de frases (simplificada)

`phrases_view._link_words` liga palabras con `INSTR` (substring) sobre `word.texto` y `word.lectura_kana`, sin análisis morfológico. El prompt `docs/prompt_conjugaciones_y_frases.md` proponía SudachiPy + tabla `oracion_token` para tokens no resueltos; hoy no existe `oracion_token` y SudachiPy **se excluye del empaquetado**. Las relaciones `oracion_word` guardan `forma_observada`, `lectura_observada`, `lema`, `origen_relacion`, `confianza` (columnas ya presentes).

### 15.5 Fuentes de la UI

`app/ui/widgets/cards.py` referencia las familias `Klee One`, `Yuji Syuku`, `Noto Serif JP`, `Noto Sans JP`. Estas fuentes **no van empaquetadas** en `assets` (solo hay SVG de spinboxes): se confía en que estén instaladas en el sistema (o en segundas familias del stack). Para resultados consistentes al distribuir, convendría incrustarlas o fijar un fallback sólido.

### 15.6 Semilla y tamaño

En 1.2.0, `nihongo_lab.db` en desarrollo ≈ 150 MB y `build_seed/nihongo_lab.db.gz` ≈ 52,7 MB (el crecimiento respecto a la documentación anterior viene de las 182.495 traducciones MarianMT ya aplicadas). El primer arranque con un `.exe` recién construido descomprime/restaura la semilla automáticamente (`_copia_semilla`). Ni la BD ni la semilla están en git: se reconstruyen en local y se distribuyen con el Release (ver §17).

---

## 16. Atribuciones y créditos

La lista completa y legible para el usuario se reparte entre cuatro sitios, que
deben mantenerse sincronizados: `THIRD_PARTY_NOTICES.md` (fuente canónica, se
empaqueta en la build), el diálogo `AboutDialog` (pestañas «Resumen», «Datos y
licencias», «Traducción e IA», «Privacidad» y «Avisos»), el README y
`GUIA_DESARROLLO.md`.

| Recurso | Licencia / condición | Uso |
| --- | --- | --- |
| JMdict y KANJIDIC2 (EDRDG) | CC BY-SA 3.0 | Vocabulario, kanji, lecturas y glosas |
| JmdictFurigana | CC BY-SA (derivado de JMdict) | Desglose kanji/furigana |
| Wikcionario (`kaikki.org/wiktextract`) | CC BY-SA 3.0 | Definiciones ES de la ingesta local |
| Tatoeba | CC BY 2.0 FR | Frases de ejemplo |
| KanjiVG | CC BY-SA 3.0 | SVG de trazos |
| Listas JLPT `data/jlpt/N?.csv` | Curadas para el proyecto; **no oficiales** | Niveles y listas N5–N1 |
| Klee One, Yuji Syuku, Noto Sans/Serif JP | SIL OFL 1.1 | Tipografía de la UI (no empaquetada) |
| `Helsinki-NLP/opus-mt-en-es` | Apache-2.0 en el manifiesto; corpus OPUS CC-BY-4.0 | MarianMT EN→ES: 182.495 glosas de la semilla 1.2.0 |
| Ollama / `qwen2.5:7b` | MIT / Apache-2.0 | Refinado local opcional |
| DeepL API | Servicio propietario, clave y cuota del usuario | Re-traducción bajo demanda |
| PySide6, pykakasi, jaconv, requests, tqdm, transformers, torch, sentencepiece, deepl | Ver `THIRD_PARTY_NOTICES.md` | Dependencias |
| Código de Nihongo Lab | MIT, © 2026 Jesús Hernández (Gomilo99) / «Yisus H» | Aplicación |

El diálogo también muestra el logotipo y los enlaces al repositorio, las incidencias y la documentación.

### 16.1 Privacidad y diagnóstico

No hay telemetría. La versión cliente no abre conexiones. La build completa
solo contacta con Hugging Face cuando se prepara/usa MarianMT para entradas
nuevas, con Ollama en `localhost` y con DeepL cuando el usuario pulsa los
controles correspondientes. Los datos se guardan en `nihongo_lab.db` y
`ajustes.json`; la clave de DeepL no se empaqueta y `AboutDialog.diagnostico()`
informa solo de si está configurada, nunca de su valor.

**Disclaimer:** las glosas MarianMT son traducciones automáticas no revisadas
(`revisada = 0` en la semilla 1.2.0). La aplicación es una ayuda para el
estudio, no una fuente lingüística definitiva; los significados deben
contrastarse con diccionarios y materiales oficiales antes de usarlos en
contextos importantes. Las traducciones manuales y marcadas como revisadas se
respetan y nunca se sobrescriben.

---

## 17. Estado 1.2.0: traducción completada y publicación

### 17.1 Base distribuida

| Dato | Valor observado en la BD local 1.2.0 |
| --- | ---: |
| Palabras (`word`) | 218.876 |
| Con `significado_en` | 218.876 |
| Con `significado_es` | 218.876 |
| Pendientes EN → ES | 0 |
| `fuente_es = 'marianmt'` | 182.495 |
| `fuente_es = 'jmdict'` | 34.308 |
| `fuente_es = 'traduccion_auto_fondo'` | 2.054 |
| Manual / `traduccion_auto` / DeepL | 7 / 7 / 5 |
| Marcadas `revisada = 1` | 0 |

La semilla `build_seed/nihongo_lab.db.gz` refleja exactamente esos recuentos. No está versionada: se genera desde la BD local con `preparar_semilla()` y se empaqueta en el cliente y en la build completa. Un `git clone` **no** incluye las traducciones; para replicarlas, reutiliza la semilla del Release o ejecuta el pipeline de MarianMT hasta 0 pendientes antes de construir (ver `GUIA_DESARROLLO.md` §2 y §6).

### 17.2 Versión y Release

`app/version.py` es la única fuente de `VERSION = "1.2.0"`; `build_info.json`, el manifiesto, la barra lateral, «Acerca de» y `--verificar` lo propagan. El tag `v1.2.0` está subido, pero no existe un Release con artefactos. La publicación real consiste en adjuntar al Release de GitHub los ZIP de `dist\Nihongo Lab Cliente\` y `dist\Nihongo Lab\`, los manifiestos SHA-256 y opcionalmente la semilla; el procedimiento completo está en `GUIA_DESARROLLO.md` §11.

### 17.3 Verificación rápida antes de publicar

```powershell
python -m pytest -q              # 76 passed
python run_app.py --verificar
python scripts\construir_exe.py --cliente --verificar
python scripts\verificar_paquete.py --perfil cliente
```

---

*Documento mantenido a mano; se revisa frente al código y la base local siempre que cambie el comportamiento.*
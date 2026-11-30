# Prompt de implementación: traducción híbrida y refinería de matices (japonés → español)

> **Nota de estado (1.2.0):** este prompt es el diseño original y se conserva como referencia histórica. La implementación vigente ya completó la traducción de las glosas **inglés → español**: 218.876 palabras con `significado_es`, 182.495 con `fuente_es = 'marianmt'` y 0 pendientes. No existe `TraductorFondo` ni respaldo Argos/`deep-translator`; el flujo activo es `TraductorMarian` + `ControlTraduccion`, con Ollama y DeepL opcionales. Estado real y disclaimer en [README.md](../README.md) y [DOCUMENTACION_TECNICA.md](DOCUMENTACION_TECNICA.md)

Actúa como ingeniero senior de Python, SQLite y PySide6 dentro de este repositorio (Nihongo Lab). Implementa un módulo de traducción híbrido, desacoplado y por capas para completar el español de las entradas de `word` (diccionario JP→ES de ~200.000 filas). Debe ser offline-first, no bloquear la interfaz y encajar con la arquitectura existente sin duplicar responsabilidades.

## Ajuste obligatorio a la arquitectura del proyecto

Antes de escribir código, inspecciona y respeta estos puntos:

- **Capas**: acceso a datos en `app/data`, lógica en `app/services`, interfaz en `app/ui/widgets`. No metas SQL en las vistas ni código de red en los widgets.
- **Base de datos**: usa solo `app/data/db.py` (`get_connection`, `init_db`, `_migrate`, `_column_exists`, `PRAGMAS`). La base es SQLite (`nihongo_lab.db` en la raíz). Descarta PostgreSQL: no está en el stack.
- **Idioma del dominio**: nombres de tablas, columnas y valores en español, como el resto del esquema (`significado_es`, `fuente_es`, `fecha_creacion`…). No introduzcas columnas nuevas en inglés.
- **Servicio base existente**: `app/services/traduccion.py` define `TraductorFondo(QObject)` con señales Qt (`progreso`, `traduccion_actualizada`, `error`) y un worker en hilo. Reutiliza este patrón (hilo + señales) para los pipelines largos; no bloquees el hilo de Qt.
- **Migraciones idempotentes**: amplía `_migrate` en `app/data/db.py` comprobando columnas/tablas antes de crearlas. Refleja cualquier cambio también en `app/data/esquema.sql`.
- **Offline-first**: la app debe seguir funcionando sin red y sin los modelos pesados. Ninguna dependencia nueva (MarianMT, Ollama, DeepL) puede ser obligatoria para arrancar.
- **Tipado y estilo**: Python 3.11, type hints, docstrings en español, consultas parametrizadas y transacciones. Pruebas con `pytest` para los servicios críticos.
- **No inventes datos**: si una traducción o matiz no se puede obtener, deja el campo vacío o marca la entrada como pendiente; nunca rellenes con texto ficticio.

## Mapeo de nombres (prompt original → convención del proyecto)

| Original | Adaptado a este repositorio |
| --- | --- |
| `DataIngestionService` | `app/services/ingesta_wiktionary.py` → `IngestaWiktionary` |
| `MarianMTService` | `app/services/traduccion_marian.py` → `TraductorMarian` |
| `OllamaRefinerService` | `app/services/refinador_ollama.py` → `RefinadorOllama` |
| `DeepLService` | `app/services/traduccion_deepl.py` → `TraductorDeepL` |
| `TranslationController` | `app/services/control_traduccion.py` → `ControlTraduccion` (coordina los anteriores y convive con `TraductorFondo`) |
| `spanish_definition` | `significado_es` (ya existe) |
| `translation_source` | `fuente_es` (ya existe) |
| `nuances` | `matices` (nueva) |
| `is_reviewed` | `revisada` (nueva) |
| `updated_at` | `actualizado_en` (nueva) |

Valores admitidos en `word.fuente_es`: `'jmdict'`, `'wiktionary'`, `'katakana_en'`, `'marianmt'`, `'ollama'`, `'deepl'`, `'traduccion_auto'`, `'manual'`.

## 1. Ingesta y etapas previas — `IngestaWiktionary`

- Extrae definiciones del volcado local de Wikcionario/Diccionario en español (kaikki.org JSONL o `wiktextract`; elige la opción reproducible y offline, documenta cuál y añade la atribución CC BY-SA en «Acerca de»). Mapea kanji/kana contra `word.texto` y `word.lectura_kana` e inserta traducciones directas en `significado_es` con `fuente_es = 'wiktionary'`.
- Detecta palabras en katakana (gairaigo) y resuelve su equivalente español desde su definición base en inglés, sin LLM. Guarda `fuente_es = 'katakana_en'`.
- Todo el proceso debe ser idempotente: no sobrescribe `significado_es` manuales ni traducciones ya revisadas.
- API mínima: `ingerir_wiktionary(ruta_dump: Path, limite: int = 0) -> int` y `resolver_gairaigo(conn) -> int`.

## 2. Traducción base rápida — `TraductorMarian`

- Carga local del modelo `Helsinki-NLP/opus-mt-en-es` con `transformers` y `torch` (import diferido y tolerante a fallos; si no está instalado, el servicio queda inactivo y avisa, no revienta).
- Procesamiento por lotes con tamaño configurable (`tamano_lote: int = 64`), con soporte CPU/GPU.
- Traduce siempre desde `significado_en` ya existente hacia español; nunca encadenes japonés→inglés→español.
- Escribe `significado_es` y `fuente_es = 'marianmt'`, respetando `traduccion_cache` (`texto_en` → `texto_es`, tiene prioridad para no recalcular).
- API mínima: `traducir_pendientes(limite: int = 1000, tamano_lote: int = 64) -> int`.

## 3. Refinamiento y matices — `RefinadorOllama`

- Conecta con Ollama en `localhost` ejecutando `qwen2.5:7b` con `context_length=16384`, vía HTTP (usa `requests`; no añadas un SDK si no hace falta).
- Procesamiento por lotes categorizados: arma arrays JSON de 50 a 100 palabras por petición.
- Estrategia de prompt según la categoría del lote:
  - `verbos`: extraer transitividad y tipo de verbo.
  - `idiomas_expresiones`: traducir el significado retórico/cultural.
  - `culturales`: definiciones breves con contexto.
  - `onomatopeyas`: clasificar sensación/sonido.
- Exige salida estrictamente en JSON válido. Si el parseo falla, aplica *fallback* dividiendo el lote a la mitad de forma recursiva.
- Guarda el resultado en `significado_es`/`matices` con `fuente_es = 'ollama'`.
- Manejo de errores: reintentos con retroceso exponencial para timeouts y errores HTTP; nunca dejes el hilo colgado.
- API mínima: `refinar_lote(categoria: str, tamano_lote: int = 50) -> int` y `refinar_palabra(word_id: int, categoria: str) -> bool`.

## 4. Re-traducción de precisión — `TraductorDeepL`

- Integra `deepl` (API Free, límite de 500.000 caracteres/mes).
- Controla la cuota consumida: crea una tabla `deepl_uso (fecha TEXT PRIMARY KEY, caracteres INTEGER NOT NULL DEFAULT 0)` en `esquema.sql` + migración idempotente, y consúltala antes de cada llamada. Si se supera la cuota, rechaza la operación con un mensaje claro en español.
- Úsalo **solo** para re-traducción manual bajo demanda desde la UI o para el lote prioritario de expresiones de alta frecuencia (JLPT N5/N4). No lo uses en pipelines masivos.
- Reintentos con retroceso exponencial y manejo de `QuotaExceededError`/`ConnectionException`.
- API mínima: `retraducir_palabra(word_id: int) -> bool` y `caracteres_restantes() -> int`.

## 5. Control y modularidad — `ControlTraduccion`

Coordina los servicios anteriores y es el único punto de entrada para la UI. Convive con el `TraductorFondo` actual (Argos/deep-translator) sin reemplazarlo; queda como coordinador de los pipelines nuevos.

- Métodos individuales:
  - `retranslate_word_deepl(word_id: int) -> bool`
  - `retranslate_word_ollama(word_id: int, categoria: str) -> bool`
- Métodos por lotes (trabajos batch):
  - `run_marianmt_pipeline(limite: int = 1000) -> int`
  - `run_ollama_batch_pipeline(categoria: str, tamano_lote: int = 50) -> int`
- Emite señales Qt de `progreso(int, int)`, `traduccion_actualizada(int, str)` y `error(str)` para que `main_window.py` y `detail_card.py` las consuman igual que hoy.
- Los pipelines largos corren en un `QThread`/hilo propio con cancelación y barra de progreso.

## Modelo de datos

Amplía `word` (solo lo necesario, con migración idempotente):

- `matices TEXT` — matices culturales/retóricos devueltos por Ollama.
- `revisada BOOLEAN DEFAULT 0` — marca de revisión humana.
- `actualizado_en DATETIME` — timestamp de la última traducción o refinamiento.

Reutiliza `significado_es` y `fuente_es` en lugar de crear columnas nuevas. Añade los índices que hagan falta para seleccionar pendientes de forma barata (p. ej. uno parcial sobre `fuente_es`/`revisada`).

Reglas de prioridad al escribir: `manual` > `deepl` > `ollama` > traducciones previas. Nunca sobrescribas `significado_es` con `fuente_es = 'manual'` ni filas con `revisada = 1`.

## Integración con la aplicación

- En `app/main.py`, instancia `ControlTraduccion` con la conexión y el `db_path` y pásalo a `MainWindow`, junto al `TraductorFondo` existente.
- En `detail_card.py`, admite los botones de re-traducción (DeepL/Ollama) cuando el servicio esté disponible; si no hay red o modelo, ocúltalos o deshabilítalos con un mensaje en español.
- En ajustes, muestra cuota de DeepL y estado de los modelos (MarianMT cargado, Ollama accesible), sin bloquear la UI.
- Ejecuta la traducción masiva en worker de Qt y actualiza las tarjetas por señales.

## Dependencias

Añade a `requirements.txt` solo lo imprescindible y documenta las pesadas como opcionales (comentario o extra), para que la app siga instalándose y arrancando sin GPU ni modelos:

- `transformers`, `torch`, `sentencepiece` (MarianMT, opcional)
- `deepl` (DeepL, opcional)
- `requests` ya está disponible (Ollama)

## Pruebas requeridas (sin red, con dobles/stubs)

1. La ingesta no sobrescribe `significado_es` manuales ni `revisada = 1`.
2. MarianMT respeta `traduccion_cache` y no recalcula entradas ya traducidas.
3. El parseo de JSON de Ollama divide el lote a la mitad ante respuesta inválida.
4. `TraductorDeepL` bloquea la llamada y avisa cuando la cuota del mes se agota.
5. `ControlTraduccion` selecciona correctamente las filas pendientes y respeta la prioridad de fuentes.
6. Las migraciones son idempotentes al ejecutar `init_db()` dos veces.

Ejecuta `python -m compileall app scripts` y la suite focalizada. Resume los cambios, las migraciones aplicadas, las dependencias añadidas y las que quedan como opcionales.

Antes de editar, inspecciona `app/data/db.py`, `app/data/esquema.sql`, `app/services/traduccion.py`, `app/ui/main_window.py` y `app/ui/widgets/detail_card.py`. Mantén los nombres de campos, señales y estilos existentes salvo que una migración justifique el cambio.

## Forma de trabajo

Trabaja por fases y detente al final de cada una para que pueda probarla:

- **Fase 1**: migraciones (`matices`, `revisada`, `actualizado_en`, `deepl_uso`) y `IngestaWiktionary`, probada desde consola.
- **Fase 2**: `TraductorMarian` con batching y selección de pendientes.
- **Fase 3**: `RefinadorOllama` con lotes categorizados y fallback por MITAD.
- **Fase 4**: `TraductorDeepL` con control de cuota.
- **Fase 5**: `ControlTraduccion`, integración con la UI y pruebas.

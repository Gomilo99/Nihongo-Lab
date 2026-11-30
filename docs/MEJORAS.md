# Mejoras propuestas para Nihongo Lab

> **Documento de análisis y hoja de ruta.**  
> Base analizada: **Nihongo Lab v1.2.0** (`app/version.py`), esquema SQLite de `app/data/esquema.sql` y semilla `nihongo_lab.db` del repositorio.  
> Fecha del análisis: **29/11/2026**.  
> Objetivo: convertir la lista inicial de ideas en propuestas accionables, con estado actual, alcance, consideraciones técnicas, riesgos y criterios de aceptación.

---

## Índice

1. [Resumen ejecutivo](#1-resumen-ejecutivo)
2. [Cómo leer las prioridades](#2-cómo-leer-las-prioridades)
3. [Diagnóstico: qué existe y qué falta](#3-diagnóstico-qué-existe-y-qué-falta)
4. [Mejora 1 — Modo Práctica](#4-mejora-1--modo-práctica)
5. [Mejora 2 — Filtros avanzados del Aleatorizador](#5-mejora-2--filtros-avanzados-del-aleatorizador)
6. [Mejora 3 — Interfaz y multimedia](#6-mejora-3--interfaz-y-multimedia)
7. [Mejora 4 — Importación, exportación y copias de seguridad](#7-mejora-4--importación-exportación-y-copias-de-seguridad)
8. [Ideas adicionales](#8-ideas-adicionales)
9. [Habilitadores técnicos](#9-habilitadores-técnicos)
10. [Hoja de ruta sugerida](#10-hoja-de-ruta-sugerida)
11. [Tabla resumen](#11-tabla-resumen)
12. [Decisiones abiertas](#12-decisiones-abiertas)
13. [Anexos técnicos](#13-anexos-técnicos)

---

## 1. Resumen ejecutivo

El proyecto ya tiene una base sólida: diccionario JMdict completo, kanji, listas, frases, conjugaciones, traducción híbrida y una interfaz con temas. Las mejoras solicitadas no son “pantallas sueltas”: **el modo Práctica es la pieza que cierra el ciclo de estudio** (descubrir palabras → usarlas → repasarlas) y hoy es un botón sin destino.

El análisis detecta tres hallazgos que condicionan casi todo:

1. **La tabla `progreso` existe pero está vacía y no tiene las columnas necesarias** para un SRS real (`repasos`, `aciertos`, `racha`, `nivel_dominio`, `proximo_repaso`). Hay que migrarla antes de prometer flashcards.
2. **`word_part` existe pero apenas tiene datos** (3 filas en la semilla) y la ficha no la muestra. El desglose furigana requiere *backfill* y un render propio, no solo un `QLabel`.
3. **El tipo gramatical no está normalizado**: `word.tipo` guarda la cadena POS cruda de JMdict (`"Godan verb with 'ru' ending"`, `"noun (common) (futsuumeishi)"`…). Un filtro por “verbos ichidan” necesita una capa de normalización, no un `LIKE` improvisado.

Además, el 96 % de las palabras de la semilla **no tienen nivel JLPT** (`210.621` de `218.876`), así que los filtros por nivel deben explicar esa limitación en la interfaz en lugar de devolver resultados vacíos sin contexto.

**Orden recomendado:** primero los habilitadores (estado de sesión, migración de progreso, normalización de tipos, tokenizador), después Práctica/SRS, luego filtros del Aleatorizador, después interfaz/multimedia y, por último, importación/backup y las ideas adicionales.

---

## 2. Cómo leer las prioridades

| Nivel | Significado | Criterio |
|---|---|---|
| **P0** | Bloqueante o flujo roto | Hay un botón/requisito que hoy no funciona o impide completar el ciclo de estudio. |
| **P1** | Alto valor, siguiente iteración | Mejora clara de uso diario, con dependencias manejables. |
| **P2** | Deseable | Aporta calidad o comodidad, pero la app es usable sin ello. |
| **P3** | Exploratorio | Idea con potencial, requiere validación o tiene coste alto. |

| Esfuerzo | Orden de magnitud (1 desarrollador) |
|---|---|
| **S** | ≤ 1 día |
| **M** | 2–4 días |
| **L** | 1–2 semanas |
| **XL** | Más de 2 semanas / rediseño |

Las estimaciones son orientativas y no incluyen pruebas manuales extensas ni empaquetado.

---

## 3. Diagnóstico: qué existe y qué falta

| Capacidad | Estado actual | Evidencia / consecuencia |
|---|---|---|
| Botón “Práctica” | Existe en la barra lateral, pero **no tiene vista** | `app/ui/widgets/sidebar.py` incluye `practice`; `MainWindow._section_views` no lo mapea y `navigate()` vuelve a la sección anterior. |
| Taller de redacción | No existe | No hay `practice_view.py` ni servicio de práctica. |
| Verificación morfológica | No existe | `phrases_view._link_words` usa `INSTR` (subcadena), no analiza conjugaciones. |
| Historial de oraciones | Tablas `oracion` / `oracion_word` | Se guardan frases manuales; no hay flujo de práctica ni traducción obligatoria. |
| Progreso / SRS | Tabla `progreso` creada, **0 filas** y columnas insuficientes | Solo `veces_vista`, `ultima_vez`, `dificultad`; no hay `proximo_repaso` ni dominio. |
| Flashcards | No existen | No hay vista ni lógica de repaso. |
| Filtro por tipo | No existe en el Aleatorizador | El Diccionario filtra por `tipo` exacto, pero el Aleatorizador solo filtra por JLPT. |
| Filtro por lista | No existe en el Aleatorizador | Las listas se ven en `ListsView`, pero no alimentan la tanda aleatoria. |
| “Excluir dominadas” | No existe | No hay definición de “dominada” ni uso de `progreso` al generar. |
| Desglose furigana | Tabla `word_part` existe, **3 filas** y sin uso en la ficha | `AddWordDialog` la rellena solo al guardar; la ficha muestra texto plano. |
| TTS / pronunciación | No existe | No se usa `QtTextToSpeech` ni `pyttsx3`; `QtMultimedia` está excluido del build. |
| Atajos | Solo `Ctrl+E` | `detail_card.py` y `dictionary_view.py`. No hay Espacio, `Ctrl+F` ni `Ctrl+N`. |
| Importación de vocabulario | Solo scripts de desarrollo | `scripts/cargar_datos.py` importa JMdict/KANJIDIC2, no listas de usuario. |
| Exportación / backup | No existe en la interfaz | La base completa pesa ~122–150 MB e incluye el diccionario maestro. |
| Búsqueda | `LIKE '%texto%'` | Sin FTS; con 218.876 palabras funciona para límites pequeños, pero no escala para conteos/orden global. |
| Tipos gramaticales | Cadena POS cruda de JMdict | Ej.: `"Ichidan verb"`, `"Godan verb with 'su' ending"`, `"adjectival nouns..."`. |
| Niveles JLPT | 96 % sin nivel | `210.621` palabras con `jlpt = NULL`; los filtros deben informar, no inventar. |
| Fuentes japonesas | Referenciadas pero **no empaquetadas** | `cards.py` usa Klee One / Noto; `app/ui/assets` solo contiene SVG de spinboxes. |
| KanjiVG | Columna `kanji.svg_kanjivg` existe, **0 filas** | No hay orden de trazos ni SVG en la ficha de kanji. |
| Geometría de ventana | No se guarda | `MainWindow` fija `resize(1100, 700)`, pero no persiste tamaño/posición. |
| Gestión de listas/tags | Solo creación | No hay renombrar, eliminar, fusionar, recolorear ni quitar palabras. |
| Frases en listas | Tabla `oracion_lista` existe, sin UI | Solo se usa en la deduplicación de `db.py`. |
| Historial de búsqueda | Tabla `historial_busqueda` | Se registra y se usa para ordenar, pero no hay vista de “recientes”. |

> **Nota de nomenclatura:** el enunciado original habla de `sentence` / `sentence_word`; en este proyecto las tablas equivalentes son **`oracion`** y **`oracion_word`**.

### Trazabilidad con `Requerimientos.md`

| Requisito | Estado | Mejora relacionada |
|---|---|---|
| 4.1 Aleatorizador con varios niveles, lista, tipo y “excluir dominadas” | Parcial | Mejora 2 |
| 4.1 Botón “Usar estas palabras para practicar” | No existe | Mejora 1 |
| 4.1 Atajo Espacio | No existe | Mejora 3.3 |
| 4.2 Desglose visual kanji + lectura | No existe | Mejora 3.1 |
| 4.2 Botón de pronunciación (TTS) | No existe | Mejora 3.2 |
| 4.2 Tamaño del recuadro ajustable | No existe | Mejora 3.4 |
| 4.4 Importar CSV/TXT y exportar listas | No existe | Mejora 4 |
| 4.4 Editar/eliminar palabras | Parcial (editar sí; eliminar no) | Ideas 7.2 |
| 4.5 Crear, renombrar, colorear y eliminar listas | Parcial (solo crear) | Ideas 7.2 |
| 4.6 Modo práctica, verificación, historial, conversación, flashcards | No existe | Mejora 1 |
| 5 Atajos, búsqueda global, recordar ventana | Parcial | Mejora 3.3 / Ideas 7.3 |
| 6 Backup, offline, rendimiento, pruebas | Parcial | Mejora 4 / Sección 9 |

---

## 4. Mejora 1 — Modo Práctica

### 4.1 Por qué es la prioridad más alta

Hoy el ciclo de estudio se queda a medias: el Aleatorizador descubre palabras, la ficha las explica y las Frases permiten guardar oraciones, pero **no hay un lugar donde usar la tanda actual ni donde repasarla**. El botón “Práctica” del sidebar es la promesa visible de esa función y, al no tener vista, la app parece incompleta.

Esta mejora también justifica el resto: sin una sesión de práctica no hay necesidad real de SRS, de “excluir dominadas” ni de estadísticas.

### 4.2 Estado actual

- `Sidebar` emite `navigation_requested("practice")`.
- `MainWindow.navigate()` busca en `_section_views`; al no encontrar `"practice"`, revierte el botón activo y no cambia de vista.
- No existe `app/ui/widgets/practice_view.py`.
- `oracion` / `oracion_word` existen y `PhrasesView` las usa, pero el enlace de palabras es por subcadena.
- `progreso` existe, pero está vacía y no tiene columnas de repaso.
- `SudachiPy` está en `requirements.txt`, pero **se excluye del ejecutable** en `scripts/construir_exe.py` (`EXCLUIR_COMUN`).

### 4.3 Flujo propuesto

```
Aleatorizador
  └─ «Practicar esta tanda»  ──►  Práctica
                                   ├─ Escribir oración
                                   ├─ Flashcards
                                   └─ Historial
```

1. El Aleatorizador guarda la última tanda (`list[int]`) y muestra un botón **“Practicar esta tanda”**.
2. `PracticeView` recibe los `word_id` y los muestra como chips objetivo.
3. El usuario escribe una oración en japonés.
4. Al pulsar **Verificar**, se tokeniza la oración y se marca qué objetivos aparecen (incluidas formas conjugadas).
5. El usuario puede guardar la oración con traducción opcional; se crea `oracion` + `oracion_word` (y, si se implementa, `oracion_token`).
6. Opcionalmente, **“Pedir feedback”** envía la oración a Ollama y muestra una sugerencia.
7. La pestaña **Flashcards** permite repasar la tanda o las tarjetas pendientes del día.
8. Al salir, un resumen muestra oraciones creadas, palabras usadas y precisión del repaso.

Si el usuario entra a Práctica desde el sidebar **sin tanda**, mostrar un estado vacío con dos acciones: “Ir al Aleatorizador” y “Usar una lista”.

### 4.4 Taller de redacción guiada

#### Interfaz

- **Columna izquierda:** chips de las palabras objetivo con lectura y significado. Cada chip tiene tres estados: `pendiente`, `usada`, `no detectada`.
- **Centro:** `QPlainTextEdit` para la oración, con tipografía japonesa grande y contador de caracteres.
- **Debajo:** campo opcional de traducción al español.
- **Acciones:** `Verificar` (`Ctrl+Enter`), `Guardar`, `Limpiar`, `Ver pista`, `Pedir feedback`.
- **Panel de resultados:** lista de tokens detectados, lemas y una frase de diagnóstico (“Usaste 4 de 5 palabras”).
- **Mini conversación:** pestaña o modo con una pregunta plantilla generada localmente a partir de la tanda (por ejemplo, “¿Qué haces los fines de semana? Intenta usar: 行く, 見る”). No requiere IA para funcionar.

#### Comportamiento

- La verificación **no debe bloquear el guardado**. Si faltan palabras, se guarda igualmente con `cumple_objetivos = 0` y se muestra el aviso. Bloquear frustra y convierte la práctica en un examen.
- Si el usuario escribe una palabra que no está en la base, mostrarla como “no reconocida” en lugar de fallar en silencio.
- Permitir **marcar manualmente** una palabra como usada (“La usé”) cuando el tokenizador no la detecte, con una nota de que la verificación es orientativa.
- Guardar un borrador en memoria al cambiar de pestaña; si se cierra la vista, preguntar si descartar.
- No exigir traducción para guardar; sí recomendarla.

#### Implementación

| Pieza | Archivo propuesto |
|---|---|
| Vista principal | `app/ui/widgets/practice_view.py` |
| Taller de escritura | `app/ui/widgets/practice_writer.py` |
| Flashcards | `app/ui/widgets/flashcards_view.py` |
| Lógica de verificación | `app/services/practica.py` |
| Tokenizador | `app/services/tokenizador.py` |
| Estado de sesión | `app/services/sesion_estudio.py` o un dataclass en `MainWindow` |

`RandomizerView` debe emitir una señal nueva:

```python
practice_requested = Signal(list)  # list[int] de word_id
```

`MainWindow` conecta esa señal, registra `practice` en `_section_views` y pasa la tanda a la vista. Conviene centralizar el estado en un objeto `SesionEstudio` (ver Sección 9) en lugar de pasarlo por señales sueltas.

#### Consideraciones

- **IME japonés:** el cuadro de texto debe aceptar composición; no interceptar `Space` mientras se escribe (ver Mejora 3.3).
- **Persistencia del borrador:** no guardar cada pulsación en SQLite; mantener en memoria y, si se quiere, un JSON temporal en `directorio_datos()`.
- **Oraciones largas:** tokenizar en un hilo si supera cierto tamaño; para una frase normal, la tokenización es rápida tras cargar el diccionario.
- **Privacidad:** la verificación es 100 % local. El feedback con Ollama solo se envía si el usuario pulsa el botón.

#### Criterios de aceptación

- [ ] Pulsar “Práctica” abre una vista real (no vuelve a la sección anterior).
- [ ] El botón “Practicar esta tanda” entrega las palabras correctas.
- [ ] Sin tanda, la vista muestra un estado vacío con acciones.
- [ ] La verificación detecta al menos una forma conjugada (ej. `話しました` → `話す`).
- [ ] Guardar crea una fila en `oracion` y sus enlaces en `oracion_word`.
- [ ] La oración aparece en la ficha de la palabra (“Frases donde aparece”).
- [ ] Si falta el tokenizador, la app sigue funcionando y avisa.

### 4.5 Verificación morfológica con SudachiPy

#### Algoritmo propuesto

1. Tokenizar la oración con SudachiPy en modo **C** (unidades largas) o **A** (cortas), según el resultado.
2. Para cada token obtener: `surface()`, `dictionary_form()`, `normalized_form()`, `reading_form()` y `part_of_speech()`.
3. Para cada palabra objetivo, comprobar si coincide con:
   - `dictionary_form == word.texto` (resuelve conjugaciones: `話しました` → `話す`),
   - `normalized_form == word.texto` o `word.lectura_kana`,
   - `surface == word.texto` o `word.lectura_kana`,
   - concatenación de tokens contiguos para expresiones de varias palabras.
4. Si la palabra objetivo es solo kana, comparar también contra `reading_form()`.
5. Devolver un mapa `{word_id: {"usada": bool, "forma": str, "confianza": str}}`.

#### Casos que hay que tratar

| Caso | Ejemplo | Decisión |
|---|---|---|
| Verbo conjugado | `話しました` → `話す` | Usar `dictionary_form`. |
| Forma en kana | `はなしました` → `話す` | Comparar lectura y lema. |
| Compuesto con `する` | `勉強する` → `勉強` + `する` | Detectar `noun + する` y marcar el sustantivo. |
| Expresión multi-token | `気に入る` | Buscar secuencias contiguas, no solo tokens sueltos. |
| Variante ortográfica | `引越し` / `引っ越し` | Usar `normalized_form` y una tabla de variantes si hace falta. |
| Partícula o sufijo | `は`, `さん` | No cuentan como objetivo salvo que la palabra sea esa. |
| Palabra no reconocida | nombre propio | Mostrar “no reconocida”, no fallar. |

#### Consideraciones de empaquetado (importante)

`sudachipy` y `sudachidict_core` están **excluidos** en `scripts/construir_exe.py`. Para que la verificación funcione en el `.exe` hay que:

- quitar `sudachipy`, `sudachidict_core` y `sudachidict_full` de `EXCLUIR_COMUN`;
- incluir el diccionario elegido como dato (`--include-data-dir` en PyInstaller / `--include-data-dir=` en Nuitka);
- asumir el coste: `sudachidict_core` ocupa ~193 MB instalado (comprimido bastante menos), y `sudachidict_small` es una alternativa más ligera con menor cobertura;
- cargar el diccionario de forma perezosa (al entrar en Práctica) para no retrasar el arranque;
- probar el build con `--verificar`.

**Alternativas si el tamaño es inaceptable:** `janome` (pure Python, diccionario más pequeño, más lento) o `fugashi` + `unidic-lite`. La decisión debe tomarse midiendo el ZIP final y el tiempo de arranque, no solo el tamaño en disco.

#### Fallback sin tokenizador

Si el módulo no está disponible (build cliente antigua, instalación incompleta):

- usar una comprobación por subcadena sobre `texto` y `lectura_kana`;
- avisar en la interfaz: “Verificación aproximada: no se pudo cargar el analizador morfológico”;
- permitir marcar palabras manualmente.

Esto evita que la vista quede inutilizable y mantiene la promesa de “funciona offline”.

### 4.6 Guardado e historial de oraciones

#### Modelo de datos

El guardado mínimo usa las tablas existentes:

```sql
INSERT INTO oracion (texto_ja, traduccion_es, origen) VALUES (?, ?, 'practica');
INSERT INTO oracion_word (oracion_id, word_id) VALUES (?, ?);
```

Pero para conservar qué forma usó el usuario y poder auditar la verificación, conviene añadir:

```sql
ALTER TABLE oracion ADD COLUMN sesion_id INTEGER;
ALTER TABLE oracion ADD COLUMN cumple_objetivos INTEGER;  -- 1/0/NULL
ALTER TABLE oracion ADD COLUMN feedback_ia TEXT;           -- respuesta cruda o resumen

CREATE TABLE IF NOT EXISTS oracion_token (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    oracion_id INTEGER NOT NULL,
    surface TEXT,
    lemma TEXT,
    reading TEXT,
    pos TEXT,
    word_id INTEGER,
    FOREIGN KEY (oracion_id) REFERENCES oracion(id) ON DELETE CASCADE,
    FOREIGN KEY (word_id) REFERENCES word(id) ON DELETE SET NULL
);
```

> La documentación técnica menciona columnas `forma_observada`, `lectura_observada`, `lema`, etc. en `oracion_word`, pero **no existen en el esquema real**. Si se quieren conservar, es mejor una tabla `oracion_token` que una clave primaria compuesta con columnas extra.

#### Historial

- Lista filtrable por fecha, lista, palabra objetivo y origen (`practica`, `mia`, `tatoeba`).
- Acciones: abrir, editar traducción, eliminar, exportar.
- Desde la ficha de palabra, la sección “Frases donde aparece” ya consulta `oracion_word`; las oraciones de práctica aparecerán automáticamente.
- Mostrar un resumen de sesión: oraciones guardadas, palabras usadas, palabras pendientes, tiempo aproximado.

#### Consideraciones

- Evitar duplicados exactos: si el usuario guarda dos veces la misma oración en la misma sesión, preguntar o actualizar la existente.
- No borrar `oracion_word` al editar una oración sin recalcular los enlaces; hoy `PhrasesView._save` los borra y vuelve a calcular por subcadena.
- Si se implementa `oracion_token`, usarlo como fuente de verdad para los enlaces y dejar `oracion_word` como resumen.
- Las oraciones de práctica deben poder exportarse en el backup (ver Mejora 4).

### 4.7 Flashcards y repaso espaciado (SRS)

#### Interfaz

- **Frente:** palabra en grande (kanji/kana), botón de audio (si TTS está disponible), indicador `Nueva` / `Repaso`.
- **Reverso:** lectura, romaji, significado ES/EN, tipo, nivel JLPT, frase de ejemplo si existe.
- **Botones:** como mínimo `No la sabía` / `La sabía`. Recomendación: tres opciones (`Otra vez`, `Bien`, `Fácil`) para alimentar mejor el algoritmo, manteniendo la simplicidad visual.
- **Teclado:** `Espacio` voltear, `1/2/3` calificar, `←/→` navegar, `Esc` salir.
- **Progreso:** “12 de 40”, pendientes de hoy, racha de sesión.
- **Modos:** “Tanda actual”, “Pendientes de hoy”, “Lista X”, “Todas las palabras”.
- **Límite diario de nuevas:** configurable (por defecto 20) para evitar avalanchas.
- **Undo:** deshacer la última calificación (muy importante por clics accidentales).

#### Migración de `progreso`

La tabla actual no alcanza. Propuesta idempotente en `_migrate`:

```sql
ALTER TABLE progreso ADD COLUMN repasos INTEGER NOT NULL DEFAULT 0;
ALTER TABLE progreso ADD COLUMN aciertos INTEGER NOT NULL DEFAULT 0;
ALTER TABLE progreso ADD COLUMN fallos INTEGER NOT NULL DEFAULT 0;
ALTER TABLE progreso ADD COLUMN racha INTEGER NOT NULL DEFAULT 0;
ALTER TABLE progreso ADD COLUMN nivel_dominio INTEGER NOT NULL DEFAULT 0; -- 0..5
ALTER TABLE progreso ADD COLUMN intervalo_dias INTEGER NOT NULL DEFAULT 0;
ALTER TABLE progreso ADD COLUMN facilidad REAL NOT NULL DEFAULT 2.5;
ALTER TABLE progreso ADD COLUMN proximo_repaso TEXT;  -- ISO 'YYYY-MM-DD'
ALTER TABLE progreso ADD COLUMN ultimo_repaso TEXT;   -- ISO datetime

CREATE TABLE IF NOT EXISTS repaso_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    word_id INTEGER NOT NULL,
    fecha TEXT NOT NULL,
    calificacion INTEGER NOT NULL,  -- 0..3
    intervalo_dias INTEGER,
    facilidad REAL,
    FOREIGN KEY (word_id) REFERENCES word(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_repaso_log_word ON repaso_log(word_id, fecha);
CREATE INDEX IF NOT EXISTS idx_progreso_proximo ON progreso(proximo_repaso);
```

`repaso_log` permite estadísticas, rachas y deshacer sin depender de columnas agregadas.

#### Algoritmo recomendado (SM-2 simplificado)

| Calificación | Efecto |
|---|---|
| `0` Otra vez | `racha = 0`, `intervalo = 1`, `nivel_dominio = max(0, nivel - 1)`, `fallos += 1`. |
| `1` Difícil | `racha = 0`, `intervalo = max(1, intervalo * 1.2)`, `nivel` sin cambio. |
| `2` Bien | `racha += 1`, `intervalo` según escalera `1, 3, 7, 16, 35…`, `nivel = min(5, nivel + 1)`. |
| `3` Fácil | `racha += 1`, `intervalo = max(4, intervalo * 2.5)`, `nivel = min(5, nivel + 1)`. |

- `proximo_repaso = hoy + intervalo_dias`.
- `facilidad` se ajusta entre `1.3` y `2.8` (fórmula SM-2 clásica o una versión simplificada).
- **“Dominada”**: `nivel_dominio >= 4` **o** `intervalo_dias >= 21`. Hacerlo configurable y mostrar el criterio en la interfaz.
- Las palabras nuevas se consideran pendientes para hoy, pero entran en el cupo diario de nuevas.
- Actualizar el progreso **solo al calificar**, no al mostrar la tarjeta, para no inflar `veces_vista`.

#### Consulta de pendientes

```sql
SELECT w.id, w.texto, w.lectura_kana, w.significado_es, w.significado_en,
       p.nivel_dominio, p.proximo_repaso
FROM word w
JOIN progreso p ON p.word_id = w.id
WHERE p.proximo_repaso <= ?
ORDER BY p.proximo_repaso, w.lectura_kana
LIMIT ?;
```

Para nuevas: palabras sin fila en `progreso`, filtradas por la lista o tanda, con `LIMIT` al cupo diario.

#### Consideraciones

- **Fechas:** usar fecha local (`date.today().isoformat()`) y guardar texto ISO. No mezclar `CURRENT_TIMESTAMP` UTC con fechas locales en la misma lógica.
- **Zona horaria:** si el usuario cambia de zona, el peor caso es un día de desfase; aceptable para una app de estudio.
- **Rachas:** calcular desde `repaso_log` (días consecutivos con al menos un repaso) en lugar de guardar un contador que se rompe.
- **Migración:** probar con una base 1.1/1.2 existente; `_migrate` ya es idempotente, pero hay que añadir las columnas con `_column_exists`.
- **Rendimiento:** con 218k palabras, el índice de `proximo_repaso` es suficiente; no cargar todas las filas en Python.
- **Sesión interrumpida:** guardar cada calificación al instante; no esperar al final.
- **Accesibilidad:** botones grandes, foco visible, no depender solo del color para “Nueva/Repaso”.

#### Criterios de aceptación

- [ ] Calificar una tarjeta actualiza `progreso` y crea una fila en `repaso_log`.
- [ ] La cola de “hoy” solo devuelve tarjetas con `proximo_repaso <= hoy`.
- [ ] Una tarjeta calificada como “Otra vez” vuelve a aparecer al día siguiente (o en la misma sesión, si se configura).
- [ ] No se repite la misma palabra dos veces en una sesión.
- [ ] Deshacer restaura el estado anterior.
- [ ] El cupo de nuevas se respeta.
- [ ] Tests unitarios de la escalera de intervalos y de la consulta de pendientes.

### 4.8 Feedback con Ollama

#### Qué existe

`app/services/refinador_ollama.py` ya habla con Ollama en `http://localhost:11434/api/generate` con `qwen2.5:7b`, tiene `disponible()`, manejo de errores y parseo JSON. Pero está orientado a **refinar glosas**, no a corregir oraciones libres.

#### Propuesta

Crear `app/services/corrector_ollama.py` (o un método `corregir_oracion` en un cliente Ollama compartido) con:

- prompt de sistema en español: “Eres un profesor de japonés para hispanohablantes. Corrige sin cambiar el significado…”;
- entrada: oración, palabras objetivo, nivel estimado;
- salida JSON validada:

```json
{
  "corregida": "…",
  "explicacion_es": "…",
  "version_natural": "…",
  "errores": [
    {"tipo": "partícula", "fragmento": "…", "sugerencia": "…"}
  ]
}
```

- timeout configurable (30–60 s), cancelación y ejecución en hilo (`QThread` o el patrón `lanzar_*` de `ControlTraduccion`);
- caché por hash de `(oración, modelo)` para no repetir llamadas;
- botón **“Aplicar corrección”** opcional; nunca sobrescribir automáticamente.

#### Consideraciones

- **Privacidad:** Ollama es local, pero el usuario debe saber que el texto sale de la app hacia `localhost`. Si en el futuro se permite un endpoint remoto, pedir consentimiento explícito.
- **Modo cliente:** ocultar la función (igual que la traducción).
- **Alucinaciones:** etiquetar como “sugerencia de IA”; no guardar como verdad ni bloquear el guardado.
- **Modelos:** no todos devuelven JSON válido; validar y, si falla, mostrar la respuesta en texto o reintentar con un prompt más estricto.
- **Coste/tiempo:** un modelo 7B puede tardar; mostrar progreso y permitir cancelar.
- **Alternativa sin IA:** reglas locales sencillas (partículas `は/が/を`, cortesía, orden) para dar feedback inmediato incluso sin Ollama.

### 4.9 Mini conversación

- Plantillas locales por nivel y tema, generadas a partir de la tanda:
  - “¿Qué hiciste ayer? Usa: 行く, 食べる, 見る.”
  - “Describe tu habitación. Usa: ある, 大きい, 静か.”
- El usuario responde y se guarda como oración de práctica.
- Opcional: Ollama genera una pregunta nueva o evalúa la respuesta.
- No requiere claves ni red para lo básico.

### 4.10 Riesgos de la Mejora 1

| Riesgo | Mitigación |
|---|---|
| El build crece mucho por Sudachi | Medir `small` vs `core`; carga perezosa; permitir fallback. |
| Tokenización ambigua y falsos negativos | Mostrar tokens, permitir marcar manualmente, no bloquear. |
| SRS demasiado complejo para el usuario | Empezar con dos botones y una escalera simple; ocultar detalles. |
| Migración de bases existentes | `_migrate` idempotente + tests con base 1.2. |
| El usuario espera corrección “perfecta” | Etiquetar como orientativa; enlazar a recursos. |
| Datos de usuario mezclados con el maestro | Ver Mejora 4 y Sección 9. |

---

## 5. Mejora 2 — Filtros avanzados del Aleatorizador

### 5.1 Estado actual

`RandomizerView` (`app/ui/widgets/randomizer.py`) solo ofrece:

- nivel JLPT en un `QComboBox` de selección única;
- cantidad (1–20);
- `ORDER BY RANDOM() LIMIT ?`;
- tarjetas `WordMiniCard` que abren la ficha.

No hay filtro por tipo, lista, dominio ni exclusión de vistas recientes. La consulta no usa índices para el orden aleatorio, pero con 218k filas y `LIMIT` pequeño el coste es aceptable; el problema aparece al combinar filtros y joins.

### 5.2 Propuesta de interfaz

- **Nivel JLPT:** selección múltiple (checkbox o lista con checks) para cumplir “varios a la vez”. Incluir “Sin nivel” como opción explícita.
- **Tipo gramatical:** categorías normalizadas:
  - Sustantivos
  - Verbos ichidan
  - Verbos godan
  - Verbos suru
  - Verbos kuru
  - Adjetivos い
  - Adjetivos な
  - Adverbios
  - Expresiones
  - Partículas / conjunciones / prefijos / sufijos
  - Otros
- **Lista:** combo con las listas del usuario + “Todas”. Al elegir una, mostrar su recuento.
- **Excluir dominadas:** checkbox con tooltip “Nivel de dominio ≥ 4 o intervalo ≥ 21 días” y contador de cuántas se excluirían.
- **Excluir vistas recientemente:** opcional (últimos 7/30 días) usando `historial_busqueda` o `progreso.ultima_vez`.
- **Solo con ejemplo / solo con kanji / solo con audio:** extras útiles, no imprescindibles.
- **Vista previa del recuento:** “~1.234 candidatas” antes de sacar; si es 0, explicar por qué.
- **Presets:** guardar combinaciones (“Genki 3”, “Viaje”, “N5 verbos”) en `ajustes.json`.
- **Acciones:** “Sacar palabras” (`Espacio`), “Practicar esta tanda”, “Repetir última tanda”.

### 5.3 Normalización de tipos

`word.tipo` no es un código, es texto libre de JMdict. Ejemplos reales de la semilla:

```
noun (common) (futsuumeishi)                 184.128
expressions (phrases, clauses, etc.)          13.366
adjectival nouns or quasi-adjectives ...       3.919
adverb (fukushi)                               2.408
Ichidan verb                                   2.318
Godan verb with 'ru' ending                    1.533
Godan verb with 'su' ending                    1.369
adjective (keiyoushi)                          1.247
suru verb - special class                        229
```

Propuesta: añadir `word.tipo_categoria` y rellenarla con una migración/backfill:

```sql
ALTER TABLE word ADD COLUMN tipo_categoria TEXT;
CREATE INDEX IF NOT EXISTS idx_word_tipo_categoria ON word(tipo_categoria);
```

Mapeo orientativo:

| Categoría | Patrones sobre `tipo` |
|---|---|
| `sustantivo` | `noun`, `nouns which may take`, `noun or verb acting prenominally`, `noun, used as a suffix` |
| `verbo_ichidan` | `Ichidan verb` |
| `verbo_godan` | `Godan verb` |
| `verbo_suru` | `suru verb` |
| `verbo_kuru` | `kuru verb` |
| `adjetivo_i` | `adjective (keiyoushi)` |
| `adjetivo_na` | `adjectival nouns or quasi-adjectives` |
| `adverbio` | `adverb` |
| `expresion` | `expressions` |
| `particula` | `particle`, `conjunction`, `prefix`, `suffix`, `interjection`, `pronoun` |
| `otro` | resto |

Consideraciones:

- El orden de los `CASE` importa: `noun or verb acting prenominally` contiene “noun”, pero también es adjetivo; decidir una categoría principal y, si se quiere, una tabla N:M de categorías.
- Las entradas pueden tener varios POS separados por comas; `LIKE` puede asignar la primera coincidencia. Documentar que es una clasificación **aproximada**.
- Si se importan datos nuevos, recalcular `tipo_categoria` en el importador.
- Mantener el filtro exacto por `tipo` en el Diccionario; el Aleatorizador usa la categoría.

### 5.4 Consulta y rendimiento

Esqueleto:

```sql
SELECT w.id, w.texto, w.lectura_kana, w.significado_es, w.significado_en
FROM word w
WHERE (:todos_jlpt = 1 OR w.jlpt IN (...))
  AND (:todos_tipos = 1 OR w.tipo_categoria IN (...))
  AND (:sin_lista = 1 OR EXISTS (
        SELECT 1 FROM lista_word lw
        WHERE lw.word_id = w.id AND lw.lista_id = :lista_id))
  AND (:excluir_dominadas = 0 OR NOT EXISTS (
        SELECT 1 FROM progreso p
        WHERE p.word_id = w.id AND p.nivel_dominio >= :umbral))
ORDER BY RANDOM()
LIMIT :cantidad;
```

Recomendaciones:

- Construir la consulta dinámicamente en Python con placeholders; no interpolar valores.
- Usar `NOT EXISTS` para excluir dominadas (mejor que `LEFT JOIN` + `COALESCE` en muchos casos).
- Medir con `EXPLAIN QUERY PLAN`; añadir índices `idx_word_tipo_categoria`, `idx_word_jlpt` (ya existe), `idx_lista_word_lista` (ya existe).
- `ORDER BY RANDOM()` es aceptable para `LIMIT` pequeño, pero si se convierte en cuello de botella:
  - muestrear por `rowid` aleatorio con reintentos,
  - o mantener una columna `random_key` actualizada periódicamente,
  - o usar una subconsulta filtrada y muestrear sobre ella.
- Evitar `SELECT COUNT(*)` con `LIKE` en cada cambio de filtro; si se muestra el recuento, hacerlo con debounce y, si es costoso, usar FTS o un contador aproximado.

### 5.5 Estado de sesión y handoff

- `RandomizerView` debe guardar `self._ultima_tanda: list[int]` y `self._ultimos_filtros: dict`.
- Al sacar una nueva tanda, limpiar la anterior y actualizar el botón “Practicar esta tanda”.
- Si el usuario cambia de sección y vuelve, decidir si se conserva la tanda (recomendado: sí, en memoria) o se pierde.
- Persistir los filtros en `ajustes.json` para que la próxima sesión recuerde las preferencias.

### 5.6 Consideraciones

- **JLPT incompleto:** mostrar “Solo el 4 % de las palabras tienen nivel JLPT” o un enlace a “cómo importar listas”. No inventar niveles.
- **Lista + nivel:** la intersección puede ser vacía; el estado vacío debe decir qué filtro sobra.
- **“Excluir dominadas”:** si el usuario aún no ha repasado nada, el checkbox no debe desactivar todas las palabras; mostrar “0 dominadas” y permitirlo.
- **Aleatoriedad:** `RANDOM()` es suficiente para estudiar; no hace falta calidad criptográfica.
- **Reproducibilidad:** si se quiere “repetir la última tanda”, guardar los IDs, no reconsultar.
- **Accesibilidad:** los checkboxes de nivel deben poder recorrerse con teclado; no usar solo iconos.

### 5.7 Criterios de aceptación

- [ ] Se pueden seleccionar varios niveles JLPT a la vez.
- [ ] El filtro por categoría devuelve solo la categoría elegida (verificado con una muestra).
- [ ] El filtro por lista devuelve solo palabras de esa lista.
- [ ] “Excluir dominadas” no devuelve palabras con `nivel_dominio >= umbral`.
- [ ] No hay duplicados dentro de una tanda.
- [ ] La consulta tarda < 300 ms con la semilla y filtros típicos.
- [ ] “Practicar esta tanda” entrega exactamente las palabras mostradas.
- [ ] Los filtros se conservan entre sesiones.

---

## 6. Mejora 3 — Interfaz y multimedia

### 6.1 Desglose visual de furigana (`word_part`)

#### Estado actual

- La tabla existe: `word_part(id, word_id, segmento, lectura, es_kanji, orden)`.
- En la semilla solo hay **3 filas**, y las dos de `忽` / `地` comparten la lectura `こっち`, que corresponde a la palabra completa, no a cada kanji.
- `word_kanji.lectura_en_palabra` también está vacía (**0 de 475.752** filas), así que no sirve como respaldo inmediato.
- `AddWordDialog._guardar` rellena `word_part` solo al crear/editar una palabra, usando `FuriganaAligner`, una heurística que asigna la lectura completa del *stem* a cada kanji. Para compuestos, eso produce lecturas erróneas.
- `DetailCardView` no consulta `word_part`; muestra `texto` y `lectura_kana` en dos líneas.

#### Propuesta visual

Debajo del recuadro grande, una tira de segmentos:

```
┌──────┬──────┬──────┐
│ はな │      │      │   ← lectura (pequeña, arriba)
│  話  │  し  │      │   ← base (grande, abajo)
└──────┴──────┴──────┘
```

- Kanji resaltado con el color de acento; okurigana en color secundario.
- Lectura completa debajo: `はなし · hanashi`.
- Si no hay desglose, mostrar un aviso discreto: “Desglose aproximado” o “Sin desglose”.
- En palabras solo kana, no mostrar la tira (no aporta).
- En compuestos, cada segmento debe tener su lectura correcta; si no se sabe, mostrar el segmento completo sin inventar.

#### Implementación

- Nuevo widget `FuriganaStrip(QWidget)` con `FuriganaSegment` (dos `QLabel` en un `QVBoxLayout`).
- **No usar `<ruby>` en `QLabel`**: el subconjunto HTML de Qt no lo soporta de forma fiable. Un layout de widgets o un `QPainter` propio es más seguro.
- Consulta:

```sql
SELECT segmento, lectura, es_kanji, orden
FROM word_part
WHERE word_id = ?
ORDER BY orden;
```

- Fallback 1: `word_kanji.lectura_en_palabra` (si estuviera rellena).
- Fallback 2: `FuriganaAligner` en memoria, marcado como “aproximado”.
- Fallback 3: no mostrar tira.

#### Backfill

Crear `scripts/generar_word_part.py`:

- recorre palabras con kanji y `lectura_kana`;
- usa JmdictFurigana si está disponible (es la fuente correcta para `話[はな]し`);
- si no, usa el aligner heurístico y marca `origen='heuristica'`;
- es idempotente: no sobrescribe filas con `origen='manual'` o `confianza='alta'`;
- procesa por lotes y muestra progreso;
- no se ejecuta en el arranque de la app (podría tardar).

Añadir a `word_part`:

```sql
ALTER TABLE word_part ADD COLUMN origen TEXT DEFAULT 'heuristica';
ALTER TABLE word_part ADD COLUMN confianza TEXT;  -- alta | media | baja
CREATE UNIQUE INDEX IF NOT EXISTS uq_word_part_orden ON word_part(word_id, orden);
```

#### Consideraciones

- **Calidad:** una lectura incorrecta es peor que no mostrarla. Si la confianza es baja, mostrar el aviso.
- **Irregularidades:** `今日` = `きょう`, `大人` = `おとな`; el aligner por sufijos no las resuelve. JmdictFurigana sí.
- **Kana y katakana:** no intentar furigana sobre katakana; mostrar la palabra tal cual.
- **Temas:** los colores deben salir de `active_palette()`, no de valores fijos, para que el cambio de tema repinte la tira.
- **Rendimiento:** la consulta es por palabra; no impacta.

#### Criterios de aceptación

- [ ] `話し` muestra `[話 = はな] + [し]`.
- [ ] Una palabra solo kana no muestra tira vacía.
- [ ] Si no hay `word_part`, se usa el fallback y se indica.
- [ ] El cambio de tema actualiza los colores.
- [ ] El backfill no duplica filas ni sobrescribe datos manuales.

### 6.2 Pronunciación / TTS

#### Estado actual

- No hay botón de audio ni servicio de voz.
- `PySide6.QtMultimedia` está excluido del build; `QtTextToSpeech` no se usa.
- No hay detección de voces japonesas instaladas.

#### Propuesta

- Botón de altavoz en:
  - ficha de detalle (palabra),
  - vista previa del Diccionario,
  - flashcards (frente/reverso),
  - frases (leer oración completa).
- Al pulsar, leer:
  - la `lectura_kana` para palabras (más fiable que el kanji),
  - el `texto_ja` completo para frases.
- Control de velocidad opcional (0.75× / 1× / 1.25×).
- Botón de detener mientras habla.
- Si no hay voz japonesa, mostrar un mensaje claro con instrucciones para instalarla en Windows (Configuración → Hora e idioma → Voz), sin fallar en silencio.

#### Implementación recomendada

Crear `app/services/tts.py`:

```python
class ServicioTTS:
    def disponible(self) -> bool: ...
    def voces(self) -> list[str]: ...
    def hablar(self, texto: str, voz: str | None = None, velocidad: float = 1.0) -> None: ...
    def detener(self) -> None: ...
```

Opciones:

1. **`PySide6.QtTextToSpeech`** (`QTextToSpeech`): multiplataforma, usa SAPI en Windows, asíncrono. Requiere verificar que PyInstaller/Nuitka incluyen el módulo; no está en la lista de exclusión actual, pero conviene añadir un `--hidden-import` si hace falta.
2. **`pyttsx3`**: dependencia extra, SAPI5 en Windows, `runAndWait()` bloquea; ejecutar en hilo. Más simple para voces del sistema, pero con peculiaridades al enumerar voces.
3. **SAPI directo** (`comtypes`/`pywin32`): solo Windows, más control, más código.

Recomendación: **QtTextToSpeech como principal**, `pyttsx3` como respaldo si el módulo no está disponible. Encapsular la elección en `tts.py` para no contaminar la UI.

#### Consideraciones

- **Voces japonesas:** Windows no siempre trae `ja-JP`. Detectar `ja-JP`, `Japanese`, `Haruka`, `Ayumi`, `Ichiro`; si no hay, ofrecer alternativa (leer romaji con voz española es peor; mejor avisar).
- **Kanji ambiguo:** leer kana evita errores de nombres y lecturas raras; permitir alternar “leer kanji / leer kana”.
- **Hilo:** `pyttsx3.runAndWait()` bloquea; `QTextToSpeech` emite señales. No bloquear la UI.
- **Solapamiento:** detener la reproducción anterior antes de empezar otra.
- **Privacidad:** voces locales, sin nube. No enviar texto a servicios externos.
- **Build:** probar en el `.exe`; el módulo de voz puede requerir DLLs del sistema. Documentar requisitos.
- **Accesibilidad:** el botón debe tener tooltip y nombre accesible; no depender solo del icono.

#### Criterios de aceptación

- [ ] El botón reproduce la lectura de una palabra en Windows con voz japonesa.
- [ ] Sin voz japonesa, aparece un mensaje comprensible y la app no se bloquea.
- [ ] Se puede detener la reproducción.
- [ ] El botón no aparece o se desactiva si TTS no está disponible.
- [ ] Funciona en el build empaquetado.

### 6.3 Atajos de teclado

#### Estado actual

Solo `Ctrl+E` en `DetailCardView` y `DictionaryView`. No hay atajos globales ni ayuda de atajos.

#### Propuesta

| Atajo | Acción | Contexto |
|---|---|---|
| `Espacio` | Sacar nueva tanda | Solo Aleatorizador, sin foco en texto |
| `Ctrl+F` | Enfocar búsqueda del Diccionario | Global (navega si hace falta) |
| `Ctrl+N` | Nueva palabra | Global |
| `Ctrl+K` | Paleta de comandos / búsqueda global | Global (idea adicional) |
| `Ctrl+1..7` | Navegar secciones | Global (opcional) |
| `Esc` | Volver / cerrar diálogo | Global |
| `Ctrl+Enter` | Verificar/guardar oración | Práctica |
| `Espacio` | Voltear flashcard | Flashcards |
| `1/2/3` | Calificar flashcard | Flashcards |
| `←/→` | Tarjeta anterior/siguiente | Flashcards |

#### Implementación

- `QShortcut` con `Qt.ApplicationShortcut` en `MainWindow` para los globales.
- `QShortcut` con `Qt.WidgetWithChildrenShortcut` en cada vista para los locales.
- Para `Espacio`, **no** usar un atajo global ciego: el IME japonés usa Espacio para convertir, y los botones lo usan para activarse. Opciones:
  - atajo local en `RandomizerView` con `WidgetWithChildrenShortcut`;
  - o `eventFilter` que compruebe `QApplication.focusWidget()` y ignore `QLineEdit`, `QTextEdit`, `QPlainTextEdit`, `QComboBox` editable y diálogos de IME.
- `Ctrl+F`: si la vista actual no es Diccionario, llamar a `navigate("dict")`, luego `search.setFocus()` y `search.selectAll()`.
- `Ctrl+N`: abrir `AddWordDialog` con `self` como padre; conectar `palabra_guardada` para refrescar la vista actual.
- Documentar los atajos en Ajustes o en un diálogo “Atajos” accesible con `?`.

#### Consideraciones

- **Conflictos:** `Ctrl+F` dentro de un `QTextEdit` suele abrir “buscar”; decidir si se prioriza el atajo global o el local. Recomendación: global solo si el foco no está en un editor de texto.
- **Descubribilidad:** añadir los atajos a los tooltips y a una sección de ayuda.
- **Portabilidad:** en macOS `Ctrl` sería `Cmd`; si se quiere multiplataforma, usar `QKeySequence.StandardKey` o `QKeySequence("Ctrl+F")` con `Qt.CTRL` que Qt mapea.
- **Accesibilidad:** los atajos no deben ser la única forma de hacer algo.

#### Criterios de aceptación

- [ ] `Espacio` saca una tanda solo cuando el Aleatorizador está activo y no se está escribiendo.
- [ ] `Ctrl+F` abre el Diccionario y enfoca la búsqueda.
- [ ] `Ctrl+N` abre el diálogo desde cualquier sección.
- [ ] Los atajos aparecen documentados.
- [ ] No hay conflictos con el IME.

### 6.4 Otros detalles de interfaz

- **Persistir geometría y estado:** guardar en `ajustes.json` (`ventana_geometria`, `ventana_maximizada`, `ultima_seccion`, tamaños de `QSplitter`). Restaurar solo si la posición cae dentro de una pantalla visible.
- **Tamaño del recuadro principal:** deslizador en la ficha o en Ajustes, persistido. El requisito 5 lo pide explícitamente.
- **Fuentes empaquetadas:** incluir Klee One / Noto Sans JP / Noto Serif JP en `app/ui/assets/fonts`, cargarlas con `QFontDatabase.addApplicationFont` antes de crear widgets, y añadir las licencias OFL a `THIRD_PARTY_NOTICES.md`. Sin esto, la apariencia depende del sistema y puede degradarse.
- **Auditoría de colores:** varias vistas usan colores fijos (`#888`, badges); migrar a `active_palette()` para que los temas funcionen.
- **Estados vacíos:** listas sin palabras, diccionario sin resultados, frases sin coincidencias, práctica sin tanda; cada uno con una acción clara.
- **Animaciones:** aparición de tarjetas y volteo de flashcards; respetar una preferencia de “reducir movimiento” si se añade.
- **Tema oscuro:** probar las nuevas vistas con `sumi`/`umi`; no asumir fondo claro.

---

## 7. Mejora 4 — Importación, exportación y copias de seguridad

### 7.1 Estado actual

- No hay interfaz de importación/exportación.
- `scripts/cargar_datos.py` es una herramienta de desarrollo para JMdict/KANJIDIC2/listas JLPT, no para el usuario.
- Los datos del usuario y el diccionario maestro comparten la tabla `word`. `AddWordDialog` inserta directamente en `word` con `id` autoincremental (o el de JMdict si se edita).
- La base completa pesa ~122–150 MB; una copia ingenua incluye todo el maestro.
- `ajustes.json` guarda tema, clave DeepL y preferencias por separado.

### 7.2 Importador de vocabulario

#### Formatos

| Formato | Prioridad | Notas |
|---|---|---|
| CSV / TSV | P1 | UTF-8, UTF-8 con BOM, coma, punto y coma o tabulador. |
| TXT (una palabra por línea) | P1 | Lectura simple; sin columnas. |
| JSON propio | P1 | Para round-trip de backup/exportación. |
| Anki “Notes in Plain Text” | P2 | TSV con campos; mucho más sencillo que APKG. |
| APKG | P3 | ZIP con SQLite interno; complejo y con licencia AGPL si se usa la librería de Anki. Deferir. |

#### Flujo (asistente)

1. **Elegir archivo** y detectar codificación/delimitador.
2. **Vista previa** de las primeras 20 filas.
3. **Mapear columnas**: texto, lectura, significado ES, significado EN, tipo, JLPT, tags, nota.
4. **Validar**: filas vacías, duplicados, kana inválida, JLPT fuera de 1–5.
5. **Elegir destino**: lista existente o nueva; opción “solo importar, sin lista”.
6. **Importar** con progreso y resumen: creadas, enlazadas a existentes, omitidas, errores.
7. **Deshacer** la importación completa (guardar el `import_id` y los IDs creados).

#### Reglas de deduplicación

- Clave natural: `(texto, lectura_kana)` normalizada (NFKC, espacios colapsados, kana conversion con `jaconv`).
- Si la palabra ya existe en `word`:
  - no crear duplicado;
  - enlazarla a la lista destino;
  - si el CSV trae un significado nuevo y la palabra no está revisada, ofrecer actualizar (nunca sobrescribir `revisada=1`).
- Si no existe:
  - crear una palabra de usuario (ver “separación de datos”).
- Reportar duplicados dentro del propio archivo.

#### Consideraciones

- **Codificación:** Excel en Windows suele exportar CSV en `cp1252` o UTF-8 con BOM; detectar y permitir override.
- **Delimitador:** `csv.Sniffer` puede fallar con comas dentro de campos; mostrar la vista previa y permitir elegir.
- **Tamaño:** importar 10.000 filas en el hilo de UI congela; usar `QThread` y transacciones por lotes.
- **Atomicidad:** una importación debe ser todo-o-nada o tener “deshacer”; evitar listas a medio llenar.
- **Seguridad:** no evaluar fórmulas; limitar tamaño; para APKG, evitar zip bombs.
- **Licencias:** avisar de que las listas comunitarias no son oficiales y pueden tener errores.

#### Exportación

- Exportar una lista o todas las palabras de usuario a CSV/TSV/JSON.
- Campos: `texto`, `lectura_kana`, `romaji`, `tipo`, `jlpt`, `significado_es`, `significado_en`, `tags`, `nota`.
- UTF-8 con BOM para Excel; opción “sin BOM” para otros tools.
- Exportación Anki-friendly: TSV con `front`, `back`, `tags` y nombre de mazo.
- No exportar el diccionario maestro completo por defecto.

### 7.3 Copia de seguridad y restauración

#### Alcance recomendado

**Copia de usuario** (rápida, pequeña):

- listas y `lista_word`;
- oraciones, `oracion_word` y `oracion_lista`;
- tags y `word_tag`;
- `progreso` y `repaso_log`;
- `historial_busqueda`;
- palabras creadas por el usuario o importadas;
- ajustes **sin** `deepl_api_key` por defecto (opt-in con aviso).

**Copia completa** (avanzada, grande):

- base SQLite completa, incluido el maestro y la caché de traducción;
- solo para migrar de equipo o reparar; advertir del tamaño y de que el restore reemplaza datos.

#### Formato propuesto

ZIP con:

```
nihongo-lab-backup-2026-11-29.zip
├── manifiesto.json
├── datos.json          # o usuario.db
└── LEEME.txt
```

`manifiesto.json`:

```json
{
  "formato": "nihongo-lab-backup",
  "version_esquema": 2,
  "app_version": "1.2.0",
  "creado": "2026-11-29T18:30:00",
  "conteos": {"palabras_usuario": 12, "listas": 7, "oraciones": 3},
  "sha256_datos": "…",
  "incluye_ajustes": true,
  "incluye_clave_deepl": false
}
```

Para v1, `datos.json` es suficiente (los datos de usuario son pequeños y legibles). Si crecen mucho, usar un SQLite subset (`usuario.db`) con las mismas tablas y FKs.

#### Restauración

1. Leer manifiesto y validar formato/versión/checksum.
2. Mostrar vista previa: qué se va a importar y qué conflicto hay.
3. Elegir estrategia:
   - **Fusionar** (recomendado): añadir listas/oraciones nuevas, actualizar progreso, no borrar lo existente.
   - **Reemplazar datos de usuario**: borrar tablas de usuario y restaurar; pedir confirmación.
4. Crear un **punto de restauración** automático antes de reemplazar.
5. Remapear IDs:
   - palabras: buscar por `(texto, lectura_kana)`; si no existe, crear;
   - listas: por nombre;
   - oraciones: por contenido + fecha o crear nuevas;
   - tags: por nombre.
6. Al terminar, mostrar resumen y errores.

#### Consideraciones críticas

- **IDs:** `word.id` es el número de secuencia de JMdict para palabras del maestro, pero las palabras de usuario usan autoincremento. Un backup restaurado en otra base puede colisionar. **Nunca confiar en el ID numérico como clave entre instalaciones**; usar la clave natural.
- **Separación maestro/usuario:** hoy no existe una marca. Opciones:
  - **Corto plazo:** añadir `word.origen_dato` (`jmdict`, `usuario`, `importado`) y `word.es_usuario`; el backup filtra por esa marca. Es la opción menos invasiva.
  - **Largo plazo:** tabla `user_word` separada, con `word_id` opcional; más limpia, pero requiere adaptar búsquedas, listas y fichas.
- **Clave DeepL:** no incluirla por defecto; si se incluye, cifrar o advertir claramente.
- **Ajustes:** tema y preferencias sí; rutas absolutas y secretos no.
- **Versión de esquema:** migrar backups antiguos; si la versión es más nueva que la app, rechazar con mensaje claro.
- **Backups automáticos:** al cerrar o semanalmente, guardar en `directorio_datos()/backups`, conservar N (p. ej. 5), rotar; no bloquear el cierre.
- **Integridad:** ejecutar `PRAGMA foreign_key_check` y `PRAGMA integrity_check` tras restaurar.
- **Privacidad:** el backup contiene historial de estudio; avisar y no subirlo a ningún sitio.

#### Criterios de aceptación

- [ ] Importar un CSV de 1.000 filas muestra vista previa, deduplica y asigna lista.
- [ ] Un archivo corrupto produce un error claro y no deja datos a medias.
- [ ] Exportar e importar en una base limpia conserva listas, frases, tags y progreso.
- [ ] Restaurar sobre una base existente fusiona sin perder datos.
- [ ] La clave DeepL no se incluye por defecto.
- [ ] El backup automático se crea y rota.
- [ ] Tests de round-trip y de migración de versión.

---

## 8. Ideas adicionales

Las siguientes ideas **no estaban en la lista original**. Están separadas para que se puedan priorizar sin mezclarlas con lo solicitado.

### 8.1 Estudio

| Idea | Descripción | Prioridad | Esfuerzo |
|---|---|---|---|
| **Panel “Hoy”** | Tarjetas pendientes, racha, oraciones creadas, objetivo diario y acceso directo a repasar. | P1 | M |
| **Cloze / minería de frases** | Convertir una frase guardada en flashcard ocultando la palabra objetivo: frente con hueco, reverso con respuesta y traducción. | P2 | M |
| **Mini conversación** | Preguntas plantilla por nivel/tema usando la tanda; el usuario responde y guarda. | P2 | M |
| **Dictado** | TTS lee una palabra/frase y el usuario la escribe; se compara con normalización. | P3 | L |
| **Orden de trazos (KanjiVG)** | Renderizar `kanji.svg_kanjivg` y animar el orden; hoy la columna existe pero está vacía (0 filas). Requiere ingesta. | P2 | M |
| **Práctica de escritura** | Lienzo para dibujar kanji y comparación aproximada con el trazo esperado. | P3 | XL |
| **Palabra del día** | Selección determinista diaria de una lista del usuario; tarjeta pequeña en el inicio. | P3 | S |
| **Plan JLPT** | Fecha objetivo, metas diarias de nuevas/repasos y progreso por nivel. | P3 | M |

### 8.2 Datos y búsqueda

| Idea | Descripción | Prioridad | Esfuerzo |
|---|---|---|---|
| **FTS5** | Tabla virtual para búsqueda rápida en texto/lectura/romaji/significados. Ojo: `unicode61` no segmenta japonés; `trigram` ayuda con subcadenas de ≥3 caracteres y requiere fallback `LIKE` para 1–2. | P2 | M |
| **Historial visible** | Usar `historial_busqueda` para “recientes” y sugerencias; botón de limpiar. | P2 | S |
| **Gestión de tags/listas** | Renombrar, eliminar, fusionar, recolorear, quitar palabras, mover en bloque. Hoy solo se crean. | P1 | S/M |
| **Frases en listas** | `oracion_lista` existe pero no se usa; añadir frases a listas y filtrar por ellas. | P2 | S |
| **Revisión de traducciones** | Usar `word.revisada` para marcar “revisado”, filtrar pendientes y proteger de sobrescrituras. Hoy la columna no tiene UI. | P2 | M |
| **Importar listas JLPT desde la app** | Asistente con aviso de que son comunitarias/no oficiales; hoy solo por script. | P2 | M |
| **Calidad de datos** | Detectar duplicados, lecturas inválidas, huérfanos y palabras sin significado; pantalla de mantenimiento. | P2 | M |
| **Actualizar semilla sin perder datos** | Manifiesto de versión de datos, descarga/actualización del maestro y migración de tablas de usuario. | P3 | L |

### 8.3 Experiencia de uso

| Idea | Descripción | Prioridad | Esfuerzo |
|---|---|---|---|
| **Persistir geometría** | Tamaño, posición, maximizado, splitter y última sección. | P1 | S |
| **Paleta de comandos (`Ctrl+K`)** | Buscar palabras, kanji, frases, listas y acciones (“nueva palabra”, “practicar”). | P2 | M |
| **Deshacer destructivo** | Borrado suave o “toast” con deshacer para palabras, listas, tags y frases. | P1 | S |
| **Navegación con teclado** | Flechas, Enter, Home/End, PageUp/Down en listas; foco visible. | P2 | S |
| **Estados vacíos y de carga** | Mensajes con acción siguiente; esqueletos en búsquedas largas. | P1 | S |
| **Tamaño de fuente** | Deslizador para el recuadro principal, persistido. | P2 | S |
| **Fuentes empaquetadas** | Klee One / Noto; licencias OFL; carga al inicio. | P1 | M |
| **Onboarding** | Primera ejecución: tema, importar lista, explicar JLPT incompleto y funcionamiento offline. | P2 | M |
| **Toasts** | Confirmaciones no intrusivas en lugar de etiquetas de estado permanentes. | P3 | S |

### 8.4 Calidad y distribución

| Idea | Descripción | Prioridad | Esfuerzo |
|---|---|---|---|
| **Pruebas de UI y migraciones** | `pytest-qt` para vistas nuevas, SRS, import/export y migración desde 1.2. | P1 | M |
| **Logs y diagnóstico** | `RotatingFileHandler`, botón “exportar diagnóstico” con versión, build, conteos y últimos errores (sin datos sensibles). | P1 | S |
| **Rendimiento de listas** | Medir con 1.000+ filas; si hace falta, `QAbstractListModel`/paginación en lugar de `QListWidget`. | P2 | M |
| **Empaquetado de nuevos módulos** | Sudachi, TTS, fuentes; actualizar `EXCLUIR_COMUN`, `--verificar` y tamaño del ZIP. | P1 | M |
| **Actualizaciones opt-in** | Botón “buscar actualizaciones” en Ajustes; sin telemetría; verificar hash. | P3 | M |
| **Accesibilidad** | Nombres accesibles, orden de foco, contraste, escalado; probar con Narrador. | P2 | M |
| **Documentación de usuario** | Ayuda en la app, hoja de atajos, guía de backup y preguntas frecuentes. | P2 | S |
| **i18n** | Extraer textos con `tr()`; español primero, inglés después. | P3 | L |

### 8.5 No objetivos (por ahora)

- Sincronización en nube o cuentas: rompe la promesa offline-first y añade privacidad/complejidad.
- App móvil: proyecto separado.
- Scraping de JLPT Sensei/Jisho: evitar; usar datos abiertos y licencias claras.
- APKG completo en v1: complejo; empezar por TSV.
- TTS en la nube: no por defecto; si se añade, consentimiento explícito.

---

## 9. Habilitadores técnicos

Estos cambios no son “pantallas”, pero desbloquean varias mejoras. Conviene hacerlos al principio.

### 9.1 Estado de sesión compartido

**Problema:** el Aleatorizador, la Práctica y las Flashcards necesitan la misma tanda, pero hoy cada vista es independiente.

**Propuesta:** un objeto `SesionEstudio` en `MainWindow` o en un módulo de servicios:

```python
@dataclass
class SesionEstudio:
    word_ids: list[int]
    origen: str            # random | lista | repaso
    creada_en: datetime
    filtros: dict
```

- `RandomizerView` lo crea y emite `practice_requested`.
- `PracticeView` y `FlashcardsView` lo consumen.
- Opcional: persistirlo en una tabla `sesion_estudio` para historial.
- No duplicar la lista de palabras en cada vista; pasar el objeto o una referencia.

### 9.2 Migración de progreso y repaso

- Añadir columnas a `progreso` y crear `repaso_log` (Sección 4.7).
- Añadir `_column_exists` para cada columna en `_migrate`.
- Tests con base 1.2 y con base vacía.
- No usar `CURRENT_TIMESTAMP` para `proximo_repaso`; calcular en Python.

### 9.3 Normalización de tipos

- `word.tipo_categoria` + índice + backfill.
- Script idempotente `scripts/normalizar_tipos.py` o dentro de `_migrate`.
- Recalcular al importar palabras nuevas.
- Documentar que es una clasificación aproximada.

### 9.4 Tokenizador local

- `app/services/tokenizador.py` con carga perezosa y caché.
- Interfaz estable:

```python
def tokenizar(texto: str) -> list[Token]: ...
def palabras_usadas(texto: str, objetivos: Sequence[Row]) -> dict[int, dict]: ...
```

- Fallback por subcadena si Sudachi no está.
- Incluir en el build o degradar con aviso.
- Tests con conjugaciones, kana, compuestos y expresiones.

### 9.5 Capa de portabilidad

- `app/services/portabilidad.py`:
  - `exportar_lista(lista_id) -> Path`;
  - `exportar_backup() -> Path`;
  - `importar_csv(path, opciones) -> Informe`;
  - `restaurar_backup(path, estrategia) -> Informe`.
- Claves naturales y remapeo de IDs.
- Transacciones y validación.
- Tests de round-trip.

### 9.6 TTS

- `app/services/tts.py` con implementación Qt y fallback.
- Detección de voces y mensajes claros.
- Pruebas en build empaquetado.

### 9.7 FTS5 (opcional, pero recomendado si crece la búsqueda)

- Tabla virtual + triggers.
- `trigram` para CJK con fallback para consultas cortas.
- Medir tamaño y tiempo de reconstrucción.
- No reemplazar `LIKE` de golpe: usar FTS cuando la consulta lo permita.

### 9.8 Separación de datos de usuario

**Problema:** hoy las palabras de usuario viven en `word`, mezcladas con JMdict. Eso complica backup, exportación y “no alterar el diccionario maestro”.

**Opciones:**

1. **Marca:** `word.es_usuario` / `word.origen_dato`. Rápido, pero el maestro sigue siendo la misma tabla.
2. **Tabla `user_word`:** separada, con `word_id` opcional para enlazar a una entrada del maestro. Más limpia, pero requiere adaptar consultas y fichas.
3. **Híbrido:** `word` sigue siendo el maestro; `user_word` guarda texto/lectura/significado y se une en las búsquedas. Más trabajo, mejor aislamiento.

Recomendación para v1: **marca** (`es_usuario`, `origen_dato`) y filtrar en backup/exportación. Dejar la tabla separada como evolución si el volumen de palabras de usuario crece.

---

## 10. Hoja de ruta sugerida

### Fase 0 — Cimientos (1–2 días)

- [ ] Crear `PracticeView` mínima y registrarla en `_section_views` (aunque sea un estado vacío).
- [ ] `SesionEstudio` y señal `practice_requested` desde el Aleatorizador.
- [ ] Migración de `progreso` + `repaso_log`.
- [ ] `tipo_categoria` + backfill.
- [ ] Persistir geometría de ventana.
- [ ] Esqueleto de atajos (`Ctrl+F`, `Ctrl+N`).

**Resultado:** el botón Práctica ya no está muerto y las bases de datos están preparadas.

### Fase 1 — Práctica y SRS (3–5 días)

- [ ] Taller de escritura con chips y guardado.
- [ ] Tokenizador + verificación (con fallback).
- [ ] Historial de oraciones de práctica.
- [ ] Flashcards con dos/tres botones y SM-2 simplificado.
- [ ] Resumen de sesión.
- [ ] Tests de tokenización y SRS.

**Resultado:** ciclo completo “palabra → oración → repaso”.

### Fase 2 — Aleatorizador (2–3 días)

- [ ] Multi-JLPT, tipo, lista y “excluir dominadas”.
- [ ] Recuento previo y estados vacíos explicativos.
- [ ] Presets de filtros.
- [ ] Handoff a Práctica.
- [ ] Medición de rendimiento.

**Resultado:** el usuario puede generar tandas realmente dirigidas.

### Fase 3 — Interfaz y multimedia (2–4 días)

- [ ] `FuriganaStrip` + backfill de `word_part`.
- [ ] TTS con detección de voz y fallback.
- [ ] Atajos completos + ayuda.
- [ ] Fuentes empaquetadas.
- [ ] Tamaño de fuente del recuadro.

**Resultado:** la ficha se siente completa y la app se usa con teclado.

### Fase 4 — Portabilidad (3–5 días)

- [ ] Importador CSV/TSV con vista previa y dedupe.
- [ ] Exportación CSV/JSON.
- [ ] Backup/restore de usuario con claves naturales.
- [ ] Backups automáticos.
- [ ] Tests de round-trip.

**Resultado:** el usuario puede mover sus datos sin tocar el maestro.

### Fase 5 — Extras (continuo)

- [ ] FTS5.
- [ ] Panel “Hoy” y rachas.
- [ ] Gestión de tags/listas.
- [ ] Frases en listas.
- [ ] Revisión de traducciones.
- [ ] Orden de trazos KanjiVG.
- [ ] Onboarding y accesibilidad.
- [ ] Actualizaciones opt-in.

---

## 11. Tabla resumen

| # | Mejora | Prioridad | Esfuerzo | Depende de |
|---|---|---|---|---|
| 1 | Vista Práctica + handoff de tanda | P0 | S/M | 9.1 |
| 2 | Taller de redacción guiada | P0 | M | 1, 9.4 |
| 3 | Verificación morfológica | P0 | M | 9.4 |
| 4 | Guardado e historial de oraciones | P0 | S | 2, 3 |
| 5 | Flashcards + SRS | P0 | M/L | 9.2 |
| 6 | Resumen/estadísticas de práctica | P1 | M | 4, 5 |
| 7 | Feedback con Ollama | P2 | M | 2 |
| 8 | Mini conversación | P2 | M | 2 |
| 9 | Multi-JLPT + presets + recuento | P1 | S/M | 9.3 |
| 10 | Filtro por tipo gramatical | P1 | M | 9.3 |
| 11 | Filtro por lista | P1 | S | — |
| 12 | Excluir dominadas | P1 | S | 9.2 |
| 13 | Desglose furigana | P1 | M | backfill `word_part` |
| 14 | TTS | P1 | M | 9.6 |
| 15 | Atajos globales | P1 | S | — |
| 16 | Persistir geometría/estado | P1 | S | — |
| 17 | Fuentes empaquetadas | P1 | M | — |
| 18 | Importador CSV/TSV | P1 | M | 9.5 |
| 19 | Exportación CSV/JSON | P1 | S/M | 18 |
| 20 | Backup/restore de usuario | P1 | M | 9.5, 9.8 |
| 21 | Backups automáticos | P2 | S | 20 |
| 22 | FTS5 | P2 | M | — |
| 23 | Gestión de tags/listas | P1 | S/M | — |
| 24 | Frases en listas | P2 | S | — |
| 25 | Revisión de traducciones | P2 | M | — |
| 26 | Orden de trazos KanjiVG | P2 | M | ingesta SVG |
| 27 | Paleta de comandos `Ctrl+K` | P2 | M | 15 |
| 28 | Deshacer destructivo | P1 | S | — |
| 29 | Historial de búsqueda visible | P2 | S | — |
| 30 | Pruebas UI/migraciones | P1 | M | — |
| 31 | Logs/diagnóstico | P1 | S | — |
| 32 | Rendimiento de listas/FTS | P2 | M | 22 |
| 33 | Onboarding | P2 | M | — |
| 34 | Accesibilidad | P2 | M | — |
| 35 | Actualizaciones opt-in | P3 | M | — |
| 36 | i18n | P3 | L | — |

### Quick wins (≤ 1 día, alto impacto percibido)

1. Vista Práctica con estado vacío y botón “Ir al Aleatorizador”.
2. “Practicar esta tanda” en el Aleatorizador.
3. Persistir tamaño/posición de ventana.
4. `Ctrl+F` y `Ctrl+N`.
5. Renombrar/eliminar listas y tags.
6. Mostrar `word_part` si existe, con fallback y aviso.
7. Estados vacíos en Diccionario/Listas/Frases.
8. Botón “deshacer” en guardados/borrados simples.

---

## 12. Decisiones abiertas

Antes de implementar conviene cerrar estas decisiones:

1. **¿Qué es “dominada”?** ¿Nivel de dominio ≥ 4? ¿Intervalo ≥ 21 días? ¿Tres aciertos seguidos? Recomendación: `nivel_dominio >= 4` y hacerlo configurable.
2. **¿SRS simple o FSRS?** Recomendación: SM-2 simplificado para v1; FSRS si se quiere optimizar a largo plazo.
3. **¿Dos o tres botones de calificación?** Recomendación: dos visibles (“No / Sí”) con una tercera opción avanzada (“Fácil”).
4. **¿Se permite guardar una oración sin cumplir los objetivos?** Recomendación: sí, con aviso y marca.
5. **¿La verificación debe ser obligatoria?** Recomendación: no; es feedback, no un examen.
6. **¿Sudachi `core`, `small` o alternativa?** Depende del tamaño aceptable del ZIP y del tiempo de arranque. Medir.
7. **¿TTS con Qt o pyttsx3?** Recomendación: QtTextToSpeech con fallback.
8. **¿Importar APKG?** Recomendación: no en v1; CSV/TSV y “Notes in Plain Text”.
9. **¿Backup JSON o SQLite?** Recomendación: JSON para v1; SQLite si el volumen crece.
10. **¿Incluir la clave DeepL en el backup?** Recomendación: no por defecto; opt-in con aviso.
11. **¿Se puede modificar el diccionario maestro?** Recomendación: no; las palabras de usuario se marcan y se exportan aparte.
12. **¿Modo cliente incluye Práctica?** Recomendación: sí, con tokenizador local y sin Ollama.
13. **¿Se eliminan palabras del maestro?** Recomendación: ocultar/desactivar, no borrar; el maestro se actualiza desde la semilla.
14. **¿Idioma de la interfaz?** Español primero; i18n después.

---

## 13. Anexos técnicos

### 13.1 Esquema propuesto (resumen)

```sql
-- Tipos normalizados
ALTER TABLE word ADD COLUMN tipo_categoria TEXT;
CREATE INDEX IF NOT EXISTS idx_word_tipo_categoria ON word(tipo_categoria);

-- Marca de palabras de usuario (opción v1)
ALTER TABLE word ADD COLUMN es_usuario INTEGER NOT NULL DEFAULT 0;
ALTER TABLE word ADD COLUMN origen_dato TEXT DEFAULT 'jmdict'; -- jmdict | usuario | importado

-- Progreso/SRS
ALTER TABLE progreso ADD COLUMN repasos INTEGER NOT NULL DEFAULT 0;
ALTER TABLE progreso ADD COLUMN aciertos INTEGER NOT NULL DEFAULT 0;
ALTER TABLE progreso ADD COLUMN fallos INTEGER NOT NULL DEFAULT 0;
ALTER TABLE progreso ADD COLUMN racha INTEGER NOT NULL DEFAULT 0;
ALTER TABLE progreso ADD COLUMN nivel_dominio INTEGER NOT NULL DEFAULT 0;
ALTER TABLE progreso ADD COLUMN intervalo_dias INTEGER NOT NULL DEFAULT 0;
ALTER TABLE progreso ADD COLUMN facilidad REAL NOT NULL DEFAULT 2.5;
ALTER TABLE progreso ADD COLUMN proximo_repaso TEXT;
ALTER TABLE progreso ADD COLUMN ultimo_repaso TEXT;

CREATE TABLE IF NOT EXISTS repaso_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    word_id INTEGER NOT NULL,
    fecha TEXT NOT NULL,
    calificacion INTEGER NOT NULL,
    intervalo_dias INTEGER,
    facilidad REAL,
    FOREIGN KEY (word_id) REFERENCES word(id) ON DELETE CASCADE
);

-- Práctica
ALTER TABLE oracion ADD COLUMN sesion_id INTEGER;
ALTER TABLE oracion ADD COLUMN cumple_objetivos INTEGER;
ALTER TABLE oracion ADD COLUMN feedback_ia TEXT;

CREATE TABLE IF NOT EXISTS oracion_token (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    oracion_id INTEGER NOT NULL,
    surface TEXT,
    lemma TEXT,
    reading TEXT,
    pos TEXT,
    word_id INTEGER,
    FOREIGN KEY (oracion_id) REFERENCES oracion(id) ON DELETE CASCADE,
    FOREIGN KEY (word_id) REFERENCES word(id) ON DELETE SET NULL
);

-- Furigana
ALTER TABLE word_part ADD COLUMN origen TEXT DEFAULT 'heuristica';
ALTER TABLE word_part ADD COLUMN confianza TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS uq_word_part_orden ON word_part(word_id, orden);

-- Sesión (opcional)
CREATE TABLE IF NOT EXISTS sesion_estudio (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    creada_en TEXT DEFAULT CURRENT_TIMESTAMP,
    origen TEXT,
    filtros_json TEXT,
    word_ids_json TEXT
);
```

### 13.2 Ejemplo de CSV de importación

```csv
texto,lectura,significado_es,significado_en,tipo,jlpt,tags
話す,はなす,hablar,to speak,Godan verb,5,verbos;N5
静か,しずか,tranquilo,quiet,adjectival noun,5,adjetivos
勉強する,べんきょうする,estudiar,to study,suru verb,5,verbos;N5
```

### 13.3 Contrato propuesto del tokenizador

```python
@dataclass(frozen=True)
class Token:
    surface: str
    lemma: str
    reading: str
    pos: str

def tokenizar(texto: str) -> list[Token]:
    """Devuelve tokens; lista vacía si el analizador no está disponible."""

def palabras_usadas(
    texto: str,
    objetivos: Sequence[Mapping[str, Any]],
) -> dict[int, dict]:
    """Mapa word_id -> {usada, forma, confianza}."""
```

### 13.4 Contrato propuesto del SRS

```python
@dataclass
class EstadoRepaso:
    repasos: int
    aciertos: int
    fallos: int
    racha: int
    nivel_dominio: int
    intervalo_dias: int
    facilidad: float
    proximo_repaso: str | None

def programar(estado: EstadoRepaso, calificacion: int, hoy: date) -> EstadoRepaso:
    """Aplica SM-2 simplificado y devuelve el nuevo estado."""

def pendientes_hoy(conn, limite: int = 50) -> list[sqlite3.Row]:
    """Tarjetas con proximo_repaso <= hoy, ordenadas por fecha."""
```

### 13.5 Referencias de código útiles

| Tema | Archivo |
|---|---|
| Navegación y stack | `app/ui/main_window.py` |
| Sidebar | `app/ui/widgets/sidebar.py` |
| Aleatorizador | `app/ui/widgets/randomizer.py` |
| Ficha de palabra | `app/ui/widgets/detail_card.py` |
| Diccionario | `app/ui/widgets/dictionary_view.py` |
| Frases | `app/ui/widgets/phrases_view.py` |
| Listas / kanji | `app/ui/widgets/catalog_views.py` |
| Alta/edición de palabras | `app/ui/widgets/add_word_dialog.py` |
| Conjugaciones | `app/ui/widgets/conjugation_panel.py`, `app/services/conjugaciones.py` |
| Ollama | `app/services/refinador_ollama.py`, `app/services/control_traduccion.py` |
| Esquema | `app/data/esquema.sql`, `app/data/db.py` |
| Empaquetado | `scripts/construir_exe.py` |
| Ajustes | `app/ajustes.py`, `app/entorno.py` |

---

> **Cierre.** La lista original era correcta en el “qué”; este documento añade el “cómo”, el “qué falta antes” y los riesgos. Si hubiera que elegir solo tres cosas para la próxima versión: **Práctica con verificación y guardado**, **SRS básico sobre `progreso`** y **filtros del Aleatorizador con lista/tipo/dominio**. El resto se construye encima de esas tres.

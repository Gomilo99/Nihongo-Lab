# Prompt de implementación: conjugaciones y palabras asociadas a frases

> **Nota de estado (1.2.0):** este prompt es el diseño original y se conserva como referencia histórica. Las conjugaciones funcionan con el motor determinista de 17 formas, caché en SQLite y respaldo Ollama opcional; el ligado de frases usa `INSTR`, no SudachiPy empaquetado. Estado real en [DOCUMENTACION_TECNICA.md](DOCUMENTACION_TECNICA.md) §8 y §15.4.

Actúa como ingeniero senior de Python, SQLite y PySide6 dentro de este repositorio. Implementa el análisis morfológico de frases japonesas de forma incremental, offline-first y compatible con el sistema existente.

## Objetivo

Cuando el usuario guarde o edite una frase en `oracion.texto_ja`:

1. Segmentar la frase en palabras y partículas.
2. Resolver cada forma flexionada a su forma de diccionario cuando exista. Por ejemplo, `話しました` debe relacionarse con `話す` y `食べない` con `食べる`.
3. Guardar la forma observada, lectura y palabra canónica sin perder la información original.
4. Mantener las relaciones `oracion_word` existentes para que la frase aparezca desde la ficha de palabra.
5. Derivar los kanjis mediante `word_kanji` y permitir consultar desde una frase todos sus kanjis asociados.
6. Mostrar en la interfaz las palabras detectadas, su forma canónica, lectura, tipo y los kanjis enlazados.

## Restricciones

- Usa primero una solución local y reproducible. Prefiere SudachiPy o fugashi con un diccionario instalado; no dependas de una API online para guardar una frase.
- Reutiliza la arquitectura actual: servicios en `app/services`, acceso SQLite en `app/data`, vistas en `app/ui/widgets`.
- No reemplaces ni borres relaciones manuales existentes. Las relaciones automáticas deben poder recalcularse sin duplicados.
- No inventes significados ni niveles JLPT. Si una forma no se resuelve, guárdala como pendiente y muéstrala claramente.
- Conserva la compatibilidad con Python 3.11 y PySide6.
- Usa transacciones SQLite y consultas parametrizadas.

## Modelo de datos esperado

Evalúa el esquema actual y añade solo lo necesario. Una opción compatible es ampliar `oracion_word` con:

- `forma_observada TEXT NOT NULL`
- `lectura_observada TEXT`
- `lema TEXT`
- `origen_relacion TEXT NOT NULL DEFAULT 'automatico'`
- `confianza REAL`

Si SQLite no permite una migración directa segura, crea una migración idempotente que compruebe las columnas antes de añadirlas. Mantén `oracion_word.word_id` apuntando a la entrada canónica de `word` cuando se encuentre. Para tokens no resueltos, usa una tabla separada `oracion_token` en vez de crear palabras falsas.

Añade índices para `oracion_word.word_id`, `oracion_word.oracion_id` y, si procede, `oracion_token.oracion_id`.

## Servicio de análisis

Crea un servicio, por ejemplo `app/services/segmentacion.py`, con una API pequeña y testeable:

```python
def analizar_oracion(texto_ja: str, db_conn) -> list[dict]:
    """Devuelve tokens con forma observada, lema, lectura, tipo y word_id."""
```

El servicio debe:

- Normalizar solo lo necesario, sin modificar el texto original de la frase.
- Identificar la forma base proporcionada por el analizador morfológico.
- Buscar primero por lema y lectura en `word`.
- Intentar una coincidencia secundaria por texto exacto cuando el lema no exista.
- Resolver verbos, adjetivos y otras formas flexionadas sin asumir que todo token es un verbo.
- Evitar relacionar partículas y auxiliares con palabras incorrectas.
- Devolver diagnósticos suficientes para explicar tokens pendientes.

Separa el análisis morfológico de la persistencia. Crea otra función para reemplazar únicamente las relaciones automáticas de una frase dentro de una transacción.

## Conjugaciones

Añade una representación normalizada de conjugaciones, no una lista fija en la interfaz. Como mínimo contempla:

- diccionario
- masu
- te
- nai
- ta
- potencial
- volitivo
- pasiva
- causativa
- condicional
- imperativo
- progresiva con auxiliares cuando el analizador lo permita

El sistema debe consultar la información del analizador o un servicio de conjugación local antes que aplicar reglas manuales. Si hace falta una tabla de respaldo, sepárala en un módulo de dominio y añade pruebas para godan, ichidan, irregulares (`する`, `来る`) y adjetivos.

## Integración con la aplicación

- Al guardar una frase, ejecutar el análisis dentro de la operación de guardado y hacer `commit` solo si todas las escrituras principales son válidas.
- En la vista de frases, mostrar una línea compacta de palabras asociadas con `forma_observada → lema` cuando sean diferentes.
- Mostrar los kanjis únicos derivados de esas palabras y conservar los tags.
- En la ficha de palabra, listar frases encontradas tanto por forma canónica como por relación automática.
- En la ficha de kanji, listar frases cuyo análisis contiene palabras enlazadas a ese kanji.
- Añadir un estado visible para análisis pendiente o fallido, con una acción para reanalizar la frase.
- No bloquear la interfaz: si el análisis completo puede tardar, ejecutarlo en un worker de Qt y actualizar la tarjeta cuando finalice.

## Pruebas requeridas

Añade pruebas unitarias sin red para:

1. `話しました` → lema `話す`.
2. `食べない` → lema `食べる`.
3. `来られました` → lema `来る`, conservando la forma observada.
4. Una frase con partículas que no produzca palabras falsas.
5. Reanalizar una frase sin duplicar filas.
6. Derivar correctamente los kanjis únicos de dos palabras relacionadas.
7. Un token desconocido que quede pendiente y no contamine `word`.

Ejecuta `python -m compileall app scripts` y la suite de pruebas focalizada. Resume los cambios, las migraciones aplicadas y cualquier dependencia adicional.

Antes de editar, inspecciona las consultas existentes de `phrases_view.py`, `detail_card.py` y `kanji_graph.py`. Mantén los estilos y nombres de campos del proyecto salvo que una migración justifique el cambio.

# PROYECTO: "Nihongo Lab", aplicación de escritorio para practicar vocabulario y síntesis de oraciones en japonés

> **Estado actual (noviembre 2026):** este documento conserva los requisitos originales como referencia histórica. La implementación vigente es la **1.2.0**: base con 218.876 palabras y **0 glosas pendientes** de inglés a español (182.495 traducidas con MarianMT), versión centralizada en `app/version.py`, empaquetado con PyInstaller o Nuitka y distribución en GitHub Releases. Las fuentes y los detalles reales están en [README.md](README.md), [docs/GUIA_DESARROLLO.md](docs/GUIA_DESARROLLO.md) y [docs/DOCUMENTACION_TECNICA.md](docs/DOCUMENTACION_TECNICA.md). Algunas ideas de aquí (respaldo Jisho, fuentes tipográficas empaquetadas) no llegaron a implementarse.

## 1. Contexto y objetivo

Soy hispanohablante, estudio japonés (nivel A2-B1, libro Marugoto A2/B1, preparación JLPT N4-N3) y también juego Zelda y Pokémon en japonés. Quiero una aplicación de escritorio para PC (Windows como prioridad, idealmente multiplataforma) que:

1. Me dé palabras aleatorias de una base de datos local, filtradas por nivel JLPT o por lista personalizada.
2. Muestre cada palabra, verbo o kanji en un recuadro GRANDE y hermoso, con una tipografía japonesa legible.
4. Me permita crear y editar mi propio diccionario y mis listas (Marugoto, Zelda, Pokémon, etc.).
5. Me ayude a practicar la creación de oraciones y conversaciones con las palabras que me salgan.

Idioma de la interfaz: español. Los significados se muestran en español e inglés.

## 2. Stack técnico (usa esto salvo que justifiques una mejor opción)

- Python 3.11+
- Interfaz: PySide6 (Qt 6) con QSS para un diseño propio. Evita Tkinter.
- Base de datos: SQLite (módulo sqlite3 o SQLAlchemy), archivo único en la carpeta del usuario.
- Datos abiertos (NO hagas web scraping de JLPT Sensei ni de Jisho para la carga masiva):
    - JMdict y KANJIDIC2 (vía la librería `jamdict` y `jamdict-data`, o importación directa del XML). Incluyen glosas en inglés y, cuando existan, en español.
    - JmdictFurigana (alineación kanji-lectura por palabra, por ejemplo 話し = 話\[はな] + し).
    - Listas JLPT N5-N1 de la comunidad (repositorio open-anki-jlpt-decks, CSV de Tanos). Ten en cuenta que no existen listas oficiales del JLPT.
    - Tatoeba (opcional, frases de ejemplo ja-es).
- Procesamiento de texto: SudachiPy (o fugashi) para separar oraciones en palabras con forma de diccionario y lectura; `jaconv` o `pykakasi` para convertir entre hiragana, katakana y romaji.
- Traducción al español: primero el español de JMdict; para el resto de glosas inglesas se usa MarianMT (`Helsinki-NLP/opus-mt-en-es`) de forma masiva y se guarda en SQLite con `fuente_es = 'marianmt'`. En la 1.2.0 ese trabajo está completo (182.495 entradas, 0 pendientes). Ollama y DeepL son refineros opcionales bajo demanda. Nunca encadenes japonés→inglés→español: parte siempre del inglés ya obtenido.
- Respaldo online opcional: API no oficial de Jisho (`https://jisho.org/api/v1/search/words?keyword=...`) solo cuando la palabra no esté en la base local, con caché y pausas entre peticiones. Si no hay internet, la app debe seguir funcionando.
- Empaquetado final: PyInstaller o Nuitka (ambos en modo `onedir` recomendado), con semilla SQLite incluida y manifiesto SHA-256.

## 3. Modelo de datos (SQLite)

Tablas mínimas (puedes ampliarlas):

- word: id, texto (forma con kanji), lectura\_kana, romaji, tipo (verbo godan/ichidan, sustantivo, adjetivo-i, adjetivo-na, adverbio, etc.), jlpt (5..1 o NULL), significado\_en, significado\_es, fuente\_es ('jmdict' | 'traduccion\_auto' | 'manual'), usually\_kana (bool), nota, fecha\_creacion

- kanji: id, caracter, onyomi, kunyomi, significado\_en, significado\_es, trazos, jlpt, grado
- word\_kanji: word\_id, kanji\_id, posicion, lectura\_en\_palabra (por ejemplo 話 = はな en 話し). Esta tabla relaciona palabras y kanji.
- word\_part: desglose de la palabra por segmentos (kanji / okurigana / kana), con su lectura, para dibujar el desglose visual.
- lista: id, nombre, descripcion, color
- lista\_word: lista\_id, word\_id
- oracion: id, texto\_ja, traduccion\_es, fecha, origen ('mia' | 'tatoeba' | 'corregida')
- oracion\_word: oracion\_id, word\_id
- progreso (opcional): word\_id, veces\_vista, ultima\_vez, dificultad (para repetición espaciada simple)

Crea índices en texto, lectura\_kana, jlpt y en las claves de word\_kanji.

## 4. Funcionalidades

### 4.1 Aleatorizador (pantalla principal)

- Controles: cantidad de palabras (1-20), nivel JLPT (N5-N1, varios a la vez), lista personalizada, tipo de palabra (verbo, sustantivo, adjetivo...), y casilla "excluir las que ya domino".
- Botón grande "Sacar palabras" (atajo: barra espaciadora). Devuelve N palabras aleatorias sin repetir dentro de la misma tanda.
- Las palabras salen como tarjetas seleccionables. Al hacer clic en una, se abre el panel de detalle (4.2).
- Botón "Usar estas palabras para practicar" que lleva al modo práctica (4.6) con la tanda actual.

### 4.2 Tarjeta de detalle: el recuadro grande (requisito clave de diseño)

- Un recuadro central de gran tamaño (mínimo \~400x400 px, escalable con la ventana) que muestre la palabra o el kanji en tipografía enorme, con fondo tipo papel washi y marco elegante, para apreciar bien los trazos.
- Fuentes japonesas preferidas: "Klee One" o "Yuji Syuku" para el recuadro grande y "Noto Sans JP" / "Noto Serif JP" para el resto de la interfaz. **Estado real:** se usan como familias con fallback del sistema; no van empaquetadas en el ejecutable.
- Si la palabra tiene varios kanji, mostrar cada uno en su propia celda grande con líneas guía (cruz punteada tipo cuaderno de caligrafía / genkō yōshi).
- Debajo del recuadro, la ficha con:
    - Palabra con kanji, lectura en hiragana y romaji.
    - Desglose visual, por ejemplo para 話し: \[話 = はな] + \[し = okurigana], seguido de la lectura completa はなし.
    - Para verbos: forma de diccionario y conjugaciones básicas (ます, て, ない, た, potencial), con el grupo verbal indicado.
    - Significado en español y en inglés, con una etiqueta que indique si el español es de diccionario, traducción automática o manual.
    - Nivel JLPT con una insignia de color por nivel.
    - Chips de kanji asociados: al hacer clic se navega al nodo del kanji (4.3).
    - Frases de ejemplo (Tatoeba, si está cargado).
- Soportar hiragana, katakana, kanji y mezclas; las palabras en katakana (nombres de Pokémon, préstamos) se muestran igual de grandes.
- Botón para copiar la palabra y botón para reproducir la pronunciación (opcional, TTS del sistema).

### 4.3 Información de kanji
- Ficha compacta del kanji: carácter, lecturas, significados, número de trazos y nivel cuando estén disponibles.
- Lista de palabras de la base que contienen ese kanji, agrupadas por nivel N5→N1, con enlace a cada una.
- Al ingresar una palabra nueva, los kanji que ya existan se reutilizan y los que no existan se crean automáticamente desde KANJIDIC2.

### 4.4 Diccionario editable

- Agregar palabra: escribo la palabra (kanji, kana o ambos) y opcionalmente la lectura. La app:
    1. La busca en JMdict local (si no está, en Jisho como respaldo).
    2. Si hay varias coincidencias, me muestra los candidatos para elegir.
    3. Descompone los kanji con JmdictFurigana, crea los nodos que falten y los enlaza.
    4. Rellena glosa en inglés; el español viene de JMdict o, si falta, de traducción automática (marcada como tal).
    5. Me deja revisar y editar todos los campos antes de guardar.
    
- Palabras escritas solo en hiragana: si la lectura corresponde a una o más palabras con kanji, sugerir los candidatos (por ejemplo はし → 橋 / 箸 / 端) con su significado para que elija. Si JMdict marca la palabra como "normalmente escrita en kana" (etiqueta `uk`), no proponer kanji.
- Editar y eliminar palabras, y editar el significado en español manualmente (esto prevalece sobre cualquier traducción automática).
- Traducir glosas inglesas al español con MarianMT desde el botón «Traducir pendientes (EN → ES)» de la build completa; en 1.2.0 la base ya llega con 0 pendientes. El resultado se guarda localmente con su fuente.
- Importar desde CSV/TXT (una palabra por línea o con columnas) y exportar listas a CSV y a JSON.
- Crear, editar y eliminar frases propias con traducción española, tags y listas.
- Al guardar una frase, enlazar las palabras reconocidas y mostrar desde la ficha de cada palabra todas las frases en las que aparece.

### 4.5 Listas

- Crear, renombrar, colorear y eliminar listas (Marugoto A2B1, Zelda, Pokémon, N4 Verbos, etc.).
- Una palabra puede estar en varias listas.
- Listas JLPT N5-N1 precargadas como listas del sistema.

### 4.6 Modo práctica de síntesis

- Muestra las palabras de la tanda actual y un área de texto para que escriba mis propias oraciones en japonés usándolas.
- Marca automáticamente qué palabras de la tanda usé en mi oración (con segmentación morfológica y forma de diccionario, para que cuente "話しました" como 話す).
- Guarda mis oraciones en el historial, con traducción al español que yo puedo escribir.
- Modo "mini conversación": una pregunta sencilla en japonés usando las palabras de la tanda, para que yo responda.
- Opcional y desactivable: corrección de mis oraciones con la API de un modelo de lenguaje (la clave API se guarda localmente en ajustes; si no hay clave, la función queda oculta). Debe devolver: oración corregida, explicación breve en español y una versión más natural.
- Modo repaso tipo flashcard (lado A: japonés, lado B: lectura + significado), con "la sabía / no la sabía" que alimenta la tabla de progreso.

## 5. Diseño visual (quiero algo realmente bonito)

- Estética: japonesa moderna y minimalista. Inspiración en papel washi, tinta sumi y detalles en rojo bermellón (shu-iro). Mucho espacio en blanco, esquinas redondeadas, sombras suaves.
- Tema claro (papel crema, tinta casi negra, acento bermellón) y tema oscuro (grafito, texto marfil, acento bermellón suave). Selector de tema en ajustes, guardado entre sesiones.
- Colores por nivel JLPT: N5 verde, N4 azul, N3 amarillo-dorado, N2 naranja, N1 rojo/púrpura. Aplicados a insignias y bordes de tarjeta.
- Navegación lateral con iconos: Aleatorizador, Diccionario, Frases, Listas, Práctica, Ajustes.
- Animaciones sutiles: aparición suave de tarjetas y transición al voltear flashcards.
- Ventana redimensionable, tamaño mínimo 1100x700, recordar tamaño y posición. Layout responsivo: el recuadro grande crece con la ventana.
- Tipografía legible en tamaños grandes; tamaño del recuadro principal ajustable con un deslizador.
- Atajos de teclado: espacio (nueva tanda), flechas (navegar tarjetas), Ctrl+F (buscar), Ctrl+N (nueva palabra).
- Búsqueda global en la barra superior: acepta kanji, kana, romaji, español o inglés, con resultados mientras escribo.

## 6. Requisitos no funcionales

- Funciona 100% offline salvo traducción automática y respaldo de Jisho.
- Rendimiento: la base puede crecer a decenas de miles de entradas (JMdict completo) y la interfaz no debe congelarse. Las importaciones y las llamadas de red van en hilos de trabajo (QThread) con barra de progreso.
- La carga inicial de datos (JMdict, KANJIDIC2 y listas JLPT) se hace una sola vez mediante un script o asistente de primera ejecución, y es idempotente (se puede repetir sin duplicar datos).
- Manejo de errores amable: sin internet, palabra no encontrada, archivo corrupto, API caída. Mensajes en español.
- Respaldo: botón para exportar e importar toda la base de usuario (palabras propias, listas, oraciones, progreso) en un solo archivo.
- Código limpio: arquitectura por capas (datos / servicios / interfaz), tipado con type hints, docstrings en español, y pruebas con pytest para los servicios críticos (búsqueda, descomposición de kanji, segmentación, traducción de respaldo).
- Licencias: guardar y mostrar en "Acerca de" las atribuciones de JMdict, KANJIDIC2 (EDRDG, CC BY-SA), JmdictFurigana, Tatoeba (CC BY 2.0 FR) y las fuentes usadas.
- No inventes datos: si un dato no está disponible en las fuentes, déjalo vacío o márcalo como pendiente.

## 7. Estructura de proyecto sugerida
```
   nihongo\_lab/
     app/
       main.py
       ui/            (ventanas, widgets, estilos QSS, temas)
      ui/widgets/    (tarjeta\_grande, ficha\_kanji, frases, chip\_kanji...)
       services/      (importador, busqueda, traduccion, segmentador, practica)
       data/          (modelos, repositorios, esquema.sql)
      assets/        (fuentes, iconos)
     tests/
     scripts/         (cargar\_datos.py)
     requirements.txt
     README.md
```

## 8. Forma de trabajo (importante)

Trabaja por fases y detente al final de cada una para que yo la pruebe antes de continuar:

- Fase 1: esquema SQLite, script de carga (JMdict, KANJIDIC2, JmdictFurigana y listas JLPT) y una consulta que devuelva N palabras aleatorias de un nivel con su ficha completa, probada desde consola.
- Fase 2: ventana principal con el tema visual, navegación lateral, aleatorizador y tarjeta de detalle con el recuadro grande y desglose de kanji/lecturas.
- Fase 3: ficha de kanji y consulta de palabras relacionadas.
- Fase 4: diccionario editable (agregar, editar, eliminar), sugerencias para palabras en hiragana, traducción de respaldo, importación/exportación y listas.
- Fase 5: pegar oraciones y segmentarlas, modo práctica y flashcards.
- Fase 6: pulido visual, atajos, pruebas, README y empaquetado a .exe.

La aplicación se desarrolla por fases y cada fase debe quedar ejecutable en Windows, con instrucciones claras para instalarla y probarla.
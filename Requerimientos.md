\# PROYECTO: "Nihongo Lab", aplicación de escritorio para practicar vocabulario y síntesis de oraciones en japonés



\## 1. Contexto y objetivo



Soy hispanohablante, estudio japonés (nivel A2-B1, libro Marugoto A2/B1, preparación JLPT N4-N3) y también juego Zelda y Pokémon en japonés. Quiero una aplicación de escritorio para PC (Windows como prioridad, idealmente multiplataforma) que:



1\. Me dé palabras aleatorias de una base de datos local, filtradas por nivel JLPT o por lista personalizada.

2\. Muestre cada palabra, verbo o kanji en un recuadro GRANDE y hermoso, donde se aprecien bien los trazos.

3\. Relacione palabras y kanji como un grafo (un kanji conecta con todas las palabras que lo usan, de N5 a N1).

4\. Me permita crear y editar mi propio diccionario y mis listas (Marugoto, Zelda, Pokémon, etc.).

5\. Me ayude a practicar la creación de oraciones y conversaciones con las palabras que me salgan.



Idioma de la interfaz: español. Los significados se muestran en español e inglés.



\## 2. Stack técnico (usa esto salvo que justifiques una mejor opción)



\- Python 3.11+

\- Interfaz: PySide6 (Qt 6) con QSS para un diseño propio. Evita Tkinter.

\- Base de datos: SQLite (módulo sqlite3 o SQLAlchemy), archivo único en la carpeta del usuario.

\- Datos abiertos (NO hagas web scraping de JLPT Sensei ni de Jisho para la carga masiva):

&#x20; - JMdict y KANJIDIC2 (vía la librería `jamdict` y `jamdict-data`, o importación directa del XML). Incluyen glosas en inglés y, cuando existan, en español.

&#x20; - JmdictFurigana (alineación kanji-lectura por palabra, por ejemplo 話し = 話\[はな] + し).

&#x20; - KanjiVG (SVG con el orden y la forma de los trazos de cada kanji).

&#x20; - Listas JLPT N5-N1 de la comunidad (repositorio open-anki-jlpt-decks, CSV de Tanos). Ten en cuenta que no existen listas oficiales del JLPT.

&#x20; - Tatoeba (opcional, frases de ejemplo ja-es).

\- Procesamiento de texto: SudachiPy (o fugashi) para separar oraciones en palabras con forma de diccionario y lectura; `jaconv` o `pykakasi` para convertir entre hiragana, katakana y romaji.

\- Traducción de respaldo al español: primero el español de JMdict; si no existe, traducir la glosa en inglés con `deep-translator` (Google Translate) o `argostranslate` (offline). Nunca encadenes japonés→inglés→español: parte siempre del inglés ya obtenido.

\- Respaldo online opcional: API no oficial de Jisho (`https://jisho.org/api/v1/search/words?keyword=...`) solo cuando la palabra no esté en la base local, con caché y pausas entre peticiones. Si no hay internet, la app debe seguir funcionando.

\- Empaquetado final: PyInstaller para generar un .exe.



\## 3. Modelo de datos (SQLite)



Tablas mínimas (puedes ampliarlas):



\- word: id, texto (forma con kanji), lectura\_kana, romaji, tipo (verbo godan/ichidan, sustantivo, adjetivo-i, adjetivo-na, adverbio, etc.), jlpt (5..1 o NULL), significado\_en, significado\_es, fuente\_es ('jmdict' | 'traduccion\_auto' | 'manual'), usually\_kana (bool), nota, fecha\_creacion

\- kanji: id, caracter, onyomi, kunyomi, significado\_en, significado\_es, trazos, jlpt, grado, svg\_kanjivg

\- word\_kanji: word\_id, kanji\_id, posicion, lectura\_en\_palabra (por ejemplo 話 = はな en 話し). Esta tabla es el "grafo" palabra↔kanji.

\- word\_part: desglose de la palabra por segmentos (kanji / okurigana / kana), con su lectura, para dibujar el desglose visual.

\- lista: id, nombre, descripcion, color

\- lista\_word: lista\_id, word\_id

\- oracion: id, texto\_ja, traduccion\_es, fecha, origen ('mia' | 'tatoeba' | 'corregida')

\- oracion\_word: oracion\_id, word\_id

\- progreso (opcional): word\_id, veces\_vista, ultima\_vez, dificultad (para repetición espaciada simple)



Crea índices en texto, lectura\_kana, jlpt y en las claves de word\_kanji.



\## 4. Funcionalidades



\### 4.1 Aleatorizador (pantalla principal)

\- Controles: cantidad de palabras (1-20), nivel JLPT (N5-N1, varios a la vez), lista personalizada, tipo de palabra (verbo, sustantivo, adjetivo...), y casilla "excluir las que ya domino".

\- Botón grande "Sacar palabras" (atajo: barra espaciadora). Devuelve N palabras aleatorias sin repetir dentro de la misma tanda.

\- Las palabras salen como tarjetas seleccionables. Al hacer clic en una, se abre el panel de detalle (4.2).

\- Botón "Usar estas palabras para practicar" que lleva al modo práctica (4.6) con la tanda actual.



\### 4.2 Tarjeta de detalle: el recuadro grande (requisito clave de diseño)

\- Un recuadro central de gran tamaño (mínimo \~400x400 px, escalable con la ventana) que muestre la palabra o el kanji en tipografía enorme, con fondo tipo papel washi y marco elegante, para apreciar bien los trazos.

\- Fuentes japonesas incluidas en la app (empaquetadas, no dependientes del sistema): una de estilo escolar/caligráfico como "Klee One" o "Yuji Syuku" para el recuadro grande, y "Noto Sans JP" / "Noto Serif JP" para el resto de la interfaz.

\- Si la palabra tiene varios kanji, mostrar cada uno en su propia celda grande con líneas guía (cruz punteada tipo cuaderno de caligrafía / genkō yōshi).

\- Botón "Ver orden de trazos": animación del orden de trazos del kanji usando KanjiVG (cada trazo se dibuja progresivamente, con número de trazo, control de velocidad, pausa, repetir y avance trazo a trazo).

\- Debajo del recuadro, la ficha con:

&#x20; - Palabra con kanji, lectura en hiragana y romaji.

&#x20; - Desglose visual, por ejemplo para 話し: \[話 = はな] + \[し = okurigana], seguido de la lectura completa はなし.

&#x20; - Para verbos: forma de diccionario y conjugaciones básicas (ます, て, ない, た, potencial), con el grupo verbal indicado.

&#x20; - Significado en español y en inglés, con una etiqueta que indique si el español es de diccionario, traducción automática o manual.

&#x20; - Nivel JLPT con una insignia de color por nivel.

&#x20; - Chips de kanji asociados: al hacer clic se navega al nodo del kanji (4.3).

&#x20; - Frases de ejemplo (Tatoeba, si está cargado).

\- Soportar hiragana, katakana, kanji y mezclas; las palabras en katakana (nombres de Pokémon, préstamos) se muestran igual de grandes.

\- Botón para copiar la palabra y botón para reproducir la pronunciación (opcional, TTS del sistema).



\### 4.3 Vista de kanji y grafo

\- Ficha de kanji: el carácter enorme, onyomi, kunyomi, significados en español e inglés, número de trazos, nivel, radical, y animación de trazos.

\- Lista de TODAS las palabras de la base que contienen ese kanji, agrupadas por nivel N5→N1, con enlace a cada una.

\- Vista de grafo interactiva (QGraphicsView o similar): nodo central = kanji, nodos vecinos = palabras que lo usan, coloreados por nivel JLPT. Se puede arrastrar, hacer zoom, y al hacer doble clic en una palabra se re-centra el grafo en ella o en otro de sus kanji.

\- Al ingresar una palabra nueva, los kanji que ya existan se reutilizan y los que no existan se crean automáticamente desde KANJIDIC2.



\### 4.4 Diccionario editable

\- Agregar palabra: escribo la palabra (kanji, kana o ambos) y opcionalmente la lectura. La app:

&#x20; 1. La busca en JMdict local (si no está, en Jisho como respaldo).

&#x20; 2. Si hay varias coincidencias, me muestra los candidatos para elegir.

&#x20; 3. Descompone los kanji con JmdictFurigana, crea los nodos que falten y los enlaza.

&#x20; 4. Rellena glosa en inglés; el español viene de JMdict o, si falta, de traducción automática (marcada como tal).

&#x20; 5. Me deja revisar y editar todos los campos antes de guardar.

\- Palabras escritas solo en hiragana: si la lectura corresponde a una o más palabras con kanji, sugerir los candidatos (por ejemplo はし → 橋 / 箸 / 端) con su significado para que elija. Si JMdict marca la palabra como "normalmente escrita en kana" (etiqueta `uk`), no proponer kanji.

\- Editar y eliminar palabras, y editar el significado en español manualmente (esto prevalece sobre cualquier traducción automática).

\- Importar desde CSV/TXT (una palabra por línea o con columnas) y exportar listas a CSV y a JSON.

\- Pegar una oración completa (por ejemplo, de Zelda): la app la segmenta, muestra cada palabra con lectura y significado, marca cuáles ya tengo y me deja agregar las nuevas a una lista con un clic.



\### 4.5 Listas

\- Crear, renombrar, colorear y eliminar listas (Marugoto A2B1, Zelda, Pokémon, N4 Verbos, etc.).

\- Una palabra puede estar en varias listas.

\- Listas JLPT N5-N1 precargadas como listas del sistema.



\### 4.6 Modo práctica de síntesis

\- Muestra las palabras de la tanda actual y un área de texto para que escriba mis propias oraciones en japonés usándolas.

\- Marca automáticamente qué palabras de la tanda usé en mi oración (con segmentación morfológica y forma de diccionario, para que cuente "話しました" como 話す).

\- Guarda mis oraciones en el historial, con traducción al español que yo puedo escribir.

\- Modo "mini conversación": una pregunta sencilla en japonés usando las palabras de la tanda, para que yo responda.

\- Opcional y desactivable: corrección de mis oraciones con la API de un modelo de lenguaje (la clave API se guarda localmente en ajustes; si no hay clave, la función queda oculta). Debe devolver: oración corregida, explicación breve en español y una versión más natural.

\- Modo repaso tipo flashcard (lado A: japonés, lado B: lectura + significado), con "la sabía / no la sabía" que alimenta la tabla de progreso.



\## 5. Diseño visual (quiero algo realmente bonito)



\- Estética: japonesa moderna y minimalista. Inspiración en papel washi, tinta sumi y detalles en rojo bermellón (shu-iro). Mucho espacio en blanco, esquinas redondeadas, sombras suaves.

\- Tema claro (papel crema, tinta casi negra, acento bermellón) y tema oscuro (grafito, texto marfil, acento bermellón suave). Selector de tema en ajustes, guardado entre sesiones.

\- Colores por nivel JLPT: N5 verde, N4 azul, N3 amarillo-dorado, N2 naranja, N1 rojo/púrpura. Aplicados a insignias, bordes de tarjeta y nodos del grafo.

\- Navegación lateral con iconos: Aleatorizador, Diccionario, Kanji/Grafo, Listas, Práctica, Ajustes.

\- Animaciones sutiles: aparición suave de tarjetas, transición al voltear flashcards, trazo animado de kanji.

\- Ventana redimensionable, tamaño mínimo 1100x700, recordar tamaño y posición. Layout responsivo: el recuadro grande crece con la ventana.

\- Tipografía legible en tamaños grandes; tamaño del recuadro principal ajustable con un deslizador.

\- Atajos de teclado: espacio (nueva tanda), flechas (navegar tarjetas), Ctrl+F (buscar), Ctrl+N (nueva palabra).

\- Búsqueda global en la barra superior: acepta kanji, kana, romaji, español o inglés, con resultados mientras escribo.



\## 6. Requisitos no funcionales



\- Funciona 100% offline salvo traducción automática y respaldo de Jisho.

\- Rendimiento: la base puede crecer a decenas de miles de entradas (JMdict completo) y la interfaz no debe congelarse. Las importaciones y las llamadas de red van en hilos de trabajo (QThread) con barra de progreso.

\- La carga inicial de datos (JMdict, KANJIDIC2, KanjiVG, listas JLPT) se hace una sola vez mediante un script o asistente de primera ejecución, y es idempotente (se puede repetir sin duplicar datos).

\- Manejo de errores amable: sin internet, palabra no encontrada, archivo corrupto, API caída. Mensajes en español.

\- Respaldo: botón para exportar e importar toda la base de usuario (palabras propias, listas, oraciones, progreso) en un solo archivo.

\- Código limpio: arquitectura por capas (datos / servicios / interfaz), tipado con type hints, docstrings en español, y pruebas con pytest para los servicios críticos (búsqueda, descomposición de kanji, segmentación, traducción de respaldo).

\- Licencias: guardar y mostrar en "Acerca de" las atribuciones de JMdict, KANJIDIC2 (EDRDG, CC BY-SA), KanjiVG (CC BY-SA 3.0), JmdictFurigana, Tatoeba (CC BY 2.0 FR) y las fuentes usadas.

\- No inventes datos: si un dato no está disponible en las fuentes, déjalo vacío o márcalo como pendiente.



\## 7. Estructura de proyecto sugerida



&#x20;   nihongo\_lab/

&#x20;     app/

&#x20;       main.py

&#x20;       ui/            (ventanas, widgets, estilos QSS, temas)

&#x20;       ui/widgets/    (tarjeta\_grande, orden\_trazos, grafo\_kanji, chip\_kanji...)

&#x20;       services/      (importador, busqueda, traduccion, segmentador, practica)

&#x20;       data/          (modelos, repositorios, esquema.sql)

&#x20;       assets/        (fuentes, iconos, kanjivg)

&#x20;     tests/

&#x20;     scripts/         (cargar\_datos.py)

&#x20;     requirements.txt

&#x20;     README.md



\## 8. Forma de trabajo (importante)



Trabaja por fases y detente al final de cada una para que yo la pruebe antes de continuar:



\- Fase 1: esquema SQLite, script de carga (JMdict, KANJIDIC2, JmdictFurigana, listas JLPT, KanjiVG) y una consulta que devuelva N palabras aleatorias de un nivel con su ficha completa, probada desde consola.

\- Fase 2: ventana principal con el tema visual, navegación lateral, aleatorizador y tarjeta de detalle con el recuadro grande y desglose de kanji/lecturas.

\- Fase 3: animación de orden de trazos con KanjiVG, vista de kanji y grafo interactivo.

\- Fase 4: diccionario editable (agregar, editar, eliminar), sugerencias para palabras en hiragana, traducción de respaldo, importación/exportación y listas.

\- Fase 5: pegar oraciones y segmentarlas, modo práctica, flashcards y corrección opcional con IA.

\- Fase 6: pulido visual, atajos, pruebas, README y empaquetado a .exe.



Antes de empezar la Fase 1, confirma las decisiones técnicas clave (librerías, fuente de los CSV de JLPT, formato de KanjiVG) y dime cualquier duda o riesgo que veas. Después entrega código completo y ejecutable, con instrucciones claras para instalar y correr cada fase en Windows.


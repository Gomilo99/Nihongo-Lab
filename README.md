<p align="center">
  <img src="art/Logo_日本語.png" alt="Nihongo Lab" width="180">
</p>

# Nihongo Lab

Aplicación de escritorio para practicar japonés: vocabulario, kanji y creación de frases. Funciona **sin conexión**: la base de datos va incluida en la descarga y todo se guarda en tu equipo.

## ¿Qué puedo hacer?

- **Aleatorizador**: palabras de JMdict con filtros por nivel (`Todos`, `N5`…`N1`).
- **Ficha de palabra**: lectura, romaji, glosas, tipo gramatical y chips de kanji que llevan a su ficha y a las palabras relacionadas.
- **Diccionario**: búsqueda entre las palabras cargadas por japonés, lectura o romaji.
- **Kanji / Usos**: lecturas *onyomi*/*kunyomi*, significado, trazos, grado y nivel JLPT cuando está disponible, además de las palabras que lo usan.
- **Frases**: guarda frases japonesas con traducción, etiquetas y listas; consúltalas desde cada palabra.
- **Listas**: organiza vocabulario y frases, incluidas las listas JLPT si se importaron.
- **Ajustes**: tema claro/oscuro, preferencias que se conservan entre sesiones y botón **Ver créditos completos…** (licencias, fuentes de datos, IA, privacidad y diagnóstico).
- **Traducción pendiente** (build completa): desde el Diccionario o Ajustes, botón «Traducir pendientes (EN → ES) con MarianMT» con contador, progreso y botón de detener. Traduce solo las glosas inglesas que aún no tienen español, sin pisar traducciones manuales ni revisadas.

> La **versión cliente** funciona 100 % en local: no incluye traducción automática, no contacta con servicios externos y no descarga modelos.

## Primeros pasos

1. Descarga el ZIP de **Nihongo Lab Cliente** y descomprímelo en una carpeta estable, por ejemplo `Documentos\Nihongo Lab`.
2. Abre `Nihongo Lab Cliente.exe`. No necesitas instalar Python ni descargar datos.
3. En el primer arranque se restaura la base incluida (`nihongo_lab.db`) y se crean `ajustes.json` y la carpeta de datos.
4. Empieza por **Aleatorizador** o busca una palabra en **Diccionario**.

**Requisitos:** Windows 10/11. Sin conexión a Internet.

## Capturas

| Aleatorizador | Diccionario |
| --- | --- |
| ![Aleatorizador](art/screenshot_randomizer.png) | ![Diccionario](art/screenshot_dictionary.png) |

| Ficha de vocabulario | Kanji y JLPT |
| --- | --- |
| ![Vocabulario](art/screenshot_vocabulary.png) | ![Kanji JLPT](art/screenshot_kanji_jlpt.png) |

| Índice de kanji | Listas |
| --- | --- |
| ![Kanji](art/screenshot_kanji_list.png) | ![Listas](art/screenshot_list.png) |

## ¿Dónde se guardan mis datos?

Junto al ejecutable se crean `nihongo_lab.db` y `ajustes.json`. Si esa carpeta no admite escritura (por ejemplo, dentro de `Program Files`), se usa `%APPDATA%\NihongoLab`. No borres esos archivos si quieres conservar tus frases, listas, etiquetas y preferencias.

## Preguntas rápidas

- **¿Necesita Internet?** No. La versión cliente es completamente local.
- **¿Puedo llevarlo en un USB?** Sí: copia la carpeta descomprimida completa, no solo el `.exe`.
- **¿Trae listas JLPT?** Solo si se importaron. JMdict no clasifica vocabulario por nivel y el JLPT no publica listas oficiales; los niveles del campo `jlpt` nunca se inventan.
- **¿Cómo compruebo que la instalación está bien?** Desde la carpeta de la app, ejecuta `& ".\Nihongo Lab Cliente.exe" --verificar`. Se crea `verificacion.json` con el resultado.

## ¿Eres desarrollador?

La instalación desde fuentes, la compilación con PyInstaller/Nuitka, las versiones disponibles, la semilla de la base, los modelos offline y la verificación de paquetes están en [docs/GUIA_DESARROLLO.md](docs/GUIA_DESARROLLO.md). El detalle de la arquitectura interna está en [docs/DOCUMENTACION_TECNICA.md](docs/DOCUMENTACION_TECNICA.md).

## Créditos

**Hecho por Jesús Hernández (Gomilo99) con ayuda de IA.** Algunas traducciones pueden tener errores: revisa siempre el significado en español antes de darlo por bueno.

La versión, el perfil de build y el commit aparecen en la barra lateral. En
**Ajustes → Ver créditos completos…** encontrarás cinco secciones: resumen y
estado de los datos, fuentes y licencias, detalle de traducción e IA,
privacidad y avisos de terceros. El botón **Copiar diagnóstico** prepara un
texto con la versión y el estado de los servicios para reportar incidencias
(nunca incluye tu clave de DeepL).

- **Código**: licencia MIT, © 2026 Jesús Hernández (Gomilo99). Repositorio: <https://github.com/Gomilo99/Nihongo-Lab>. [Reportar un error](https://github.com/Gomilo99/Nihongo-Lab/issues).
- **Datos**: JMdict y KANJIDIC2 © EDRDG (CC BY-SA 3.0), JmdictFurigana, Wikcionario (CC BY-SA 3.0), Tatoeba (CC BY 2.0 FR) y KanjiVG (CC BY-SA 3.0). Las listas JLPT son comunitarias, **no oficiales**.
- **IA**: MarianMT (`Helsinki-NLP/opus-mt-en-es`, Apache-2.0), Ollama con `qwen2.5:7b` y DeepL (servicio propietario con clave del usuario). Las traducciones manuales y revisadas nunca se sobrescriben.
- **Fuentes tipográficas**: Klee One, Yuji Syuku, Noto Sans JP y Noto Serif JP (SIL OFL 1.1).
- **Privacidad**: sin telemetría. La versión cliente no abre conexiones; la completa solo descarga el modelo MarianMT la primera vez y contacta con Ollama o DeepL si tú lo «pides» expresamente. Todo se guarda en tu equipo.

La relación completa de bibliotecas, modelos y licencias está en
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

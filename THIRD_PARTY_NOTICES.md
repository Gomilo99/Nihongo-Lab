# Avisos de terceros — Nihongo Lab

Nihongo Lab se construye sobre datos, modelos, fuentes tipográficas y bibliotecas
creadas por otras personas. Se enumeran aquí con su licencia y procedencia. Este
archivo se incluye en las distribuciones y se puede abrir desde
**Ajustes → Ver créditos completos → Avisos**.

La licencia del código de Nihongo Lab es **MIT** (ver [`LICENSE`](LICENSE)).
Copyright (c) 2026 Jesús Hernández (Gomilo99), también publicado como «Yisus H».

## Datos del diccionario

| Recurso | Uso en la app | Procedencia y licencia |
| --- | --- | --- |
| **JMdict** | Entradas de vocabulario, lecturas, tipos y glosas en inglés/español | © Electronic Dictionaries Research Group (EDRDG). Licencia Creative Commons **BY-SA 3.0** según las condiciones de EDRDG: <https://www.edrdg.org/edrdg/licence.html> |
| **KANJIDIC2** | Kanji, lecturas *on/kun*, grados y trazos | © EDRDG, Creative Commons **BY-SA 3.0**: <https://www.edrdg.org/edrdg/licence.html> |
| **JmdictFurigana** | Desglose kanji/lectura para el furigana | Derivado de JMdict; Creative Commons **BY-SA**. Proyecto: <https://github.com/Doublevil/JmdictFurigana> |
| **Wikcionario** (volcado `kaikki.org/wiktextract`) | Definiciones en español de la ingesta local | Texto de Wikcionario bajo Creative Commons **BY-SA 3.0**: <https://es.wiktionary.org/wiki/Wikcionario:Copyrights> |
| **Tatoeba** | Frases de ejemplo incluidas en la base | Creative Commons **BY 2.0 FR**: <https://tatoeba.org/eng/terms_of_use> |
| **KanjiVG** | SVG de trazos de kanji (cuando se importan) | © Ulrich Apel, Creative Commons **BY-SA 3.0**: <https://kanjivg.tagaini.net/> |
| **Listas JLPT** (`data/jlpt/N?.csv`) | Niveles y listas N5–N1 cuando se importan | Curadas para este proyecto a partir de listas comunitarias; **no son listas oficiales** del JLPT. |

JMdict y KANJIDIC2 no publican una lista oficial de niveles JLPT: los valores
`jlpt` se toman de esas listas comunitarias y nunca se inventan cuando faltan.
La fecha de los datos es la de la semilla incluida en cada distribución.

## Modelos y servicios de traducción

| Recurso | Uso | Licencia / condiciones |
| --- | --- | --- |
| **Helsinki-NLP/opus-mt-en-es** | MarianMT, glosas inglés → español (offline tras la descarga) | Revisión fijada en `app/services/modelos_offline.py`; licencia declarada **Apache-2.0** en el manifiesto del proyecto. Los corpus OPUS-MT originales pueden tener condiciones **CC-BY-4.0**: <https://github.com/Helsinki-NLP/OPUS-MT> |
| **Ollama** + **qwen2.5:7b** | Refinado opcional de matices en local | Ollama (MIT): <https://github.com/ollama/ollama>; Qwen2.5 (Apache-2.0): <https://github.com/QwenLM/Qwen2.5>. El modelo se descarga por separado y no se distribuye con la app. |
| **DeepL API** | Re-traducción de precisión bajo demanda | Servicio propietario; se usa solo si el usuario configura su propia clave y está sujeto a los términos de DeepL y a su cuota: <https://www.deepl.com/terms>. La clave nunca se envía a otro destino ni se incluye en los builds. |

Los resultados de MarianMT, Ollama y DeepL son automáticos y pueden ser
incorrectos: las traducciones manuales y las entradas marcadas como revisadas
nunca se sobrescriben.

## Fuentes tipográficas

La interfaz solicita **Klee One**, **Yuji Syuku**, **Noto Serif JP** y
**Noto Sans JP**, con fallback a fuentes del sistema. No se distribuyen dentro
del paquete.

- Klee One: SIL Open Font License 1.1 — <https://github.com/googlefonts/klee-one>
- Yuji Syuku: SIL Open Font License 1.1 — <https://fonts.google.com/specimen/Yuji+Syuku>
- Noto Sans JP y Noto Serif JP: SIL Open Font License 1.1 — <https://github.com/notofonts/noto-cjk>

## Bibliotecas incluidas en la build completa

| Biblioteca | Licencia |
| --- | --- |
| PySide6 (Qt for Python) | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (y opción comercial) — <https://www.qt.io/licensing/> |
| pykakasi | GPL-3.0-or-later — <https://github.com/miurahr/pykakasi> |
| jaconv | MIT — <https://github.com/ikegami-yukino/jaconv> |
| SudachiPy / sudachidict-core (desarrollo; se excluyen del build) | Apache-2.0 — <https://github.com/WorksApplications/sudachi.rs> |
| requests | Apache-2.0 — <https://requests.readthedocs.io/> |
| tqdm | MPL-2.0 AND MIT — <https://github.com/tqdm/tqdm> |
| transformers | Apache-2.0 — <https://github.com/huggingface/transformers> |
| torch | Apache-2.0 con componentes BSD/BSL/MIT — <https://github.com/pytorch/pytorch> |
| sentencepiece | Apache-2.0 — <https://github.com/google/sentencepiece> |
| deepl (SDK oficial, opcional) | MIT — <https://github.com/DeepLcom/deepl-python> |
| PyInstaller / Nuitka (solo en tiempo de compilación) | GPL-2.0-or-later con excepción de empaquetado / Apache-2.0 — <https://pyinstaller.org/>, <https://nuitka.net/> |

La versión cliente no incluye bibliotecas de red, modelos ni servicios de IA:
solo los datos locales y Qt.

## Agradecimientos

Gracias a EDRDG, la comunidad de Wikcionario, Tatoeba, los autores de KanjiVG,
al equipo de OPUS-MT y a quienes mantienen las listas JLPT comunitarias. El
logotipo de Nihongo Lab es creación de Jesús Hernández (Gomilo99).

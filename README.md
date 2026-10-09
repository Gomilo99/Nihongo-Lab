# Nihongo Lab
Aplicacion de escritorio para practicar vocabulario y síntesis de oraciones. Diccionario JAP-EN/ESP y aleatorizador de palabras
## Nihongo Lab

Aplicación de escritorio para practicar vocabulario japonés y crear oraciones. La interfaz usa PySide6, la base local usa SQLite y el cargador importa JMdict y las relaciones palabra-kanji.

## Requisitos

- Windows 10/11
- Python 3.11 o superior
- Conexión a Internet para la primera descarga de JMdict

Comprueba Python desde PowerShell:

```powershell
python --version
```

## Instalación limpia en Windows

Ejecuta estos comandos desde la carpeta raíz del proyecto, la que contiene `README.md`:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Si PowerShell impide activar el entorno virtual, ejecuta una vez PowerShell como usuario normal:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

Después vuelve a activar el entorno:

```powershell
.\.venv\Scripts\Activate.ps1
```

## Carga completa de datos

La carga crea `nihongo_lab.db` en la raíz del proyecto. El script descarga JMdict y KANJIDIC2 automáticamente en `data/raw` si todavía no existen, importa sus datos y crea las relaciones entre palabras y kanji.

```powershell
python scripts\cargar_datos.py
```

La salida final debe incluir un resumen parecido a este:

```text
Carga terminada: XXXXX palabras y YYYYY relaciones palabra-kanji.
```

La carga es repetible: las palabras y relaciones existentes no se duplican. Si la base contiene datos de una prueba anterior y quieres empezar desde cero, detén la aplicación y ejecuta:

```powershell
Remove-Item .\nihongo_lab.db -ErrorAction SilentlyContinue
python scripts\cargar_datos.py
```

No borres `data\raw\JMdict.gz`; así no tendrás que descargar de nuevo el archivo fuente.

### Carga rápida de prueba

Para comprobar la instalación sin procesar todo JMdict:

```powershell
python scripts\cargar_datos.py --limit 500
```

Para probar que el script usa exclusivamente archivos locales:

```powershell
python scripts\cargar_datos.py --no-download
```

## Importar vocabulario JLPT

JMdict no clasifica vocabulario por JLPT. Para llenar los filtros N5-N1 necesitas descargar listas comunitarias en CSV, TSV o TXT y guardarlas en una carpeta. El nombre del archivo debe incluir el nivel, por ejemplo `N5.csv`, `jlpt_n4.txt` o `vocab_N3.tsv`; la primera columna debe contener la palabra o lectura japonesa.

Carga esas listas así:

```powershell
python scripts\cargar_datos.py `
	--jlpt-dir ".\data\jlpt" `
	--kanjivg-dir "$env:TEMP\kanjivg\kanjivg-master\kanji"
```

El importador relaciona cada término con `word.texto` o `word.lectura_kana`, asigna `word.jlpt` y crea las listas `JLPT N5` a `JLPT N1`. Las listas del JLPT son comunitarias y no oficiales; revisa siempre su procedencia antes de incorporarlas.

## Verificar la base

Puedes comprobar que la carga produjo datos y relaciones con:

```powershell
python -c "import sqlite3; c=sqlite3.connect('nihongo_lab.db'); print('palabras:', c.execute('select count(*) from word').fetchone()[0]); print('kanji:', c.execute('select count(*) from kanji').fetchone()[0]); print('relaciones:', c.execute('select count(*) from word_kanji').fetchone()[0]); c.close()"
```

Para una comprobación más detallada:

```powershell
python -c "import sqlite3; c=sqlite3.connect('nihongo_lab.db'); print(c.execute('select texto, lectura_kana, romaji from word limit 10').fetchall()); c.close()"
```

## Ejecutar la aplicación

Con el entorno virtual activo:

```powershell
python -m app.main
```

También puedes ejecutar directamente:

```powershell
python app\main.py
```

La traducción de respaldo intenta usar Argos Translate de forma local cuando hay un modelo inglés→español instalado; si no está disponible, usa `deep-translator` y guarda igualmente el resultado en la caché local. La interfaz de ajustes puede activar la traducción masiva de las glosas pendientes.

En la interfaz:

- `Aleatorizador` muestra palabras cargadas.
- El nivel `Todos` muestra las entradas de JMdict aunque todavía no tengan nivel JLPT.
- Los niveles `N5` a `N1` solo muestran palabras que tengan ese valor en `word.jlpt`; JMdict no proporciona niveles JLPT de vocabulario por sí mismo.
- Al abrir una palabra, los chips de kanji llevan a su ficha y a la lista de palabras relacionadas.
- `Frases` permite guardar frases japonesas con traducción, tags y listas, y consultarlas desde cada palabra.
- `Diccionario` permite buscar entre las palabras cargadas y `Kanji / Usos` muestra el índice completo.
- `Kanji / Usos` muestra las palabras relacionadas con un kanji.
- `Listas` mostrará las listas creadas; si está vacío, aún no se ha importado ninguna lista de usuario o JLPT.

## Empaquetar como ejecutable único (.exe)

El empaquetado usa PyInstaller y produce **un solo archivo** portable que ya
incluye el código, la interfaz, el esquema SQL y una copia comprimida de
`nihongo_lab.db`. Por defecto **siempre incluye la base de datos** de la raíz
del proyecto (la que modificas en desarrollo). Instala primero la dependencia de
empaquetado:

```powershell
python -m pip install -r requirements-build.txt
```

Crea el ejecutable completo (con Ollama y traducción automática opcionales):

```powershell
python scripts\construir_exe.py
```

Crea la **versión cliente**, que funciona solo con los datos locales, sin red,
sin Ollama y sin traducción automática:

```powershell
python scripts\construir_exe.py --cliente
```

El resultado queda en:

```text
dist\Nihongo Lab.exe           Versión completa
dist\Nihongo Lab Cliente.exe   Versión cliente (solo local)
```

### El flujo de trabajo de la base de datos

La base que se empaqueta es, por defecto, `nihongo_lab.db` en la raíz del
proyecto. Es la **misma** que usa la app en modo terminal:

```powershell
python -m app.main
```

Así puedes ir construyendo y modificando la base en desarrollo (traducciones
con `python scripts\cargar_datos.py --solo-es`, conjugaciones con
`python scripts\conjugar_verbos.py --todos`, listas JLPT, frases, etiquetas,
etc.) y al ejecutar `python scripts\construir_exe.py` esa base con todos los
cambios queda dentro del `.exe`. La versión cliente se construye con la misma
base:

```powershell
python scripts\construir_exe.py            # completa, con la base actual
python scripts\construir_exe.py --cliente  # cliente, con la misma base
```

Si prefieres trabajar desde la **versión completa ya empaquetada** (que guarda
su base junto al `.exe`, en `dist\nihongo_lab.db`), y luego con esa misma base
construir el cliente, indícalo con `--db`:

```powershell
python scripts\construir_exe.py --cliente --db "dist\nihongo_lab.db"
```

Opciones útiles:

```powershell
python scripts\construir_exe.py --consola          # muestra la consola para diagnosticar
python scripts\construir_exe.py --db ruta\base.db  # empaqueta otra base de datos
python scripts\construir_exe.py --sin-db           # no incluye la base (queda vacía)
```

### Dónde se guardan los datos y los ajustes

En el primer arranque, el ejecutable restaura `nihongo_lab.db` junto a sí mismo
(y también el archivo de ajustes `ajustes.json`). Si la carpeta del ejecutable
no permite escritura, usa `%APPDATA%\NihongoLab`. Así, los cambios que hagas
(tema visual, frases, listas, etiquetas, traducciones) se conservan entre
ejecuciones y podrás compartir el `.exe` sin perder nada.

La configuración que modifiques (por ejemplo el tema en `Ajustes`) se guarda en
`ajustes.json` y se vuelve a aplicar automáticamente al abrir la aplicación.

## Desarrollo y comprobaciones

Compilar todos los módulos:

```powershell
python -m compileall app scripts
```

Prueba rápida de carga sin descargar datos:

```powershell
python scripts\cargar_datos.py --no-download --limit 500
```

## Estado de las fuentes

Actualmente el cargador integra:

- JMdict: palabras, lecturas, glosas en inglés y tipo gramatical.
- KANJIDIC2: lecturas onyomi/kunyomi, significados en inglés, trazos, grado y nivel JLPT cuando están disponibles.
- `pykakasi`: romaji derivado de la lectura kana.
- Kanji presentes en las palabras y tabla `word_kanji`.
- Frases propias con tags, listas y relaciones palabra-frase.

Todavía no se importan automáticamente las listas comunitarias de vocabulario JLPT. Por eso el campo `jlpt` de las palabras puede quedar vacío aunque el kanji tenga nivel en KANJIDIC2; la aplicación no inventa esos valores. Las listas JLPT tampoco deben tratarse como oficiales, porque el JLPT no publica listas oficiales de vocabulario.

## Archivos generados

```text
nihongo_lab.db          Base SQLite local
data/raw/JMdict.gz      Fuente descargada de JMdict
data/raw/kanjidic2.xml.gz  Fuente descargada de KANJIDIC2
```

Estos archivos no son necesarios para modificar el código, pero sí para conservar la base cargada entre ejecuciones.

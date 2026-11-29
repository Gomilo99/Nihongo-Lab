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

## Empaquetado: build desarrollo y cliente

Hay dos perfiles con el mismo puntos de entrada (`scripts\construir_exe.py`):

| Perfil | Contenido | Uso |
| --- | --- | --- |
| `desarrollo` (por defecto) | Ollama, DeepL y MarianMT opcionales; descarga de modelos en el primer arranque | Equipos con red o con Ollama local |
| `cliente` (`--cliente`) | Solo datos locales; sin red, sin Ollama y sin traducción automática | Distribución a usuarios finales |

Se pueden usar dos backends: **PyInstaller** (por defecto) y **Nuitka**
(compilación a C; necesita compilador C y solo genera `onedir`).

```powershell
python -m pip install -r requirements-build.txt   # incluye PyInstaller y Nuitka>=2.4
```

Comandos habituales:

```powershell
python scripts\construir_exe.py                       # desarrollo, PyInstaller
python scripts\construir_exe.py --cliente             # cliente (solo local)
python scripts\construir_exe.py --backend nuitka      # build compilado
python scripts\construir_exe.py --modo onefile        # un único .exe portable
python scripts\construir_exe.py --dry-run             # muestra el comando, no compila
```

Resultados (modo `onedir`, recomendado):

```text
PyInstaller:  dist\Nihongo Lab\Nihongo Lab.exe                       Versión completa
              dist\Nihongo Lab Cliente\Nihongo Lab Cliente.exe       Versión cliente
Nuitka:       dist\Nihongo Lab.dist\Nihongo Lab.exe                  Versión completa
              dist\Nihongo Lab Cliente.dist\Nihongo Lab Cliente.exe  Versión cliente
              dist\<carpeta>\manifiesto_<perfil>.json                Inventario con SHA-256
```

Con `--modo onefile` los ejecutables quedan directamente en `dist\`. Distribuye
**toda la carpeta** de la build, no solo el `.exe`.

### Receta: generar cada distribución

```powershell
python -m pip install -r requirements-build.txt        # una sola vez

python scripts\construir_exe.py --verificar                          # desarrollo / PyInstaller
python scripts\construir_exe.py --cliente --verificar                # cliente / PyInstaller
python scripts\construir_exe.py --backend nuitka --verificar         # desarrollo / Nuitka
python scripts\construir_exe.py --cliente --backend nuitka --verificar  # cliente / Nuitka
python scripts\construir_exe.py --cliente --modo onefile --verificar # portable (solo PyInstaller)
```

`--verificar` ejecuta el artefacto en una carpeta de datos limpia al terminar.
Nuitka tarda bastante más la primera vez (compila a C); las siguientes builds
reutilizan la caché del compilador.

### Cómo compartirla

1. Comprime **la carpeta completa** (incluye DLLs, `PySide6\qt-plugins`,
   `empaquetado.flag`, `modelos_manifest.json` y el manifiesto):

   ```powershell
   Compress-Archive -Path "dist\Nihongo Lab Cliente\*" -DestinationPath "NihongoLab_Cliente.zip" -Force
   ```

   Para la build Nuitka usa `dist\Nihongo Lab.dist\*` (o
   `dist\Nihongo Lab Cliente.dist\*`).

2. Comprueba el paquete antes de enviarlo, y el SHA-256 que recibirá el otro
   equipo:

   ```powershell
   python scripts\verificar_paquete.py --perfil cliente                  # PyInstaller
   python scripts\verificar_paquete.py --perfil cliente --backend nuitka  # Nuitka
   (Get-FileHash "NihongoLab_Cliente.zip" -Algorithm SHA256).Hash
   ```

3. En el equipo destino: descomprime y ejecuta `Nihongo Lab Cliente.exe`. La
   base semilla se restaura sola en el primer arranque. Para una prueba rápida
   sin Python instalado:

   ```powershell
   & ".\Nihongo Lab Cliente.exe" --verificar
   ```

   Escribe `verificacion.json` junto al ejecutable con el resultado.

4. Adjunta el `manifiesto_<perfil>.json` para auditoría/antivirus y, si tienes
   certificado, genera la build con `--firmar`. **No** incluyas `ajustes.json`
   (contiene la clave de DeepL). La versión cliente no necesita los modelos; la
   completa los descarga en primer arranque o se empaquetan con
   `--incluir-modelos`.

### El flujo de trabajo de la base de datos

La base que se empaqueta es, por defecto, `nihongo_lab.db` en la raíz del
proyecto: la misma que usa la app en desarrollo (`python -m app.main`). El
script comprime esa base en `build_seed\nihongo_lab.db.gz` y el ejecutable la
restaura en el primer arranque.

Para construir el cliente a partir de la base generada por la versión completa:

```powershell
python scripts\construir_exe.py
python scripts\construir_exe.py --cliente --db "dist\Nihongo Lab\nihongo_lab.db"
```

Otras opciones:

```powershell
python scripts\construir_exe.py --consola            # consola visible para diagnosticar
python scripts\construir_exe.py --sin-db             # no incluye la base
python scripts\construir_exe.py --incluir-modelos    # empaqueta build_seed\modelos
python scripts\construir_exe.py --upx                # activa UPX (desactivado por defecto)
python scripts\construir_exe.py --firmar             # firma con signtool si hay certificado
```

### Modelos offline

Los pesos de MarianMT no se incluyen en el `.exe` (cientos de MB). La build
completa lleva un manifiesto con la revisión exacta y, en el primer arranque,
**reutiliza el modelo que ya esté en la caché de Hugging Face** (por ejemplo,
después de haberlo usado en desarrollo) o, si no está, lo descarga en orden a
la carpeta de datos del usuario (`modelos\`), con reintentos, archivos
temporales y un marcador de integridad. Si no hay red, la aplicación sigue
funcionando con los datos locales; no vuelve a insistir hasta pasadas 24 h. La
build cliente nunca descarga modelos.

Para comprobarlo:

```powershell
python scripts\preparar_modelos.py --verificar
```

Si el modelo ya está en `~\.cache\huggingface\hub`, el comando lo adopta y
muestra `Listo y verificado` sin volver a descargar 300 MB.

Para prepararlos antes de distribuir (o empaquetarlos):

```powershell
python scripts\preparar_modelos.py                   # deja build_seed\modelos
python scripts\preparar_modelos.py --verificar
python scripts\construir_exe.py --incluir-modelos
python scripts\preparar_modelos.py --ollama          # opcional, con Ollama local
```

### Antivirus y máquinas limpias

El empaquetado está pensado para minimizar falsos positivos: `onedir` por
defecto (sin auto-extracción en `%TEMP%`), **UPX desactivado**, sin ofuscación,
sin incluir `ajustes.json` (contiene la clave de DeepL) y con un manifiesto
SHA-256 por build. Si tienes certificado, `--firmar` añade la firma digital.

Valida siempre el artefacto antes de distribuirlo:

```powershell
python scripts\construir_exe.py --cliente --verificar
python scripts\verificar_paquete.py --perfil cliente
```

El verificador ejecuta el `.exe` con un directorio de datos temporal y sin
variables `NIHONGO_*`/`DEEPL_*`/`OLLAMA_*`/`HF_*`: comprueba la restauración de
la semilla, el esquema, los recursos de la interfaz, el modo cliente y que
PySide6 se carga sin depender del equipo de compilación.

### Dónde se guardan los datos, los ajustes y los modelos

En el primer arranque se restaura `nihongo_lab.db` junto al ejecutable, y se
crean `ajustes.json` y la carpeta `modelos\`. Si esa ubicación no admite
escritura, se usa `%APPDATA%\NihongoLab`. La variable `NIHONGO_DATOS` fuerza
otra carpeta y `NIHONGO_MODELOS` puede mover solo los modelos. Los cambios
(tema, frases, listas, etiquetas, traducciones) se conservan entre ejecuciones.

La configuración de `ajustes.json` se aplica automáticamente; incluye
`modelos_autodescarga` (activo por defecto en la build completa).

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

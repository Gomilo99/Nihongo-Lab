# Guía de desarrollo y empaquetado

Documentación para quien trabaja con el código fuente: instalación, carga de datos, versiones, compilación con PyInstaller/Nuitka, semilla de la base, modelos offline y verificación de paquetes. Para el usuario final véase el [README](../README.md); para la arquitectura interna, [DOCUMENTACION_TECNICA.md](DOCUMENTACION_TECNICA.md) (en especial el §12).

## 1. Requisitos e instalación desde fuentes

- Windows 10/11
- Python 3.11 o superior
- Conexión a Internet para la primera descarga de JMdict y KANJIDIC2

Comprueba Python desde PowerShell:

```powershell
python --version
```

Instalación limpia desde la raíz del proyecto (la que contiene `README.md`):

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Si PowerShell impide activar el entorno virtual, ejecuta una vez como usuario normal:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

y vuelve a activar:

```powershell
.\.venv\Scripts\Activate.ps1
```

Para empaquetar necesitas además las dependencias de build:

```powershell
python -m pip install -r requirements-build.txt   # incluye PyInstaller y Nuitka>=2.4
```

## 2. Carga de datos

`scripts\cargar_datos.py` descarga JMdict y KANJIDIC2 a `data/raw` si aún no existen, importa los datos y crea las relaciones palabra-kanji. Al terminar imprime un resumen:

```text
Carga terminada: XXXXX palabras y YYYYY relaciones palabra-kanji.
```

```powershell
python scripts\cargar_datos.py
```

La carga es repetible: no duplica palabras ni relaciones. Para empezar de cero:

```powershell
Remove-Item .\nihongo_lab.db -ErrorAction SilentlyContinue
python scripts\cargar_datos.py
```

No borres `data\raw\JMdict.gz`: evita volver a descargar la fuente.

### Pruebas rápidas

```powershell
python scripts\cargar_datos.py --limit 500        # solo 500 entradas
python scripts\cargar_datos.py --no-download      # usa exclusivamente archivos locales
```

### Verificar la base

```powershell
python -c "import sqlite3; c=sqlite3.connect('nihongo_lab.db'); print('palabras:', c.execute('select count(*) from word').fetchone()[0]); print('kanji:', c.execute('select count(*) from kanji').fetchone()[0]); print('relaciones:', c.execute('select count(*) from word_kanji').fetchone()[0]); c.close()"
python -c "import sqlite3; c=sqlite3.connect('nihongo_lab.db'); print(c.execute('select texto, lectura_kana, romaji from word limit 10').fetchall()); c.close()"
```

### Importar vocabulario JLPT

JMdict no clasifica vocabulario por JLPT. Necesitas listas comunitarias en CSV, TSV o TXT con el nivel en el nombre (`N5.csv`, `jlpt_n4.txt`, `vocab_N3.tsv`) y la palabra o lectura en la primera columna:

```powershell
python scripts\cargar_datos.py `
	--jlpt-dir ".\data\jlpt" `
	--kanjivg-dir "$env:TEMP\kanjivg\kanjivg-master\kanji"
```

El importador asigna `word.jlpt` y crea las listas `JLPT N5` a `JLPT N1`. Son listas comunitarias y no oficiales: revisa su procedencia antes de incorporarlas.

## 3. Ejecutar desde el código

Con el entorno virtual activo:

```powershell
python -m app.main
# o
python app\main.py
```

En la build completa, la traducción de respaldo usa Argos Translate cuando hay un modelo inglés→español instalado; si no, usa `deep-translator` y guarda el resultado en la caché local. La interfaz de ajustes puede activar la traducción masiva de glosas pendientes. En la build cliente esas rutas están desactivadas.

## 4. Empaquetado: versiones y backends

Punto de entrada: `scripts\construir_exe.py`. La versión canónica vive en
`app/version.py` (`VERSION`, autor, licencia y enlaces) y se muestra en la barra
lateral, en «Acerca de» y en el manifiesto. Cada build genera
`build/build_info.json` con versión, perfil, backend, fecha UTC y commit corto,
que se empaqueta junto con `THIRD_PARTY_NOTICES.md`. Si cambias la versión, toca
solo `app/version.py`.

| Perfil | Contenido | Uso |
| --- | --- | --- |
| `desarrollo` (por defecto) | Ollama, DeepL y MarianMT opcionales; descarga de modelos en el primer arranque | Equipos con red o con Ollama local |
| `cliente` (`--cliente`) | Solo datos locales; sin red, sin Ollama y sin traducción automática | Distribución a usuarios finales |

### PyInstaller frente a Nuitka

| | PyInstaller | Nuitka |
| --- | --- | --- |
| Mecanismo | Empaqueta intérprete + bytecode + DLLs | Compila Python a C → binario nativo (zig/MSVC) |
| Tiempo de build | ~1 min | 5-15 min la primera vez; luego usa caché |
| Resultado observado | exe ~6 MB + `_internal` | exe ~23 MB; carpeta total ~138 MB |
| Arranque | Rápido en `onedir`; lento en `onefile` | Suele arrancar antes, sin descomprimir el PYZ |
| Modos | `onedir` y `onefile` | **Solo `onedir`** |
| Ingeniería inversa | Bytecode inspeccionable | Código nativo, más difícil de reversar |
| Antivirus | Bootloader muy conocido: más falsos positivos | Binario menos típico, sin garantía cero avisos |

El tamaño total está dominado por la semilla (~39,6 MB) y Qt (~30 MB), no por el backend.

`--modo onefile` da un único ejecutable portable, pero se autoextrae en `%TEMP%` en cada arranque: es más lento y dispara más falsos positivos. Nuitka no lo admite en este proyecto porque los recursos (semilla, marcadores, esquema) no se pueden localizar en la ruta temporal; el script lo rechaza con un error explícito. **Recomendación:** distribuir siempre en `onedir`.

### Comandos habituales

```powershell
python scripts\construir_exe.py                       # desarrollo, PyInstaller
python scripts\construir_exe.py --cliente             # cliente (solo local)
python scripts\construir_exe.py --backend nuitka      # build compilado
python scripts\construir_exe.py --modo onefile        # un único .exe portable (PyInstaller)
python scripts\construir_exe.py --dry-run             # muestra el comando, no compila
```

Resultados (modo `onedir`):

```text
PyInstaller:  dist\Nihongo Lab\Nihongo Lab.exe                       Versión completa
              dist\Nihongo Lab Cliente\Nihongo Lab Cliente.exe       Versión cliente
Nuitka:       dist\Nihongo Lab.dist\Nihongo Lab.exe                  Versión completa
              dist\Nihongo Lab Cliente.dist\Nihongo Lab Cliente.exe  Versión cliente
              dist\<carpeta>\manifiesto_<perfil>.json                Inventario con SHA-256
```

Con `--modo onefile` los ejecutables quedan directamente en `dist\`. Distribuye **toda la carpeta** de la build, no solo el `.exe`.

### Receta: generar cada distribución

```powershell
python scripts\construir_exe.py --verificar                             # desarrollo / PyInstaller
python scripts\construir_exe.py --cliente --verificar                   # cliente / PyInstaller
python scripts\construir_exe.py --backend nuitka --verificar            # desarrollo / Nuitka
python scripts\construir_exe.py --cliente --backend nuitka --verificar  # cliente / Nuitka
python scripts\construir_exe.py --cliente --modo onefile --verificar    # portable (solo PyInstaller)
```

`--verificar` ejecuta el artefacto en una carpeta de datos limpia al terminar. Nuitka tarda bastante más la primera vez; las siguientes builds reutilizan `dist\<nombre>.build` como caché del compilador.

Otras opciones:

```powershell
python scripts\construir_exe.py --consola            # consola visible para diagnosticar
python scripts\construir_exe.py --sin-db             # no incluye la base
python scripts\construir_exe.py --incluir-modelos    # empaqueta build_seed\modelos
python scripts\construir_exe.py --upx                # activa UPX (desactivado por defecto)
python scripts\construir_exe.py --firmar             # firma con signtool si hay certificado
```

## 5. Cómo compartir una distribución

1. Comprime **la carpeta completa** (DLLs, `PySide6\qt-plugins`, `empaquetado.flag`, `modelos_manifest.json` y manifiesto):

   ```powershell
   Compress-Archive -Path "dist\Nihongo Lab Cliente\*" -DestinationPath "NihongoLab_Cliente.zip" -Force
   ```

   Para Nuitka usa `dist\Nihongo Lab.dist\*` o `dist\Nihongo Lab Cliente.dist\*`.

2. Verifica el paquete y calcula el SHA-256 que recibirá el otro equipo:

   ```powershell
   python scripts\verificar_paquete.py --perfil cliente                  # PyInstaller
   python scripts\verificar_paquete.py --perfil cliente --backend nuitka  # Nuitka
   (Get-FileHash "NihongoLab_Cliente.zip" -Algorithm SHA256).Hash
   ```

3. En el equipo destino, descomprime y ejecuta. Prueba rápida sin Python:

   ```powershell
   & ".\Nihongo Lab Cliente.exe" --verificar
   ```

   Escribe `verificacion.json` junto al ejecutable.

4. Adjunta `manifiesto_<perfil>.json` para auditoría/antivirus y, si tienes certificado, usa `--firmar`. **No** incluyas `ajustes.json`: contiene la clave de DeepL.

### Antivirus y máquinas limpias

`onedir` por defecto (sin auto-extracción en `%TEMP%`), **UPX desactivado**, sin ofuscación, sin `ajustes.json` y con manifiesto SHA-256 por build. El verificador ejecuta el `.exe` con un directorio de datos temporal y sin variables `NIHONGO_*`/`DEEPL_*`/`OLLAMA_*`/`HF_*`: comprueba la restauración de la semilla, el esquema, los recursos de la interfaz, el modo cliente y que PySide6 carga sin depender del equipo de compilación.

```powershell
python scripts\construir_exe.py --cliente --verificar
python scripts\verificar_paquete.py --perfil cliente
```

## 6. Flujo de la base de datos (semilla)

Por defecto se empaqueta `nihongo_lab.db` de la raíz: la misma que usa la app en desarrollo. El script la comprime en `build_seed\nihongo_lab.db.gz` y el ejecutable la restaura en el primer arranque.

Para construir el cliente a partir de la base generada por la versión completa:

```powershell
python scripts\construir_exe.py
python scripts\construir_exe.py --cliente --db "dist\Nihongo Lab\nihongo_lab.db"
```

`build\` contiene solo archivos regenerables (marcadores, `.spec` y caché de PyInstaller). `build_seed\` conserva la semilla comprimida y, si se usó, `modelos\marian-en-es\estado.json`.

## 7. Modelos offline (solo build completa)

Los pesos de MarianMT no se incluyen en el `.exe` (cientos de MB). El manifiesto fija la revisión `5bc4493…` de `Helsinki-NLP/opus-mt-en-es`. En el primer arranque la build completa:

1. Reutiliza un snapshot ya descargado por `transformers` en la caché de Hugging Face (`HF_HOME`, `HF_HUB_CACHE` o `~\.cache\huggingface\hub`), verificando tamaños y SHA-256, **sin copiar los 300 MB**; o
2. Si no está, descarga los archivos en orden con reintentos y `.part` atómicos, y escribe `estado.json` con el marcador de integridad.

Si no hay red, la aplicación sigue funcionando con los datos locales y no vuelve a insistir hasta pasadas 24 h. La build cliente nunca descarga modelos.

```powershell
python scripts\preparar_modelos.py --verificar                 # adopta y valida la caché HF
python scripts\preparar_modelos.py                             # deja build_seed\modelos
python scripts\construir_exe.py --incluir-modelos              # los empaqueta en la build
python scripts\preparar_modelos.py --ollama                    # opcional, con Ollama local
```

Si el modelo está en `~\.cache\huggingface\hub`, `--verificar` muestra `Listo y verificado` sin volver a descargarlo.

## 8. Datos, ajustes y modelos en la app instalada

En el primer arranque se restauran `nihongo_lab.db` y se crean `ajustes.json` y `modelos\`. Si la ubicación no admite escritura, se usa `%APPDATA%\NihongoLab`.

- `NIHONGO_DATOS`: fuerza otra carpeta de datos.
- `NIHONGO_MODELOS`: mueve solo los modelos.
- `NIHONGO_CLIENTE`: fuerza el modo cliente.
- `ajustes.json` incluye `modelos_autodescarga` (activo por defecto en la build completa); **no se empaqueta** en la distribución para no filtrar la clave de DeepL.

Los cambios (tema, frases, listas, etiquetas, traducciones) se conservan entre ejecuciones.

## 9. Comprobaciones

```powershell
python -m compileall app scripts run_app.py
python -m pytest -q
python scripts\cargar_datos.py --no-download --limit 500
python scripts\preparar_modelos.py --verificar
```

## 10. Estado de las fuentes y archivos generados

El cargador integra:

- JMdict: palabras, lecturas, glosas en inglés y tipo gramatical.
- KANJIDIC2: lecturas *onyomi*/*kunyomi*, significados en inglés, trazos, grado y nivel JLPT cuando están disponibles.
- `pykakasi`: romaji derivado de la lectura kana.
- Kanji presentes en las palabras y tabla `word_kanji`.
- Frases propias con tags, listas y relaciones palabra-frase.

Todavía no se importan automáticamente listas comunitarias de vocabulario JLPT. Por eso `word.jlpt` puede quedar vacío aunque el kanji tenga nivel en KANJIDIC2; la aplicación no inventa esos valores.

```text
nihongo_lab.db             Base SQLite local
data/raw/JMdict.gz         Fuente descargada de JMdict
data/raw/kanjidic2.xml.gz  Fuente descargada de KANJIDIC2
build_seed/nihongo_lab.db.gz  Semilla comprimida para el empaquetado
```

Estos archivos no son necesarios para modificar el código, pero sí para conservar la base cargada entre ejecuciones.

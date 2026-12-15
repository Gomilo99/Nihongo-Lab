-- app/data/esquema.sql
CREATE TABLE IF NOT EXISTS word (
    id INTEGER PRIMARY KEY, -- JMdict sequence number
    texto TEXT NOT NULL,
    lectura_kana TEXT,
    romaji TEXT,
    tipo TEXT,
    jlpt INTEGER,
    significado_en TEXT,
    significado_es TEXT,
    fuente_es TEXT,
    usually_kana BOOLEAN,
    nota TEXT,
    matices TEXT,                              -- matices culturales/retóricos (Ollama)
    revisada BOOLEAN DEFAULT 0,                -- revisión humana; protege de sobrescrituras
    actualizado_en DATETIME,                   -- última traducción o refinamiento
    fecha_creacion DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Consumo mensual de la API de DeepL (cuota Free: 500000 caracteres/mes).
CREATE TABLE IF NOT EXISTS deepl_uso (
    fecha TEXT PRIMARY KEY,                    -- 'YYYY-MM'
    caracteres INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS kanji (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    caracter TEXT UNIQUE NOT NULL,
    onyomi TEXT,
    kunyomi TEXT,
    significado_en TEXT,
    significado_es TEXT,
    trazos INTEGER,
    jlpt INTEGER,
    grado INTEGER,
    svg_kanjivg TEXT
);

CREATE TABLE IF NOT EXISTS word_kanji (
    word_id INTEGER,
    kanji_id INTEGER,
    posicion INTEGER,
    lectura_en_palabra TEXT,
    PRIMARY KEY (word_id, kanji_id),
    FOREIGN KEY (word_id) REFERENCES word(id),
    FOREIGN KEY (kanji_id) REFERENCES kanji(id)
);

CREATE TABLE IF NOT EXISTS word_part (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    word_id INTEGER,
    segmento TEXT,
    lectura TEXT,
    es_kanji BOOLEAN,
    orden INTEGER,
    FOREIGN KEY (word_id) REFERENCES word(id)
);

-- Cabecera de conjugaciones por verbo (una fila por palabra).
CREATE TABLE IF NOT EXISTS conjugacion_verbo (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    word_id INTEGER NOT NULL UNIQUE,
    verbo TEXT NOT NULL,
    lectura TEXT,
    romaji TEXT,
    clase TEXT NOT NULL, -- godan | ichidan | suru | kuru | desconocida
    grupo INTEGER,       -- 1 | 2 | 3 | 0
    generado_por TEXT NOT NULL DEFAULT 'determinista', -- determinista | ollama
    confianza TEXT,      -- alta | media | baja
    requiere_ia BOOLEAN DEFAULT 0,
    nota TEXT,
    actualizado_en DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (word_id) REFERENCES word(id) ON DELETE CASCADE
);

-- Cada forma conjugada con su desglose raíz/sufijo para la interfaz.
CREATE TABLE IF NOT EXISTS conjugacion_forma (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conjugacion_id INTEGER NOT NULL,
    clave TEXT NOT NULL,     -- diccionario, masu, te, potencial…
    etiqueta TEXT,
    categoria TEXT,          -- basico | avanzado
    nivel TEXT,              -- informal | formal | neutro
    escritura TEXT,
    lectura TEXT,
    romaji TEXT,
    raiz TEXT,
    sufijo TEXT,
    espanol TEXT,
    orden INTEGER DEFAULT 0,
    FOREIGN KEY (conjugacion_id) REFERENCES conjugacion_verbo(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS lista (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    descripcion TEXT,
    color TEXT
);

CREATE TABLE IF NOT EXISTS lista_word (
    lista_id INTEGER,
    word_id INTEGER,
    PRIMARY KEY (lista_id, word_id),
    FOREIGN KEY (lista_id) REFERENCES lista(id),
    FOREIGN KEY (word_id) REFERENCES word(id)
);

CREATE TABLE IF NOT EXISTS oracion (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    texto_ja TEXT NOT NULL,
    traduccion_es TEXT,
    traduccion_en TEXT,
    fecha DATETIME DEFAULT CURRENT_TIMESTAMP,
    origen TEXT
);

CREATE TABLE IF NOT EXISTS oracion_word (
    oracion_id INTEGER,
    word_id INTEGER,
    PRIMARY KEY (oracion_id, word_id),
    FOREIGN KEY (oracion_id) REFERENCES oracion(id),
    FOREIGN KEY (word_id) REFERENCES word(id)
);

CREATE TABLE IF NOT EXISTS oracion_lista (
    oracion_id INTEGER,
    lista_id INTEGER,
    PRIMARY KEY (oracion_id, lista_id),
    FOREIGN KEY (oracion_id) REFERENCES oracion(id),
    FOREIGN KEY (lista_id) REFERENCES lista(id)
);

CREATE TABLE IF NOT EXISTS oracion_tag (
    oracion_id INTEGER,
    tag_id INTEGER,
    PRIMARY KEY (oracion_id, tag_id),
    FOREIGN KEY (oracion_id) REFERENCES oracion(id),
    FOREIGN KEY (tag_id) REFERENCES tag(id)
);

CREATE TABLE IF NOT EXISTS traduccion_cache (
    texto_en TEXT PRIMARY KEY,
    texto_es TEXT NOT NULL,
    fuente TEXT NOT NULL,
    fecha DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS progreso (
    word_id INTEGER PRIMARY KEY,
    veces_vista INTEGER DEFAULT 0,
    ultima_vez DATETIME,
    dificultad INTEGER,
    FOREIGN KEY (word_id) REFERENCES word(id)
);

-- Progreso SRS común para palabras y kanji.
CREATE TABLE IF NOT EXISTS estudio_progreso (
    tipo TEXT NOT NULL,                         -- word | kanji
    elemento_id INTEGER NOT NULL,
    repasos INTEGER NOT NULL DEFAULT 0,
    aciertos INTEGER NOT NULL DEFAULT 0,
    fallos INTEGER NOT NULL DEFAULT 0,
    racha INTEGER NOT NULL DEFAULT 0,
    nivel_dominio INTEGER NOT NULL DEFAULT 0,
    intervalo_dias INTEGER NOT NULL DEFAULT 0,
    facilidad REAL NOT NULL DEFAULT 2.5,
    proximo_repaso TEXT,
    ultimo_repaso TEXT,
    PRIMARY KEY (tipo, elemento_id)
);

CREATE TABLE IF NOT EXISTS repaso_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo TEXT NOT NULL,
    elemento_id INTEGER NOT NULL,
    fecha TEXT NOT NULL,
    calificacion INTEGER NOT NULL,
    intervalo_dias INTEGER,
    facilidad REAL,
    estado_anterior TEXT
);

CREATE INDEX IF NOT EXISTS idx_estudio_progreso_repaso
    ON estudio_progreso(tipo, proximo_repaso);
CREATE INDEX IF NOT EXISTS idx_repaso_log_elemento
    ON repaso_log(tipo, elemento_id, fecha);

CREATE TABLE IF NOT EXISTS historial_busqueda (
    word_id INTEGER PRIMARY KEY,
    ultima_vez DATETIME DEFAULT CURRENT_TIMESTAMP,
    veces INTEGER DEFAULT 1,
    FOREIGN KEY (word_id) REFERENCES word(id)
);

CREATE TABLE IF NOT EXISTS tag (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT UNIQUE NOT NULL,
    color TEXT NOT NULL DEFAULT '#777777',
    es_sistema BOOLEAN DEFAULT 0
);

CREATE TABLE IF NOT EXISTS word_tag (
    word_id INTEGER,
    tag_id INTEGER,
    PRIMARY KEY (word_id, tag_id),
    FOREIGN KEY (word_id) REFERENCES word(id),
    FOREIGN KEY (tag_id) REFERENCES tag(id)
);

CREATE INDEX IF NOT EXISTS idx_word_texto ON word(texto);
CREATE INDEX IF NOT EXISTS idx_word_lectura_kana ON word(lectura_kana);
CREATE INDEX IF NOT EXISTS idx_word_jlpt ON word(jlpt);
CREATE INDEX IF NOT EXISTS idx_word_tipo ON word(tipo);
-- Index parcial: solo las filas pendientes de traducir (casi siempre muy pocas
-- frente a las ~200k importadas), mantiene barata la consulta del traductor.
CREATE INDEX IF NOT EXISTS idx_word_pendiente_traduccion ON word(id)
    WHERE significado_es IS NULL OR significado_es = '';
-- Selección de pendientes por fuente para los pipelines de traducción híbrida.
CREATE INDEX IF NOT EXISTS idx_word_fuente_es ON word(fuente_es);
CREATE INDEX IF NOT EXISTS idx_kanji_caracter ON kanji(caracter);
CREATE INDEX IF NOT EXISTS idx_word_kanji_kanji_id ON word_kanji(kanji_id);
CREATE INDEX IF NOT EXISTS idx_conjugacion_verbo_word_id ON conjugacion_verbo(word_id);
CREATE INDEX IF NOT EXISTS idx_conjugacion_forma_conjugacion_id ON conjugacion_forma(conjugacion_id);
CREATE INDEX IF NOT EXISTS idx_historial_ultima_vez ON historial_busqueda(ultima_vez);
CREATE INDEX IF NOT EXISTS idx_word_tag_tag_id ON word_tag(tag_id);
CREATE INDEX IF NOT EXISTS idx_oracion_word_word_id ON oracion_word(word_id);
CREATE INDEX IF NOT EXISTS idx_oracion_lista_lista_id ON oracion_lista(lista_id);
CREATE INDEX IF NOT EXISTS idx_oracion_tag_tag_id ON oracion_tag(tag_id);

"""Motor determinista de conjugación verbal japonesa.

Genera, a partir de un verbo (escritura y lectura kana), todas las formas
fundamentales del japonés con su categoría gramatical, su escritura, su
lectura, su romaji y un matiz en español.

El módulo es puro (sin acceso a base de datos ni a red) para poder probarse de
forma aislada. La persistencia vive en
`app.data.repositorio_conjugaciones` y el respaldo con IA en
`app.services.conjugador_ollama`.

Clasificación de grupos:

* ``godan``   → Grupo 1 (五段).
* ``ichidan`` → Grupo 2 (一段).
* ``suru``    → Grupo 3 irregular (する y compuestos 〜する).
* ``kuru``    → Grupo 3 irregular (来る).

La clase ``VerbConjugationService`` se mantiene como alias de
``ConjugadorVerbal`` para conservar el nombre pedido en el diseño original.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Optional

try:  # pragma: no cover - dependencia opcional en tiempo de ejecución
    from pykakasi import kakasi
except ImportError:  # pragma: no cover
    kakasi = None


class ClaseVerbal(str, Enum):
    """Categoría gramatical del verbo."""

    GODAN = "godan"
    ICHIDAN = "ichidan"
    SURU = "suru"
    KURU = "kuru"
    DESCONOCIDA = "desconocida"


GRUPO_POR_CLASE = {
    ClaseVerbal.GODAN: 1,
    ClaseVerbal.ICHIDAN: 2,
    ClaseVerbal.SURU: 3,
    ClaseVerbal.KURU: 3,
    ClaseVerbal.DESCONOCIDA: 0,
}

# Metadatos de cada forma: etiqueta, categoría del panel y nivel de cortesía.
METADATOS_FORMAS: dict[str, tuple[str, str, str]] = {
    "diccionario": ("Forma diccionario", "basico", "informal"),
    "masu": ("Forma ます", "basico", "formal"),
    "nai": ("Forma ない (negativa)", "basico", "informal"),
    "masen": ("Forma ません", "basico", "formal"),
    "ta": ("Forma た (pasado)", "basico", "informal"),
    "mashita": ("Forma ました (pasado formal)", "basico", "formal"),
    "nakatta": ("Forma なかった (pasado negativo)", "basico", "informal"),
    "masen_deshita": ("Forma ませんでした", "basico", "formal"),
    "te": ("Forma て (conectiva)", "basico", "neutro"),
    "potencial": ("Forma potencial", "avanzado", "neutro"),
    "pasiva": ("Forma pasiva", "avanzado", "neutro"),
    "causativa": ("Forma causativa", "avanzado", "neutro"),
    "volitiva": ("Forma volitiva", "avanzado", "informal"),
    "condicional_ba": ("Condicional -ば", "avanzado", "neutro"),
    "condicional_tara": ("Condicional -たら", "avanzado", "neutro"),
    "imperativa": ("Forma imperativa", "avanzado", "informal"),
    "prohibitiva": ("Forma prohibitiva", "avanzado", "informal"),
}

# Terminaciones godan: kana final → (raíz-a, raíz-i, raíz-e, raíz-o).
# La raíz-u es la propia terminación de diccionario.
TERMINACIONES_GODAN: dict[str, tuple[str, str, str, str]] = {
    "う": ("わ", "い", "え", "お"),
    "く": ("か", "き", "け", "こ"),
    "ぐ": ("が", "ぎ", "げ", "ご"),
    "す": ("さ", "し", "せ", "そ"),
    "つ": ("た", "ち", "て", "と"),
    "ぬ": ("な", "に", "ね", "の"),
    "ぶ": ("ば", "び", "べ", "ぼ"),
    "む": ("ま", "み", "め", "も"),
    "る": ("ら", "り", "れ", "ろ"),
}

# Formas て/た con cambios fonéticos godan por terminación.
FORMAS_TE_GODAN = {
    "う": "って", "つ": "って", "る": "って",
    "む": "んで", "ぶ": "んで", "ぬ": "んで",
    "く": "いて", "ぐ": "いで", "す": "して",
}
FORMAS_TA_GODAN = {
    "う": "った", "つ": "った", "る": "った",
    "む": "んだ", "ぶ": "んだ", "ぬ": "んだ",
    "く": "いた", "ぐ": "いだ", "す": "した",
}

# Formas de -ずる irregulares (necesitan IA): ずる funciona como じる.
_ZURU = ("ずる", "ズる")


@dataclass
class FormaConjugada:
    """Una conjugación concreta con su desglose raíz/sufijo para la interfaz."""

    clave: str
    etiqueta: str
    categoria: str  # basico | avanzado
    nivel: str  # informal | formal | neutro
    escritura: str
    lectura: str
    romaji: str
    raiz: str
    sufijo: str
    espanol: str

    def como_diccionario(self) -> dict:
        return asdict(self)


@dataclass
class ResultadoConjugacion:
    """Resultado completo del motor determinista."""

    verbo: str
    lectura: str
    romaji: str
    clase: str
    grupo: int
    generado_por: str = "determinista"
    confianza: str = "alta"  # alta | media | baja
    requiere_ia: bool = False
    nota: Optional[str] = None
    version: int = 1
    conjugaciones: list[FormaConjugada] = field(default_factory=list)

    def como_diccionario(self) -> dict:
        datos = asdict(self)
        datos["conjugaciones"] = [f.como_diccionario() for f in self.conjugaciones]
        return datos


# ── Romaji ────────────────────────────────────────────────────────────────────

_KAKASI = None


def _a_romaji(texto: str) -> str:
    """Convierte kana/kanji a romaji Hepburn; vacío si pykakasi no está."""
    global _KAKASI
    if not texto or kakasi is None:
        return ""
    try:
        if _KAKASI is None:
            _KAKASI = kakasi()
        return "".join(parte.get("hepburn", "") for parte in _KAKASI.convert(texto))
    except Exception:
        return ""


# ── Clasificación ─────────────────────────────────────────────────────────────

def es_verbo(tipo: Optional[str]) -> bool:
    """Heurística sobre `word.tipo` de JMdict/Sudachi para detectar verbos."""
    if not tipo:
        return False
    texto = tipo.lower()
    if "adverb" in texto or "prenominal" in texto:
        return False
    if "verbo" in texto or "verb" in texto or "suru" in texto or "kuru" in texto:
        return True
    return False


def clasificar_verbo(
    escritura: str,
    lectura: Optional[str] = None,
    tipo: Optional[str] = None,
) -> tuple[ClaseVerbal, str, bool]:
    """Devuelve (clase, confianza, requiere_ia) según el tipo y la morfología.

    Se prioriza siempre la etiqueta gramatical de JMdict (`tipo`); solo cuando
    falta se usa la forma de la lectura como heurística.
    """
    escritura = (escritura or "").strip()
    lectura = (lectura or escritura).strip()
    tipo_min = (tipo or "").lower()

    if "kuru" in tipo_min:
        return ClaseVerbal.KURU, "alta", False
    if "suru" in tipo_min:
        return ClaseVerbal.SURU, "alta", False
    if "zuru" in tipo_min:
        return ClaseVerbal.ICHIDAN, "baja", True
    if "ichidan" in tipo_min:
        return ClaseVerbal.ICHIDAN, "alta", False
    if "godan" in tipo_min or "yodan" in tipo_min or "nidan" in tipo_min:
        return ClaseVerbal.GODAN, "alta", False

    requiere_ia = any(
        marca in tipo_min
        for marca in ("archaic", "irregular", "special class", "precursor")
    )

    base = lectura or escritura
    if not base:
        return ClaseVerbal.DESCONOCIDA, "baja", True
    if base.endswith("する") or escritura.endswith("する"):
        return ClaseVerbal.SURU, "alta", False
    if base in ("くる", "来る") or escritura == "来る":
        return ClaseVerbal.KURU, "alta", False

    final = base[-1]
    if final == "る":
        anterior = base[-2] if len(base) >= 2 else ""
        dan_i = "いきしちにひみりぎじび"
        dan_e = "えけせてねへめれげぜべ"
        if anterior in dan_i or anterior in dan_e:
            # Ambiguo: muchos godan terminan en -iru/-eru (帰る, 入る…).
            return ClaseVerbal.ICHIDAN, "baja", True
        return ClaseVerbal.GODAN, "media", False
    if final in TERMINACIONES_GODAN:
        return ClaseVerbal.GODAN, "media", requiere_ia
    return ClaseVerbal.DESCONOCIDA, "baja", True


# ── Matices en español ────────────────────────────────────────────────────────

def _participio(infinitivo: str) -> str:
    irregulares = {
        "escribir": "escrito", "abrir": "abierto", "romper": "roto",
        "hacer": "hecho", "decir": "dicho", "ver": "visto",
        "poner": "puesto", "volver": "vuelto", "cubrir": "cubierto",
        "morir": "muerto", "freír": "frito", "imprimir": "impreso",
        "resolver": "resuelto", "devolver": "devuelto",
        "oír": "oído", "reír": "reído", "leer": "leído", "creer": "creído",
        "traer": "traído", "caer": "caído",
    }
    if infinitivo in irregulares:
        return irregulares[infinitivo]
    if infinitivo.endswith("ar"):
        return infinitivo[:-2] + "ado"
    if infinitivo.endswith(("er", "ir")):
        return infinitivo[:-2] + "ido"
    return infinitivo


def _gerundio(infinitivo: str) -> str:
    irregulares = {
        "ir": "yendo", "leer": "leyendo", "creer": "creyendo", "oír": "oyendo",
        "traer": "trayendo", "venir": "viniendo", "decir": "diciendo",
        "poder": "pudiendo", "dormir": "durmiendo", "pedir": "pidiendo",
        "seguir": "siguiendo", "servir": "sirviendo", "reír": "riendo",
        "caer": "cayendo", "huir": "huyendo",
    }
    if infinitivo in irregulares:
        return irregulares[infinitivo]
    if infinitivo.endswith("ar"):
        return infinitivo[:-2] + "ando"
    if infinitivo.endswith(("er", "ir")):
        return infinitivo[:-2] + "iendo"
    return infinitivo


def _yo_presente(infinitivo: str) -> str:
    """Primera persona del presente: hablar→hablo, comer→como, escribir→escribo."""
    irregulares = {
        "ir": "voy", "ser": "soy", "estar": "estoy", "haber": "he",
        "tener": "tengo", "hacer": "hago", "poder": "puedo", "ver": "veo",
        "venir": "vengo", "decir": "digo", "querer": "quiero", "saber": "sé",
        "dar": "doy", "traer": "traigo", "poner": "pongo", "salir": "salgo",
        "conocer": "conozco", "conducir": "conduzco", "caer": "caigo",
        "valer": "valgo", "caber": "cabo", "oler": "huelo",
        "escribir": "escribo", "oír": "oigo", "reír": "río", "freír": "frío",
        "sonreír": "sonrío", "huir": "huyo", "construir": "construyo",
        "incluir": "incluyo", "concluir": "concluyo", "influir": "influyo",
        "sustituir": "sustituyo",
    }
    if infinitivo in irregulares:
        return irregulares[infinitivo]
    if infinitivo.endswith(("ar", "er", "ir")) and len(infinitivo) > 2:
        return infinitivo[:-2] + "o"
    return infinitivo


def _yo_pasado(infinitivo: str) -> str:
    """Primera persona del pretérito: hablar→hablé, comer→comí, escribir→escribí."""
    irregulares = {
        "ir": "fui", "ser": "fui", "estar": "estuve", "haber": "hube",
        "tener": "tuve", "hacer": "hice", "poder": "pude", "ver": "vi",
        "venir": "vine", "decir": "dije", "querer": "quise", "saber": "supe",
        "dar": "di", "traer": "traje", "poner": "puse", "salir": "salí",
        "conducir": "conduje", "traducir": "traduje", "caer": "caí",
        "leer": "leí", "oír": "oí", "creer": "creí",
        "reír": "reí", "freír": "freí",
    }
    if infinitivo in irregulares:
        return irregulares[infinitivo]
    if infinitivo.endswith("ar"):
        return infinitivo[:-2] + "é"
    if infinitivo.endswith(("er", "ir")):
        return infinitivo[:-2] + "í"
    return infinitivo


def _subjuntivo_tu(infinitivo: str) -> str:
    """Subjuntivo de 2.ª persona (para el negativo): escribas/comas."""
    irregulares = {
        "ir": "vayas", "ser": "seas", "estar": "estés", "haber": "hayas",
        "tener": "tengas", "hacer": "hagas", "poder": "puedas", "ver": "veas",
        "venir": "vengas", "decir": "digas", "querer": "quieras",
        "saber": "sepas", "dar": "des", "traer": "traigas", "poner": "pongas",
        "salir": "salgas", "conocer": "conozcas", "conducir": "conduzcas",
        "oír": "oigas", "leer": "leas", "caer": "caigas", "valer": "valgas",
    }
    if infinitivo in irregulares:
        return irregulares[infinitivo]
    if infinitivo.endswith("ar"):
        return infinitivo[:-2] + "es"
    if infinitivo.endswith(("er", "ir")):
        return infinitivo[:-2] + "as"
    return infinitivo


def _subjuntivo_el(infinitivo: str) -> str:
    """Subjuntivo de 3.ª persona (para la causativa): escriba/coma."""
    irregulares = {
        "ir": "vaya", "ser": "sea", "estar": "esté", "haber": "haya",
        "tener": "tenga", "hacer": "haga", "poder": "pueda", "ver": "vea",
        "venir": "venga", "decir": "diga", "querer": "quiera", "saber": "sepa",
        "dar": "dé", "traer": "traiga", "poner": "ponga", "salir": "salga",
        "conocer": "conozca", "conducir": "conduzca", "oír": "oiga",
        "leer": "lea", "caer": "caiga", "valer": "valga",
    }
    if infinitivo in irregulares:
        return irregulares[infinitivo]
    if infinitivo.endswith("ar"):
        return infinitivo[:-2] + "e"
    if infinitivo.endswith(("er", "ir")):
        return infinitivo[:-2] + "a"
    return infinitivo


def _imperativo_tu(infinitivo: str) -> str:
    irregulares = {
        "ir": "ve", "ser": "sé", "estar": "está", "tener": "ten",
        "hacer": "haz", "poner": "pon", "salir": "sal", "venir": "ven",
        "decir": "di", "dar": "da", "ver": "ve", "oír": "oye",
    }
    if infinitivo in irregulares:
        return irregulares[infinitivo]
    if infinitivo.endswith("ar"):
        return infinitivo[:-2] + "a"
    if infinitivo.endswith(("er", "ir")):
        return infinitivo[:-2] + "e"
    return infinitivo


_MATICES_ES = {
    "diccionario": "{pres} (presente/futuro, informal)",
    "masu": "{pres} (presente/futuro, cortés)",
    "nai": "no {pres} (negativo, informal)",
    "masen": "no {pres} (negativo, cortés)",
    "ta": "{pret} (pasado, informal)",
    "mashita": "{pret} (pasado, cortés)",
    "nakatta": "no {pret} (pasado negativo, informal)",
    "masen_deshita": "no {pret} (pasado negativo, cortés)",
    "te": "{ger} / y {pres} (forma conectiva)",
    "potencial": "poder {inf}",
    "pasiva": "ser {part} (voz pasiva)",
    "causativa": "hacer que (alguien) {subj_el} / permitir {inf}",
    "volitiva": "vamos a {inf} / {pres} con intención",
    "condicional_ba": "si {pres} (condicional)",
    "condicional_tara": "si {pres} / cuando {subj_el}",
    "imperativa": "¡{imp}!",
    "prohibitiva": "¡no {subj}!",
}


def _normalizar_infinitivo(texto: Optional[str]) -> str:
    """Reduce una glosa de diccionario al primer infinitivo conjugable."""
    if not texto:
        return ""
    primera = re.split(r"[;,/]| - ", texto, maxsplit=1)[0].strip()
    primera = re.sub(r"\(.*?\)", "", primera).strip()
    if primera.lower().startswith("to "):
        primera = primera[3:].strip()
    return primera or texto.strip()


def _matiz_espanol(infinitivo: Optional[str], clave: str) -> str:
    inf = _normalizar_infinitivo(infinitivo)
    plantilla = _MATICES_ES.get(clave, "{inf}")
    if not inf:
        vacio = "—"
        return (
            plantilla.replace("{inf}", vacio)
            .replace("{ger}", vacio)
            .replace("{part}", vacio)
            .replace("{imp}", vacio)
            .replace("{pres}", vacio)
            .replace("{pret}", vacio)
            .replace("{subj}", vacio)
            .replace("{subj_el}", vacio)
        )
    return plantilla.format(
        inf=inf,
        ger=_gerundio(inf),
        part=_participio(inf),
        imp=_imperativo_tu(inf),
        pres=_yo_presente(inf),
        pret=_yo_pasado(inf),
        subj=_subjuntivo_tu(inf),
        subj_el=_subjuntivo_el(inf),
    )


# ── Constructores de formas ───────────────────────────────────────────────────

def _forma(
    clave: str,
    raiz_escritura: str,
    sufijo_escritura: str,
    raiz_lectura: str,
    sufijo_lectura: str,
    infinitivo: Optional[str],
) -> FormaConjugada:
    etiqueta, categoria, nivel = METADATOS_FORMAS[clave]
    escritura = raiz_escritura + sufijo_escritura
    lectura = raiz_lectura + sufijo_lectura
    return FormaConjugada(
        clave=clave,
        etiqueta=etiqueta,
        categoria=categoria,
        nivel=nivel,
        escritura=escritura,
        lectura=lectura,
        romaji=_a_romaji(lectura),
        raiz=raiz_escritura,
        sufijo=sufijo_escritura,
        espanol=_matiz_espanol(infinitivo, clave),
    )


def _formas_godan(escritura: str, lectura: str, infinitivo: Optional[str]):
    final = lectura[-1]
    a, i, e, o = TERMINACIONES_GODAN[final]
    base_e, base_l = escritura[:-1], lectura[:-1]

    te, ta = FORMAS_TE_GODAN[final], FORMAS_TA_GODAN[final]
    # 行く / ゆく son la excepción clásica: 行って / 行った.
    if escritura.endswith("行く") or lectura in ("いく", "ゆく"):
        te, ta = "って", "った"

    es_aru = lectura == "ある" or escritura == "ある"
    nai, nakatta = (a + "ない", a + "なかった")
    if es_aru:
        nai, nakatta = "ない", "なかった"
    imperativa = "れ" if es_aru else e

    sufijos = {
        "diccionario": final,
        "masu": i + "ます",
        "nai": nai,
        "masen": i + "ません",
        "ta": ta,
        "mashita": i + "ました",
        "nakatta": nakatta,
        "masen_deshita": i + "ませんでした",
        "te": te,
        "potencial": e + "る",
        "pasiva": a + "れる",
        "causativa": a + "せる",
        "volitiva": o + "う",
        "condicional_ba": e + "ば",
        "condicional_tara": ta + "ら",
        "imperativa": imperativa,
        "prohibitiva": final + "な",
    }
    # ある es supletivo en negativo: ない / なかった reemplazan toda la palabra.
    supletivos = {"nai", "nakatta"} if es_aru else set()
    formas = []
    for clave, sufijo in sufijos.items():
        if clave in supletivos:
            formas.append(_forma(clave, "", sufijo, "", sufijo, infinitivo))
        else:
            formas.append(_forma(clave, base_e, sufijo, base_l, sufijo, infinitivo))
    return formas


def _formas_ichidan(escritura: str, lectura: str, infinitivo: Optional[str]):
    base_e, base_l = escritura[:-1], lectura[:-1]
    sufijos = {
        "diccionario": "る",
        "masu": "ます",
        "nai": "ない",
        "masen": "ません",
        "ta": "た",
        "mashita": "ました",
        "nakatta": "なかった",
        "masen_deshita": "ませんでした",
        "te": "て",
        "potencial": "られる",
        "pasiva": "られる",
        "causativa": "させる",
        "volitiva": "よう",
        "condicional_ba": "れば",
        "condicional_tara": "たら",
        "imperativa": "ろ",
        "prohibitiva": "るな",
    }
    return [
        _forma(clave, base_e, sufijo, base_l, sufijo, infinitivo)
        for clave, sufijo in sufijos.items()
    ]


def _formas_suru(escritura: str, lectura: str, infinitivo: Optional[str]):
    base_e = escritura[:-2] if escritura.endswith("する") else escritura
    base_l = lectura[:-2] if lectura.endswith("する") else lectura
    sufijos = {
        "diccionario": "する",
        "masu": "します",
        "nai": "しない",
        "masen": "しません",
        "ta": "した",
        "mashita": "しました",
        "nakatta": "しなかった",
        "masen_deshita": "しませんでした",
        "te": "して",
        "potencial": "できる",
        "pasiva": "される",
        "causativa": "させる",
        "volitiva": "しよう",
        "condicional_ba": "すれば",
        "condicional_tara": "したら",
        "imperativa": "しろ",
        "prohibitiva": "するな",
    }
    return [
        _forma(clave, base_e, sufijo, base_l, sufijo, infinitivo)
        for clave, sufijo in sufijos.items()
    ]


def _formas_kuru(escritura: str, lectura: str, infinitivo: Optional[str]):
    if escritura == "くる":
        base_e = ""
    else:
        base_e = escritura[:-1] if escritura.endswith("る") else escritura
    # (sufijo escritura, sufijo lectura) por forma.
    sufijos = {
        "diccionario": ("る", "る"),
        "masu": ("ます", "ます"),
        "nai": ("ない", "ない"),
        "masen": ("ません", "ません"),
        "ta": ("た", "た"),
        "mashita": ("ました", "ました"),
        "nakatta": ("なかった", "なかった"),
        "masen_deshita": ("ませんでした", "ませんでした"),
        "te": ("て", "て"),
        "potencial": ("られる", "られる"),
        "pasiva": ("られる", "られる"),
        "causativa": ("させる", "させる"),
        "volitiva": ("よう", "よう"),
        "condicional_ba": ("れば", "れば"),
        "condicional_tara": ("たら", "たら"),
        "imperativa": ("い", "い"),
        "prohibitiva": ("るな", "るな"),
    }
    # Raíz de lectura según la forma: き para masu/ta/te/mashita, こ para el
    # resto. Así 来ます → きます y 来ない → こない.
    formas = []
    for clave, (suf_e, suf_l) in sufijos.items():
        lectura_raiz = ""
        if clave in ("masu", "mashita", "te", "ta"):
            lectura_raiz = "き"
        elif clave in ("diccionario", "prohibitiva"):
            lectura_raiz = "く"
        else:
            lectura_raiz = "こ"
        raiz_e = base_e if base_e else ""
        forma = _forma(clave, raiz_e, suf_e, lectura_raiz, suf_l, infinitivo)
        # Para verbos escritos solo en kana, la escritura sigue a la lectura.
        if not base_e:
            forma.escritura = lectura_raiz + suf_l
            forma.raiz = lectura_raiz
            forma.sufijo = suf_l
        formas.append(forma)
    return formas


# ── Servicio ──────────────────────────────────────────────────────────────────

class ConjugadorVerbal:
    """Genera todas las conjugaciones fundamentales de un verbo japonés."""

    def clasificar(
        self,
        verbo: str,
        lectura: Optional[str] = None,
        tipo: Optional[str] = None,
    ) -> ClaseVerbal:
        return clasificar_verbo(verbo, lectura, tipo)[0]

    def conjugar(
        self,
        verbo: str,
        lectura: Optional[str] = None,
        tipo: Optional[str] = None,
        significado: Optional[str] = None,
    ) -> ResultadoConjugacion:
        """Devuelve el resultado estructurado listo para serializar a JSON."""
        escritura = (verbo or "").strip()
        lectura = (lectura or escritura).strip()
        infinitivo = (significado or "").strip() or None

        clase, confianza, requiere_ia = clasificar_verbo(escritura, lectura, tipo)
        nota = None
        base = lectura or escritura
        if clase is ClaseVerbal.DESCONOCIDA:
            nota = "No se pudo clasificar el verbo; requiere revisión."
        elif any(m in base for m in _ZURU):
            nota = "Verbo en -ずる: variante irregular, se recomienda validar con IA."
            requiere_ia = True
        elif requiere_ia:
            nota = "Clasificación irregular o arcaica; conviene validar con IA."

        generadores = {
            ClaseVerbal.GODAN: _formas_godan,
            ClaseVerbal.ICHIDAN: _formas_ichidan,
            ClaseVerbal.SURU: _formas_suru,
            ClaseVerbal.KURU: _formas_kuru,
        }
        generador = generadores.get(clase)
        formas: list[FormaConjugada] = []
        if generador is not None:
            try:
                formas = generador(escritura, lectura, infinitivo)
            except (KeyError, IndexError):
                forma = _forma(
                    "diccionario", escritura, "", lectura, "", infinitivo
                )
                formas = [forma]
                clase = ClaseVerbal.DESCONOCIDA
                confianza = "baja"
                requiere_ia = True
                nota = "Conjugación no disponible de forma determinista."
        else:
            formas = [
                _forma("diccionario", escritura, "", lectura, "", infinitivo)
            ]

        return ResultadoConjugacion(
            verbo=escritura,
            lectura=lectura,
            romaji=_a_romaji(lectura),
            clase=clase.value,
            grupo=GRUPO_POR_CLASE.get(clase, 0),
            confianza=confianza,
            requiere_ia=requiere_ia,
            nota=nota,
            conjugaciones=formas,
        )


# Nombre pedido en el diseño original; se conserva como alias.
VerbConjugationService = ConjugadorVerbal

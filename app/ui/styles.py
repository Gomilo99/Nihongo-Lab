THEMES = {
    "washi": {
        "bg_main": "#FDFBF7",         # Crema / washi
        "bg_card": "#FFFFFF",
        "bg_vocab": "#F3EBDD",
        "bg_sidebar": "#F3EFE6",
        "text_main": "#2B2B2B",       # Tinta sumi
        "text_secondary": "#5C5C5C",
        "accent": "#E03C31",          # Bermellón
        "accent_hover": "#C9362C",
        "border": "#E5E0D8",
        "kanji_grid": "#E5E0D8"
    },
    "sumi": {
        "bg_main": "#1E1E1E",         # Grafito
        "bg_card": "#2A2A2A",
        "bg_vocab": "#252525",
        "bg_sidebar": "#171717",
        "text_main": "#F4F1EB",       # Marfil
        "text_secondary": "#A0A0A0",
        "accent": "#D9483F",          # Bermellón suave
        "accent_hover": "#ED574D",
        "border": "#3A3A3A",
        "kanji_grid": "#4A4A4A"
    },
    "sakura": {
        "bg_main": "#FFF5F7",         # Beige rosado claro
        "bg_card": "#FFFFFF",
        "bg_vocab": "#FFF0F3",
        "bg_sidebar": "#FCE4EC",      # Rosado muy tenue
        "text_main": "#5D4037",       # Marroncito
        "text_secondary": "#8D6E63",
        "accent": "#F06292",          # Rosa sakura intenso
        "accent_hover": "#E91E63",
        "border": "#F8BBD0",          # Rosa pálido
        "kanji_grid": "#F8BBD0"
    },
    "matcha": {
        "bg_main": "#F4F7F0",         # Verde té muy claro
        "bg_card": "#FFFFFF",
        "bg_vocab": "#E7F0E0",
        "bg_sidebar": "#E3EDDB",
        "text_main": "#26301F",       # Verde casi negro
        "text_secondary": "#55604A",
        "accent": "#4C8B3B",          # Verde matcha
        "accent_hover": "#3A6E2C",
        "border": "#CFDCC4",
        "kanji_grid": "#CFDCC4"
    },
    "umi": {
        "bg_main": "#141A24",         # Azul noche
        "bg_card": "#1C2430",
        "bg_vocab": "#18202B",
        "bg_sidebar": "#0F141C",
        "text_main": "#E8EDF5",       # Blanco azulado
        "text_secondary": "#97A3B6",
        "accent": "#4C9AFF",          # Azul eléctrico
        "accent_hover": "#6FB4FF",
        "border": "#2A3444",
        "kanji_grid": "#38455A"
    },
    "momiji": {
        "bg_main": "#FFF7F0",         # Crema cálida de otoño
        "bg_card": "#FFFFFF",
        "bg_vocab": "#FCE9DC",
        "bg_sidebar": "#FAE7D8",
        "text_main": "#4A2F1E",       # Marrón hoja seca
        "text_secondary": "#7A5B44",
        "accent": "#D9541E",          # Bermellón arce
        "accent_hover": "#B8410F",
        "border": "#F0D3BE",
        "kanji_grid": "#F0D3BE"
    },
    "murasaki": {
        "bg_main": "#F6F4FA",         # Violeta muy claro
        "bg_card": "#FFFFFF",
        "bg_vocab": "#EAE5F5",
        "bg_sidebar": "#E4DEF2",
        "text_main": "#2E2740",
        "text_secondary": "#5C5375",
        "accent": "#6B4E9E",          # Murasaki
        "accent_hover": "#563C82",
        "border": "#D6CEE8",
        "kanji_grid": "#D6CEE8"
    }
}

# Temas con fondo oscuro: necesitan elementos en color claro (flechas del
# spinner, placeholders, etc.).
TEMAS_OSCUROS = {"sumi", "umi"}

from pathlib import Path

_ACTIVE_THEME = {"name": "washi"}

# Tema claro y oscuro que se usan cuando el tema activo es "auto".
_TEMA_CLARO = "washi"
_TEMA_OSCURO = "sumi"


def _sistema_es_oscuro() -> bool:
    """Detecta el modo claro/oscuro del sistema operativo.

    Se apoya en Qt (``QStyleHints.colorScheme``, Qt 6.5+) y, si no está
    disponible, en el registro de Windows. Ante cualquier duda devuelve claro,
    de modo que la aplicación nunca queda ilegible.
    """
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
        if app is not None:
            esquema = app.styleHints().colorScheme()
            if esquema == Qt.ColorScheme.Dark:
                return True
            if esquema == Qt.ColorScheme.Light:
                return False
    except Exception:
        pass
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as clave:
            return winreg.QueryValueEx(clave, "AppsUseLightTheme")[0] == 0
    except Exception:
        return False


def resolver_tema(theme_name) -> str:
    """Convierte un nombre de tema (posiblemente "auto") en uno real."""
    if theme_name == "auto":
        return _TEMA_OSCURO if _sistema_es_oscuro() else _TEMA_CLARO
    return theme_name if theme_name in THEMES else _TEMA_CLARO


def current_theme_name() -> str:
    return _ACTIVE_THEME["name"]


def active_palette() -> dict:
    return THEMES[resolver_tema(_ACTIVE_THEME["name"])]


def get_stylesheet(theme_name="washi"):
    tema = resolver_tema(theme_name)
    t = THEMES[tema]
    _ACTIVE_THEME["name"] = (
        theme_name if theme_name in THEMES or theme_name == "auto" else _TEMA_CLARO
    )
    assets_dir = Path(__file__).parent / "assets"
    oscuro = tema in TEMAS_OSCUROS
    up_arrow = (assets_dir / ("spin_up_light.svg" if oscuro else "spin_up_dark.svg")).as_posix()
    down_arrow = (assets_dir / ("spin_down_light.svg" if oscuro else "spin_down_dark.svg")).as_posix()
    
    return f"""
    QMainWindow {{
        background-color: {t['bg_main']};
    }}

    /* OJO: QAbstractScrollArea::setWidget() reparenta la página al viewport,
       por lo que "QScrollArea > QWidget" nunca casa. Hay que bajar un nivel más. */
    #MainContent, QStackedWidget, QScrollArea, QStackedWidget > QWidget,
    QAbstractScrollArea > QWidget > QWidget, QAbstractScrollArea::viewport {{
        background-color: {t['bg_main']};
        color: {t['text_main']};
        border: none;
    }}
    
    QWidget {{
        color: {t['text_main']};
        font-family: "Noto Sans JP", "Segoe UI", sans-serif;
        font-size: 16px; /* Aumento del tamaño general de la UI */
    }}

    QDialog {{
        background-color: {t['bg_main']};
        color: {t['text_main']};
    }}

    QDialog QLabel {{
        background-color: transparent;
        color: {t['text_main']};
    }}

    QDialog QLineEdit, QDialog QComboBox {{
        background-color: {t['bg_card']};
        color: {t['text_main']};
        border: 1px solid {t['border']};
    }}

    QDialog QPushButton {{
        background-color: {t['bg_card']};
        color: {t['text_main']};
        border: 1px solid {t['border']};
        border-radius: 6px;
        padding: 6px 16px;
    }}

    QDialog QPushButton:hover {{
        background-color: {t['border']};
    }}
    
    /* Forzar fondo y color en controles para evitar conflictos con el tema del Sistema Operativo */
    QComboBox {{
        background-color: {t['bg_card']};
        color: {t['text_main']};
        border: 1px solid {t['border']};
        border-radius: 6px;
        padding: 5px 10px;
        min-height: 30px;
    }}
    
    QSpinBox {{
        background-color: {t['bg_card']};
        color: {t['text_main']};
        border: 1px solid {t['border']};
        border-radius: 6px;
        padding: 2px 5px;
        min-height: 30px;
    }}
    
    QSpinBox::up-button {{
        subcontrol-origin: border;
        subcontrol-position: top right;
        width: 24px;
        border-left: 1px solid {t['border']};
        border-bottom: 1px solid {t['border']};
        background-color: {t['bg_sidebar']};
        border-top-right-radius: 6px;
    }}
    
    QSpinBox::down-button {{
        subcontrol-origin: border;
        subcontrol-position: bottom right;
        width: 24px;
        border-left: 1px solid {t['border']};
        background-color: {t['bg_sidebar']};
        border-bottom-right-radius: 6px;
    }}

    QSpinBox::up-arrow {{
        image: url({up_arrow});
        width: 14px;
        height: 8px;
    }}

    QSpinBox::down-arrow {{
        image: url({down_arrow});
        width: 14px;
        height: 8px;
    }}
    
    QComboBox::drop-down {{
        border: none;
    }}
    
    QComboBox QAbstractItemView {{
        background-color: {t['bg_card']};
        color: {t['text_main']};
        selection-background-color: {t['accent']};
        selection-color: white;
    }}

    QLineEdit, QListWidget, QTableWidget, QTableWidget QLineEdit {{
        background-color: {t['bg_card']};
        color: {t['text_main']};
        border: 1px solid {t['border']};
        border-radius: 6px;
        selection-background-color: {t['accent']};
        selection-color: white;
    }}

    QTableWidget {{
        gridline-color: {t['border']};
        alternate-background-color: {t['bg_sidebar']};
    }}

    QHeaderView::section {{
        background-color: {t['bg_sidebar']};
        color: {t['text_main']};
        border: 1px solid {t['border']};
        padding: 6px;
    }}

    QScrollArea, QAbstractScrollArea::viewport {{
        background-color: {t['bg_main']};
        color: {t['text_main']};
    }}

    QPushButton {{
        background-color: {t['bg_card']};
        color: {t['text_main']};
        border: 1px solid {t['border']};
        border-radius: 6px;
        padding: 7px 12px;
    }}

    QPushButton:hover {{
        background-color: {t['bg_sidebar']};
    }}
    
    #Sidebar {{
        background-color: {t['bg_sidebar']};
        border-right: 1px solid {t['border']};
    }}
    
    #Sidebar QPushButton {{
        background-color: transparent;
        border: none;
        padding: 15px;
        text-align: left;
        font-size: 16px; /* Aumentado */
        color: {t['text_main']};
        border-radius: 8px;
        margin: 4px 8px;
    }}
    
    #Sidebar QPushButton:hover {{
        background-color: {t['border']};
    }}
    
    #Sidebar QPushButton:checked {{
        background-color: {t['accent']};
        color: white;
        font-weight: bold;
    }}

    #Sidebar[collapsed="true"] QPushButton {{
        padding: 12px 4px;
        margin: 4px 6px;
        text-align: center;
    }}

    #Sidebar[collapsed="true"] QPushButton:checked {{
        padding: 12px 4px;
    }}
    
    .Card {{
        background-color: {t['bg_card']};
        border: 1px solid {t['border']};
        border-radius: 12px;
    }}

    #TraduccionPendienteBar {{
        background-color: {t['bg_card']};
        border: 1px solid {t['border']};
        border-radius: 10px;
        padding: 8px;
        margin: 4px 0px;
    }}

    #BotonTraducirPendientes {{
        background-color: {t['accent']};
        color: white;
        font-weight: bold;
        border: 1px solid {t['accent']};
    }}

    #BotonTraducirPendientes:hover {{
        background-color: {t['accent_hover']};
    }}

    #BotonTraducirPendientes:disabled {{
        background-color: {t['bg_vocab']};
        color: {t['text_secondary']};
        border-color: {t['border']};
    }}

    QLabel.Secondary {{
        color: {t['text_secondary']};
    }}

    QFrame.DictionaryResult {{
        background-color: {t['bg_vocab']};
        border: 1px solid {t['border']};
        border-radius: 8px;
    }}

    QFrame.DictionaryResult:hover {{
        border: 1px solid {t['accent']};
    }}

    QListWidget::item:selected QFrame.DictionaryResult {{
        background-color: {t['bg_sidebar']};
        border: 2px solid {t['accent']};
    }}

    QLabel.ResultWord {{
        color: {t['text_main']};
        font-size: 22px;
        font-weight: bold;
        font-family: "Klee One", "Yuji Syuku", "Noto Serif JP", serif;
    }}

    QLabel.ResultReading {{
        color: {t['text_secondary']};
        font-size: 14px;
    }}

    QLabel.ResultMeaning {{
        color: {t['text_main']};
    }}

    QFrame.DictionaryDetail {{
        background-color: {t['bg_vocab']};
        border: 1px solid {t['border']};
        border-radius: 12px;
    }}

    QLabel.DictionaryWord {{
        color: {t['text_main']};
        font-size: 42px;
        font-weight: bold;
        font-family: "Klee One", "Yuji Syuku", "Noto Serif JP", serif;
    }}

    QLabel.DictionaryReading {{
        color: {t['text_secondary']};
        font-size: 16px;
    }}

    QTextBrowser {{
        background-color: {t['bg_main']};
        color: {t['text_main']};
        border: 1px solid {t['border']};
        border-radius: 6px;
        padding: 8px;
    }}
    
    QPushButton.ActionBtn {{
        background-color: {t['accent']};
        color: white;
        border: none;
        border-radius: 8px;
        padding: 12px 24px;
        font-size: 16px;
        font-weight: bold;
    }}
    
    QPushButton.ActionBtn:hover {{
        background-color: {t['accent_hover']};
    }}

    QPushButton.KanjiChip {{
        background-color: {t['bg_sidebar']};
        color: {t['text_main']};
        border: 1px solid {t['accent']};
        border-radius: 16px;
        padding: 4px 14px;
        font-size: 24px;
        font-family: "Klee One", "Yuji Syuku", "Noto Serif JP", serif;
    }}

    QPushButton.KanjiChip:hover {{
        background-color: {t['accent']};
        color: white;
    }}
    
    QLabel.Title {{
        font-size: 28px;
        font-weight: bold;
        margin-bottom: 10px;
    }}
    
    QLabel.KanjiBig {{
        font-family: "Klee One", "Yuji Syuku", "Noto Serif JP", serif;
        font-size: 96px;
        color: {t['text_main']};
    }}

    QLabel.DetailWord {{
        font-family: "Klee One", "Yuji Syuku", "Noto Serif JP", serif;
        font-size: 40px;
        font-weight: bold;
        color: {t['text_main']};
    }}

    QLabel.DetailReadingBox {{
        color: {t['text_secondary']};
        font-size: 15px;
    }}

    QLabel.KanjiGraphTitle {{
        font-family: "Klee One", "Yuji Syuku", "Noto Serif JP", serif;
        font-size: 112px;
        font-weight: bold;
        color: {t['text_main']};
    }}
    
    /* Grid de caligrafía (Genko Yoshi) */
    .KanjiBox {{
        background-color: {t['bg_vocab']};
        border: 2px solid {t['border']};
        border-radius: 8px;
    }}

    /* ── Tarjetas de Frases ───────────────────────────────────────────────── */

    QFrame.PhraseCard {{
        background-color: {t['bg_vocab']};
        border: 1px solid {t['border']};
        border-radius: 8px;
    }}

    QFrame.PhraseCard:hover {{
        border: 1px solid {t['accent']};
    }}

    QListWidget::item:selected QFrame.PhraseCard {{
        border: 2px solid {t['accent']};
    }}

    QLabel.PhraseJapanese {{
        font-size: 20px;
        font-family: "Klee One", "Noto Serif JP", serif;
        color: {t['text_main']};
    }}

    QLabel.PhraseTranslation {{
        font-size: 14px;
        color: {t['text_secondary']};
    }}

    QLabel.PhraseTags, QLabel.PhraseKanjis {{
        font-size: 12px;
        color: {t['text_secondary']};
    }}

    /* ── Tarjetas de Kanji ───────────────────────────────────────────────── */

    QFrame.KanjiCard {{
        background-color: {t['bg_vocab']};
        border: 1px solid {t['border']};
        border-radius: 8px;
    }}

    QFrame.KanjiCard:hover {{
        border: 1px solid {t['accent']};
    }}

    QListWidget::item:selected QFrame.KanjiCard {{
        border: 2px solid {t['accent']};
    }}

    QLabel.KanjiCardChar {{
        font-family: "Klee One", "Yuji Syuku", "Noto Serif JP", serif;
        font-size: 48px;
        font-weight: bold;
        color: {t['text_main']};
    }}

    QLabel.KanjiCardReading {{
        font-size: 14px;
        color: {t['text_secondary']};
    }}

    QLabel.KanjiCardMeaning {{
        font-size: 15px;
        color: {t['text_main']};
    }}

    /* ── Tarjetas de Listas ──────────────────────────────────────────────── */

    QFrame.ListCard {{
        background-color: {t['bg_vocab']};
        border: 1px solid {t['border']};
        border-radius: 8px;
    }}

    QFrame.ListCard:hover {{
        border: 1px solid {t['accent']};
    }}

    QListWidget::item:selected QFrame.ListCard {{
        border: 2px solid {t['accent']};
    }}

    QLabel.ListCardName {{
        font-size: 15px;
        font-weight: bold;
        color: {t['text_main']};
    }}

    /* ── Panel de conjugaciones ──────────────────────────────────────────── */

    QPushButton.ConjugationHeader {{
        background-color: {t['bg_sidebar']};
        color: {t['text_main']};
        border: 1px solid {t['border']};
        border-radius: 8px;
        padding: 10px 14px;
        text-align: left;
        font-weight: bold;
    }}

    QPushButton.ConjugationHeader:hover {{
        border: 1px solid {t['accent']};
    }}

    QPushButton.ConjugationTab, QPushButton.ConjugationSubTab {{
        background-color: {t['bg_card']};
        color: {t['text_main']};
        border: 1px solid {t['border']};
        border-radius: 14px;
        padding: 5px 16px;
    }}

    QPushButton.ConjugationTab:checked, QPushButton.ConjugationSubTab:checked {{
        background-color: {t['accent']};
        color: white;
        border: 1px solid {t['accent']};
        font-weight: bold;
    }}

    QFrame.ConjugationRow {{
        background-color: {t['bg_vocab']};
        border: 1px solid {t['border']};
        border-radius: 8px;
    }}

    QLabel.ConjugationSense {{
        color: {t['text_secondary']};
    }}
    """

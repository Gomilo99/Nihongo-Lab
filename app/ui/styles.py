THEMES = {
    "washi": {
        "bg_main": "#FDFBF7",         # Crema / washi
        "bg_card": "#FFFFFF",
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
        "bg_sidebar": "#FCE4EC",      # Rosado muy tenue
        "text_main": "#5D4037",       # Marroncito
        "text_secondary": "#8D6E63",
        "accent": "#F06292",          # Rosa sakura intenso
        "accent_hover": "#E91E63",
        "border": "#F8BBD0",          # Rosa pálido
        "kanji_grid": "#F8BBD0"
    }
}

from pathlib import Path

def get_stylesheet(theme_name="washi"):
    t = THEMES.get(theme_name, THEMES["washi"])
    assets_dir = Path(__file__).parent / "assets"
    up_arrow = (assets_dir / ("spin_up_light.svg" if theme_name == "sumi" else "spin_up_dark.svg")).as_posix()
    down_arrow = (assets_dir / ("spin_down_light.svg" if theme_name == "sumi" else "spin_down_dark.svg")).as_posix()
    
    return f"""
    QMainWindow {{
        background-color: {t['bg_main']};
    }}

    #MainContent, QStackedWidget, QScrollArea, QScrollArea > QWidget,
    QAbstractScrollArea::viewport {{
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

    QLabel.Secondary {{
        color: {t['text_secondary']};
    }}

    QFrame.DictionaryResult {{
        background-color: {t['bg_card']};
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
        font-size: 30px;
        font-weight: bold;
    }}

    QLabel.ResultReading {{
        color: {t['text_secondary']};
        font-size: 14px;
    }}

    QLabel.ResultMeaning {{
        color: {t['text_main']};
    }}

    QFrame.DictionaryDetail {{
        background-color: {t['bg_card']};
        border: 1px solid {t['border']};
        border-radius: 12px;
    }}

    QLabel.DictionaryWord {{
        color: {t['text_main']};
        font-size: 64px;
        font-weight: bold;
    }}

    QLabel.DictionaryReading {{
        color: {t['text_secondary']};
        font-size: 20px;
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
    
    /* Grid de caligrafía (Genko Yoshi) */
    .KanjiBox {{
        background-color: {t['bg_card']};
        border: 2px solid {t['border']};
        border-radius: 8px;
    }}
    """

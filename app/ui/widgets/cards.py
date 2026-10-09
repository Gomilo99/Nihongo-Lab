"""Tarjetas de lista renderizadas con QStyledItemDelegate.

Antes cada fila creaba un árbol de 6-10 widgets propios (QFrame + QLabels).
Con 500-1000 filas eso dejaba el árbol de la ventana en decenas de miles de
widgets: cada pulsación de tecla reconstruía cientos de ellos y cada cambio de
tema obligaba a Qt a reparsear la hoja de estilos sobre todos ellos (medido:
+8 s por cambio de tema y +3 s por refresco).

Aquí las filas se pintan directamente con el mismo layout, tipografías y
colores que usaban las tarjetas originales, así que la apariencia se mantiene
pero el coste por fila pasa a ser prácticamente cero.
"""

from PySide6.QtCore import QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPen, QPainter
from PySide6.QtWidgets import QLabel, QStyle, QStyledItemDelegate

from app.ui.styles import active_palette

ROW_ROLE = Qt.UserRole + 1

LEVEL_COLORS = {5: "#4f9d69", 4: "#4385c5", 3: "#c69a2b", 2: "#d97732", 1: "#b94b65"}

# Mismas familias que declara styles.py para que las métricas coincidan.
DISPLAY_FAMILIES = ["Klee One", "Yuji Syuku", "Noto Serif JP", "serif"]
BODY_FAMILIES = ["Noto Sans JP", "Segoe UI", "sans-serif"]
PHRASE_JA_FAMILIES = ["Klee One", "Noto Serif JP", "serif"]

WORD_BADGE_SS = "padding: 3px 7px; border-radius: 9px;"
SMALL_BADGE_SS = "padding: 2px 8px; border-radius: 9px; font-size: 12px;"

# Alto de la tarjeta de palabra con español e inglés visibles a la vez.
WORD_CARD_HEIGHT = 132


def _font(families, px, bold=False):
    font = QFont()
    font.setFamilies(list(families))
    font.setPixelSize(px)
    font.setBold(bold)
    return font


def display_font(px, bold=False):
    return _font(DISPLAY_FAMILIES, px, bold)


def body_font(px, bold=False):
    return _font(BODY_FAMILIES, px, bold)


def wrapped_height(text, font, width):
    """Alto que ocuparía `text` con word-wrap en `width` (igual que QLabel)."""
    if not text:
        return QFontMetrics(font).height()
    metrics = QFontMetrics(font)
    rect = metrics.boundingRect(
        QRect(0, 0, max(int(width), 1), 1_000_000), Qt.TextWordWrap, text
    )
    return max(rect.height(), metrics.height())


def elide(text, font, width):
    metrics = QFontMetrics(font)
    return metrics.elidedText(text or "", Qt.ElideRight, max(int(width), 1))


class _Badge:
    """Medidor de badges basado en QLabel para replicar su sizeHint exacto."""

    def __init__(self, font, padding_x, padding_y, ss):
        self.font = font
        self.padding_x = padding_x
        self.padding_y = padding_y
        self.ss = ss
        self._cache = {}

    def size(self, text):
        key = text
        cached = self._cache.get(key)
        if cached is None:
            label = QLabel(text or "")
            label.setFont(self.font)
            label.setStyleSheet(self.ss)
            label.ensurePolished()
            cached = label.sizeHint()
            self._cache[key] = cached
        return cached

    def paint(self, painter, right, top, text, background, height=None):
        size = self.size(text)
        width, h = size.width(), height if height is not None else size.height()
        rect = QRect(int(round(right - width)), int(round(top)), int(width), int(h))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(background))
        painter.drawRoundedRect(QRectF(rect), 9, 9)
        painter.setFont(self.font)
        painter.setPen(QColor("#ffffff"))
        painter.drawText(rect, Qt.AlignCenter, text or "")
        return width


class _CardDelegate(QStyledItemDelegate):
    """Base: pinta el fondo redondeado y borde de la tarjeta."""

    height = 0
    uniform = True

    def __init__(self, width_provider=None):
        super().__init__()
        self._width_provider = width_provider

    def sizeHint(self, option, index):
        return QSize(0, self.height)

    def _row(self, index):
        row = index.data(ROW_ROLE)
        return row if isinstance(row, dict) else {}

    def _viewport_width(self, option):
        width = self._width_provider() if self._width_provider else 0
        if not width:
            width = option.rect.width()
        return int(width)

    def paint(self, painter, option, index):
        palette = active_palette()
        rect = QRectF(option.rect).adjusted(0.5, 0.5, -0.5, -0.5)
        selected = bool(option.state & QStyle.State_Selected)
        hovered = bool(option.state & QStyle.State_MouseOver)

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        fill = palette["bg_sidebar"] if selected else palette["bg_vocab"]
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(palette["bg_vocab"]))
        painter.drawRect(option.rect)
        if selected or hovered:
            painter.setPen(QPen(QColor(palette["accent"]), 2 if selected else 1))
        else:
            painter.setPen(QPen(QColor(palette["border"]), 1))
        painter.setBrush(QColor(fill))
        painter.drawRoundedRect(rect, 8, 8)
        inner = option.rect.adjusted(1, 1, -1, -1)
        painter.setClipRect(inner)
        painter.translate(inner.x(), inner.y())
        try:
            self._content(painter, QRect(0, 0, inner.width(), inner.height()), index, palette)
        finally:
            painter.setClipping(False)
            painter.restore()


class WordCardDelegate(_CardDelegate):
    """Tarjeta de palabra (diccionario y listas)."""

    def __init__(self, height, fallback="Traducción pendiente", width_provider=None):
        super().__init__(width_provider)
        self.height = height
        self.fallback = fallback
        self._badge = _Badge(body_font(16), 7, 3, WORD_BADGE_SS)
        self._dos_lineas = height >= WORD_CARD_HEIGHT
        if self._dos_lineas:
            self._top, self._word_h = 8, 28
            self._reading_y, self._reading_h = 42, 22
            self._meaning_es_y, self._meaning_es_h = 68, 24
            self._meaning_en_y, self._meaning_en_h = 94, 22
        else:
            self._top, self._word_h = 8, 22
            self._reading_y, self._reading_h = 36, 19
            self._meaning_es_y, self._meaning_es_h = 61, 19
            self._meaning_en_y, self._meaning_en_h = 0, 0

    def _content(self, painter, rect, index, palette):
        row = self._row(index)
        margin_x, margin_right = 12, rect.width() - 12

        level = f"N{row.get('jlpt')}" if row.get("jlpt") else "Sin nivel"
        color = LEVEL_COLORS.get(row.get("jlpt"), "#777777")
        badge_w = self._badge.size(level).width()

        word_font = display_font(22, True)
        painter.setFont(word_font)
        painter.setPen(QColor(palette["text_main"]))
        word_width = margin_right - margin_x - badge_w - 12
        painter.drawText(
            QRect(margin_x, self._top, word_width, self._word_h),
            Qt.AlignLeft | Qt.AlignVCenter,
            elide(row.get("texto") or "", word_font, word_width),
        )
        self._badge.paint(
            painter, margin_right, self._top, level, color, height=self._word_h
        )

        reading_font = body_font(14)
        painter.setFont(reading_font)
        painter.setPen(QColor(palette["text_secondary"]))
        painter.drawText(
            QRect(margin_x, self._reading_y, margin_right - margin_x, self._reading_h),
            Qt.AlignLeft | Qt.AlignVCenter,
            f"{row.get('lectura_kana') or '—'}  ·  {row.get('romaji') or '—'}",
        )

        meaning_width = margin_right - margin_x
        es_text = row.get("significado_es") or self.fallback
        meaning_font = body_font(16)
        painter.setFont(meaning_font)
        painter.setPen(QColor(palette["text_main"]))
        painter.drawText(
            QRect(margin_x, self._meaning_es_y, meaning_width, self._meaning_es_h),
            Qt.AlignLeft | Qt.AlignVCenter,
            elide(es_text, meaning_font, meaning_width),
        )

        if self._dos_lineas:
            en_text = row.get("significado_en") or ""
            if en_text:
                en_font = body_font(13)
                painter.setFont(en_font)
                painter.setPen(QColor(palette["text_secondary"]))
                painter.drawText(
                    QRect(margin_x, self._meaning_en_y, meaning_width, self._meaning_en_h),
                    Qt.AlignLeft | Qt.AlignVCenter,
                    elide(f"EN · {en_text}", en_font, meaning_width),
                )


class KanjiCardDelegate(_CardDelegate):
    """Tarjeta del glosario de kanji."""

    height = 100

    def __init__(self, width_provider=None):
        super().__init__(width_provider)
        self._badge = _Badge(body_font(12), 8, 2, SMALL_BADGE_SS)

    def _content(self, painter, rect, index, palette):
        row = self._row(index)
        left, right = 12, rect.width() - 12

        kanji_font = display_font(48, True)
        painter.setFont(kanji_font)
        painter.setPen(QColor(palette["text_main"]))
        painter.drawText(
            QRect(left, 10, 70, 78), Qt.AlignCenter, row.get("caracter") or ""
        )

        level = f"N{row.get('jlpt')}" if row.get("jlpt") else "Sin nivel"
        color = LEVEL_COLORS.get(row.get("jlpt"), "#777777")
        badge_w = self._badge.size(level).width()
        self._badge.paint(painter, right, 10, level, color, height=20)

        col_left = left + 70 + 12
        col_right = right - badge_w - 12

        readings = [row.get("onyomi"), row.get("kunyomi")]
        reading = next((v.split(",")[0].strip() for v in readings if v), "—")
        strokes = str(row["trazos"]) if row.get("trazos") else "?"
        meaning = (
            row.get("significado_es") or row.get("significado_en") or "Sin significado"
        )

        rows = (
            (f"読み: {reading}", body_font(14), 10, 24, palette["text_secondary"]),
            (meaning, body_font(15), 37, 24, palette["text_main"]),
            (f"Trazos: {strokes}", body_font(16), 64, 24, palette["text_secondary"]),
        )
        col_width = max(col_right - col_left, 1)
        for text, font, y, height, color_text in rows:
            painter.setFont(font)
            painter.setPen(QColor(color_text))
            painter.drawText(
                QRect(col_left, y, col_width, height),
                Qt.AlignLeft | Qt.AlignVCenter,
                elide(text, font, col_width),
            )


class PhraseCardDelegate(_CardDelegate):
    """Tarjeta de frase; la altura depende del textos envueltos en el ancho real."""

    uniform = False

    def __init__(self, width_provider=None):
        super().__init__(width_provider)
        self._badge = _Badge(body_font(12), 8, 2, SMALL_BADGE_SS)

    def _texts(self, row):
        tags = row.get("tags") or []
        kanjis = row.get("kanjis") or []
        tags_text = "  ".join(f"#{tag['nombre']}" for tag in tags) or "Sin tags"
        kanji_text = " · ".join(k["caracter"] for k in kanjis)
        kanji_line = f"Kanjis: {kanji_text or 'ninguno'}"
        return tags_text, kanji_line

    def sizeHint(self, option, index):
        width = self._viewport_width(option)
        if width <= 0:
            return QSize(0, 92)
        return QSize(0, self._height(self._row(index), width))

    def _height(self, row, width):
        inner = width - 30
        ja_font = _font(PHRASE_JA_FAMILIES, 20)
        tr_font = body_font(14)
        small = body_font(12)
        badge_w = self._badge.size(row.get("origen") or "mia").width()
        tags_text, kanji_line = self._texts(row)

        top = max(
            wrapped_height(row.get("texto_ja") or "", ja_font, inner - badge_w - 4),
            self._badge.size(row.get("origen") or "mia").height(),
        )
        return (
            10
            + top
            + 4
            + wrapped_height(row.get("traduccion_es") or "", tr_font, inner)
            + 4
            + wrapped_height(tags_text, small, inner)
            + 4
            + wrapped_height(kanji_line, small, inner)
            + 12
        )

    def _content(self, painter, rect, index, palette):
        row = self._row(index)
        margin_x, margin_right = 14, rect.width() - 14
        inner = margin_right - margin_x
        origin = row.get("origen") or "mia"
        origin_colors = {"mia": "#4385c5", "tatoeba": "#4f9d69", "corregida": "#c69a2b"}

        badge_w = self._badge.size(origin).width()
        ja_font = _font(PHRASE_JA_FAMILIES, 20)
        ja_width = inner - badge_w - 4
        ja_height = wrapped_height(row.get("texto_ja") or "", ja_font, ja_width)

        painter.setFont(ja_font)
        painter.setPen(QColor(palette["text_main"]))
        painter.drawText(
            QRect(margin_x, 10, ja_width, ja_height),
            Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap,
            row.get("texto_ja") or "",
        )
        self._badge.paint(
            painter, margin_right, 10, origin, origin_colors.get(origin, "#777777"),
            height=20,
        )

        y = 10 + max(ja_height, 20) + 4
        lines = (
            (row.get("traduccion_es") or "", body_font(14), palette["text_secondary"]),
        )
        tags_text, kanji_line = self._texts(row)
        lines += (
            (tags_text, body_font(12), palette["text_secondary"]),
            (kanji_line, body_font(12), palette["text_secondary"]),
        )
        for text, font, color_text in lines:
            height = wrapped_height(text, font, inner)
            painter.setFont(font)
            painter.setPen(QColor(color_text))
            painter.drawText(
                QRect(margin_x, y, inner, height),
                Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap,
                text,
            )
            y += height + 4

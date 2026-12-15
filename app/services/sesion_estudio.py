from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SesionEstudio:
    """Selección compartida entre Aleatorizador y el módulo Práctica."""

    origen: str = "manual"
    palabra_ids: list[int] = field(default_factory=list)
    kanji_ids: list[int] = field(default_factory=list)

    def ids(self) -> list[tuple[str, int]]:
        return (
            [("word", item_id) for item_id in self.palabra_ids]
            + [("kanji", item_id) for item_id in self.kanji_ids]
        )

    def reemplazar(self, palabra_ids=None, kanji_ids=None, origen: str = "manual") -> None:
        self.palabra_ids = list(dict.fromkeys(palabra_ids or []))
        self.kanji_ids = list(dict.fromkeys(kanji_ids or []))
        self.origen = origen

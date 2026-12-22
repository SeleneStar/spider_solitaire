"""Fonts, colors and resource paths for the Kivy interface."""

from __future__ import annotations

from pathlib import Path
import sys


def project_root() -> Path:
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        return Path(bundle)
    return Path(__file__).resolve().parents[1]


def asset_path(*parts: str) -> Path:
    return project_root().joinpath("assets", *parts)


def rgba(hex_color: str, alpha: float = 1.0) -> tuple[float, float, float, float]:
    value = hex_color.lstrip("#")
    return (
        int(value[0:2], 16) / 255.0,
        int(value[2:4], 16) / 255.0,
        int(value[4:6], 16) / 255.0,
        alpha,
    )


BG = rgba("#08271f")
BG_DARK = rgba("#061d17")
BG_DEEP = rgba("#041712")
PANEL = rgba("#0d3429")
PANEL_ALT = rgba("#123e31")
TEXT = rgba("#f5f1e7")
MUTED = rgba("#a9c0b4")
SUBTLE = rgba("#739486")
GOLD = rgba("#e9bd62")
HINT = rgba("#f2c85e")
LEGAL = rgba("#7fd6a4")
CARD = rgba("#fffdf7")
CARD_EDGE = rgba("#d9d3c4")
RED = rgba("#bc2f3b")
BLACK = rgba("#20262b")
CARD_BACK = rgba("#173b72")
CARD_BACK_INNER = rgba("#102f60")
CARD_BACK_EDGE = rgba("#6e91c8")
CARD_BACK_LINE = rgba("#5c80b8")
SHADOW = rgba("#031711")
HINT_BG = rgba("#4a3d1c")
WIN_BG = rgba("#f6f1e4")
WIN_TEXT = rgba("#2a2419")
WIN_MUTED = rgba("#6e6250")


FONT_NAME = "SpiderCJK"
CARD_FONT_NAME = "SpiderCards"
_registered = False


def register_fonts() -> None:
    global _registered
    if _registered:
        return
    from kivy.core.text import LabelBase
    import kivy

    cjk = asset_path("fonts", "NotoSansCJKsc-Regular.otf")
    if cjk.exists():
        LabelBase.register(name=FONT_NAME, fn_regular=str(cjk))
    else:
        LabelBase.register(
            name=FONT_NAME,
            fn_regular=str(Path(kivy.__file__).parent / "data" / "fonts" / "Roboto-Regular.ttf"),
        )
    cards = asset_path("fonts", "DejaVuSans.ttf")
    if not cards.exists():
        cards = Path(kivy.__file__).parent / "data" / "fonts" / "DejaVuSans.ttf"
    LabelBase.register(name=CARD_FONT_NAME, fn_regular=str(cards))
    _registered = True

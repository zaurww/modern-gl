"""While the desktop program lives (frozen since 2026-12-10): its «calm» theme and the web's
colours are one look (D275). Goes away with `desktop`; the web's colours stay in
web/layout.py."""

from __future__ import annotations

from modern_gl.desktop.theme.palette import SYSTEM_PAIR, THEMES, Palette
from modern_gl.web.layout import COLORS


def test_colors_follow_the_palette():
    """The browser shows the light theme of «as the system»: «calm»."""
    palette = Palette()
    for name, value in THEMES[SYSTEM_PAIR[0]][1].items():
        setattr(palette, name, value)
    assert {name: getattr(palette, name) for name in COLORS} == COLORS

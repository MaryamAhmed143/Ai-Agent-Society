"""ui_kit.py - small drawing helpers shared by the interface and the city view.

Text and translucent panels are cached, because re-creating them every frame
(60 times a second) would waste time.

API (used by interface.py and iso_view.py):
    make_font(size, bold)                      cached font
    text(surf, font, string, color, pos, anchor="topleft")
    glass(surf, rect, radius, alpha, fill, border)   translucent rounded panel
    pill(surf, string, center, font, fg, bg, alpha, border, dot)   small label
    bar(surf, x, y, w, h, fraction, color)     progress bar
    wrap(string, font, width) / fit(string, font, width)
    Button(rect, label, on_click, is_active)   label may be a string or a function
"""
import pygame

import config as cfg

_fonts = {}
_text_cache = {}
_panel_cache = {}


def make_font(size, bold=False):
    key = (size, bold)
    font = _fonts.get(key)
    if font is None:
        font = pygame.font.SysFont("segoeui,calibri,arial,dejavusans", size, bold=bold)
        _fonts[key] = font
    return font


def _render(string, font, color):
    key = (string, id(font), tuple(color))
    img = _text_cache.get(key)
    if img is None:
        if len(_text_cache) > 900:
            _text_cache.clear()
        img = font.render(string, True, color)
        _text_cache[key] = img
    return img


def text(surface, font, string, color, pos, anchor="topleft"):
    """Draw text at `pos`; `anchor` is any pygame Rect attribute name (e.g. 'center')."""
    img = _render(string, font, color)
    rect = img.get_rect()
    setattr(rect, anchor, (int(pos[0]), int(pos[1])))
    surface.blit(img, rect)
    return rect


def glass(surface, rect, radius=14, alpha=205, fill=cfg.C_PANEL, border=cfg.C_BORDER):
    """Translucent rounded 'glass' panel. `border` may be RGB or RGBA (or None)."""
    rect = pygame.Rect(rect)
    key = (rect.w, rect.h, radius, alpha, tuple(fill), tuple(border) if border else None)
    img = _panel_cache.get(key)
    if img is None:
        if len(_panel_cache) > 250:
            _panel_cache.clear()
        img = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(img, (*fill[:3], alpha), img.get_rect(), border_radius=radius)
        if border:
            b = tuple(border) if len(border) == 4 else (*border, 255)
            pygame.draw.rect(img, b, img.get_rect(), 1, border_radius=radius)
        _panel_cache[key] = img
    surface.blit(img, rect.topleft)


def pill(surface, string, center, font, fg=cfg.C_TEXT, bg=cfg.C_PANEL, alpha=215,
         border=None, dot=None, padx=8, pady=3):
    """Small rounded label centred on `center`; optional coloured dot at its left."""
    img = _render(string, font, fg)
    extra = 12 if dot else 0
    r = pygame.Rect(0, 0, img.get_width() + padx * 2 + extra, img.get_height() + pady * 2)
    r.center = (int(center[0]), int(center[1]))
    glass(surface, r, radius=r.h // 2, alpha=alpha, fill=bg, border=border)
    if dot:
        pygame.draw.circle(surface, dot, (r.x + padx + 3, r.centery), 3)
    surface.blit(img, (r.x + padx + extra, r.centery - img.get_height() // 2))
    return r


def bar(surface, x, y, w, h, fraction, color):
    fraction = max(0.0, min(1.0, fraction))
    pygame.draw.rect(surface, (8, 14, 28), (x, y, w, h), border_radius=h // 2)
    if fraction > 0:
        pygame.draw.rect(surface, color, (x, y, max(h, int(w * fraction)), h), border_radius=h // 2)


def wrap(string, font, width, first_indent=0):
    """Split text into lines that fit `width` pixels (first line may be indented)."""
    lines, cur, limit = [], "", width - first_indent
    for word in string.split():
        trial = (cur + " " + word).strip()
        if font.size(trial)[0] <= limit:
            cur = trial
        else:
            if cur:
                lines.append(cur)
                limit = width
            cur = word
    if cur:
        lines.append(cur)
    return lines or [""]


def fit(string, font, width):
    """Shorten text with '...' so it fits in `width` pixels."""
    if font.size(string)[0] <= width:
        return string
    while string and font.size(string + "...")[0] > width:
        string = string[:-1]
    return string + "..."


class Button:
    def __init__(self, rect, label, on_click, is_active=None):
        self.rect = pygame.Rect(rect)
        self._label = label                     # a string or a function returning one
        self.on_click = on_click
        self.is_active = is_active or (lambda: False)

    @property
    def label(self):
        return self._label() if callable(self._label) else self._label

    def draw(self, surface, font, mouse):
        hover = self.rect.collidepoint(mouse)
        on = self.is_active()
        fill = cfg.C_ACCENT if on else (cfg.C_PANEL_2 if hover else cfg.C_PANEL)
        border = cfg.C_ACCENT if (on or hover) else cfg.C_BORDER
        glass(surface, self.rect, radius=10, alpha=235, fill=fill, border=border)
        fg = (6, 16, 26) if on else cfg.C_TEXT
        text(surface, font, self.label, fg, self.rect.center, "center")

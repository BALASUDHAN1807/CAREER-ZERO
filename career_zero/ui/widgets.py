"""Buttons and simple interactive widgets."""
from typing import Callable, Optional

import pygame

from . import theme as T


class Button:
    def __init__(self, rect, label, on_click: Callable[[], None], color=T.CYAN, hotkey: Optional[int] = None,
                 size=18, sub: str = "", enabled=True, key_label: str = ""):
        self.rect = pygame.Rect(rect)
        self.label, self.on_click, self.color = label, on_click, color
        self.hotkey, self.size, self.sub, self.enabled = hotkey, size, sub, enabled
        self.key_label = key_label
        self.hover = 0.0
        self.hovered = False
        self.flash = 0.0

    def handle(self, event, audio=None) -> bool:
        if not self.enabled:
            return False
        if event.type == pygame.MOUSEMOTION:
            was = self.hovered
            self.hovered = self.rect.collidepoint(event.pos)
            if self.hovered and not was and audio:
                audio.play("hover")
        if (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.rect.collidepoint(event.pos)) or \
                (event.type == pygame.KEYDOWN and self.hotkey is not None and event.key == self.hotkey):
            self.flash = 1.0
            if audio:
                audio.play("click")
            self.on_click()
            return True
        return False

    def update(self, dt):
        target = 1.0 if self.hovered and self.enabled else 0.0
        self.hover += (target - self.hover) * min(1, dt * 12)
        self.flash = max(0.0, self.flash - dt * 4)

    def draw(self, surf):
        col = self.color if self.enabled else T.FAINT
        r = self.rect.inflate(int(self.hover * 6), int(self.hover * 2))
        fill = T.mix(T.PANEL, col, 0.10 + 0.18 * self.hover + 0.4 * self.flash)
        T.panel(surf, r, border=T.mix(T.FAINT, col, 0.4 + 0.6 * self.hover), fill=fill, corner=8,
                glow=col if self.hover > 0.5 else None)
        x = r.x + 16
        if self.key_label:
            kw = max(26, T.font(13, True).size(self.key_label)[0] + 10)
            kr = pygame.Rect(x, r.centery - 13, kw, 26)
            pygame.draw.rect(surf, T.mix(T.BG, col, 0.35), kr)
            pygame.draw.rect(surf, col, kr, 1)
            T.text(surf, self.key_label, kr.center, 13, col, bold=True, anchor="center")
            x = kr.right + 12
        tc = T.TEXT if self.enabled else T.DIM
        if self.sub:
            T.text(surf, self.label, (x, r.centery - 2), self.size, tc, bold=True, anchor="bottomleft")
            T.text(surf, self.sub, (x, r.centery + 3), 13, T.DIM, anchor="topleft")
        elif self.key_label:
            T.text(surf, self.label, (x, r.centery), self.size, tc, bold=True, anchor="midleft")
        else:
            T.text(surf, self.label, r.center, self.size, tc, bold=True, anchor="center")


class TextInput:
    def __init__(self, rect, max_len=16, placeholder="ENTER CALLSIGN"):
        self.rect = pygame.Rect(rect)
        self.value = ""
        self.max_len = max_len
        self.placeholder = placeholder
        self.t = 0.0

    def handle(self, event):
        # Letters come from TEXTINPUT (sent on desktop and in the browser); KEYDOWN only handles editing keys.
        if event.type == pygame.KEYDOWN and event.key == pygame.K_BACKSPACE:
            self.value = self.value[:-1]
        elif event.type == pygame.TEXTINPUT:
            for ch in event.text:
                if ch.isprintable() and len(self.value) < self.max_len:
                    self.value += ch.upper()

    def update(self, dt):
        self.t += dt

    def draw(self, surf):
        T.panel(surf, self.rect, border=T.CYAN, fill=T.PANEL_2, glow=T.CYAN)
        shown = self.value or self.placeholder
        col = T.TEXT if self.value else T.FAINT
        r = T.text(surf, shown, (self.rect.x + 20, self.rect.centery), 28, col, bold=True, anchor="midleft")
        if int(self.t * 2) % 2 == 0:
            x = r.right + 4 if self.value else self.rect.x + 20
            pygame.draw.rect(surf, T.CYAN, (x, self.rect.centery - 14, 12, 28))

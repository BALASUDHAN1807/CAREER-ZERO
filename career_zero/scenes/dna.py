"""Career DNA screen: radar of nine telemetry vectors, five DNA strands and play-style traits."""
import math

import pygame

from .. import config
from ..core import dna as dna_rules
from ..ui import theme as T
from ..ui.widgets import Button
from .base import Scene

STRAND_COLORS = {"TECH": T.ORANGE, "APTITUDE": T.CYAN, "HUMAN": T.GREEN, "PRESSURE": T.RED, "MEMORY": T.PURPLE}
CATEGORY_COLORS = {"STRENGTH": T.GREEN, "FOCUS": T.YELLOW, "VULNERABILITY": T.RED, "BEHAVIOR": T.CYAN}
RADAR = pygame.Rect(40, 100, 560, 540)
RIGHT = pygame.Rect(624, 100, 616, 540)


class DNAScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.profile = self.engine.dna()
        self.buttons = [Button((40, config.HEIGHT - 66, 200, 46), "BACK", self.back, T.DIM, pygame.K_ESCAPE,
                               key_label="ESC", size=15)]

    def back(self):
        from .map import MapScene
        self.app.switch(MapScene(self.app))

    def draw(self, surf):
        d, p = self.profile, self.engine.player
        T.text(surf, "CAREER DNA", (40, 30), 30, T.RED, bold=True)
        T.text(surf, f"{p['name']}  //  LVL {self.engine.level()[0]}  //  {d['attempts']} answers sequenced",
               (40, 70), 15, T.DIM)
        self.draw_radar(surf, d)
        self.draw_right(surf, d)
        if not d["ready"]:
            need = dna_rules.MIN_ATTEMPTS - d["attempts"]
            band = pygame.Rect(RADAR.x, RADAR.bottom - 64, RADAR.w, 48)
            T.panel(surf, band, border=T.YELLOW, alpha=240)
            T.text(surf, f"SEQUENCING... answer {need} more questions for a full profile",
                   band.center, 14, T.YELLOW, bold=True, anchor="center")
        super().draw(surf)

    def draw_radar(self, surf, d):
        T.panel(surf, RADAR, alpha=200)
        T.text(surf, "TELEMETRY VECTORS", (RADAR.x + 20, RADAR.y + 16), 13, T.DIM, bold=True)
        cx, cy, r = RADAR.centerx, RADAR.centery + 10, 185
        n = len(dna_rules.VECTORS)

        def pt(i, frac):
            a = -math.pi / 2 + 2 * math.pi * i / n
            return cx + r * frac * math.cos(a), cy + r * frac * math.sin(a)

        for ring in (0.25, 0.5, 0.75, 1.0):
            pygame.draw.polygon(surf, T.mix(T.BG, T.FAINT, 0.6 if ring < 1 else 1), [pt(i, ring) for i in range(n)], 1)
        for i in range(n):
            pygame.draw.line(surf, T.mix(T.BG, T.FAINT, 0.5), (cx, cy), pt(i, 1), 1)

        grow = min(1.0, self.t / 0.8)
        pts = [pt(i, d["vectors"][key] / 100 * grow) for i, (key, _) in enumerate(dna_rules.VECTORS)]
        fill = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        pygame.draw.polygon(fill, (229, 57, 53, 60), pts)
        surf.blit(fill, (0, 0))
        pygame.draw.polygon(surf, T.RED, pts, 2)
        for x, y in pts:
            pygame.draw.circle(surf, T.TEXT, (int(x), int(y)), 3)
        for i, (key, label) in enumerate(dna_rules.VECTORS):
            x, y = pt(i, 1.16)
            T.text(surf, label.upper(), (x, y - 7), 12, T.TEXT, bold=True, anchor="center")
            T.text(surf, str(d["vectors"][key]), (x, y + 9), 12, T.DIM, anchor="center")

    def draw_right(self, surf, d):
        T.panel(surf, RIGHT, border=T.mix(T.FAINT, STRAND_COLORS[d["top"]], 0.6), alpha=210)
        x, y = RIGHT.x + 24, RIGHT.y + 18
        T.text(surf, "ARCHETYPE", (x, y), 12, T.DIM, bold=True)
        T.glow_text(surf, d["archetype"], (x, y + 18), 30, STRAND_COLORS[d["top"]], anchor="topleft", strength=2)
        y += 62
        y += T.text_block(surf, d["narrative"], pygame.Rect(x, y, RIGHT.w - 48, 50), 14, T.DIM, max_lines=2) + 10

        T.text(surf, "DNA STRANDS", (x, y), 12, T.DIM, bold=True)
        y += 22
        for key, score in d["attributes"].items():
            col = STRAND_COLORS[key]
            T.text(surf, key, (x, y), 15, col, bold=True)
            blocks = score // 10
            for b in range(10):
                rect = pygame.Rect(x + 120 + b * 30, y + 1, 24, 14)
                pygame.draw.rect(surf, col if b < blocks else T.PANEL_2, rect)
                pygame.draw.rect(surf, T.mix(T.BG, col, 0.5), rect, 1)
            T.text(surf, f"{score:3d}", (RIGHT.right - 24, y), 15, T.TEXT, bold=True, anchor="topright")
            y += 28

        y += 10
        T.text(surf, "PLAY-STYLE TRAITS", (x, y), 12, T.DIM, bold=True)
        y += 22
        traits = d["traits"]
        if not traits:
            T.text(surf, "No traits detected yet. Keep playing.", (x, y), 14, T.FAINT)
        col_w = (RIGHT.w - 48 - 12) // 2
        for i, tr in enumerate(traits[:6]):
            cx = x + (i % 2) * (col_w + 12)
            cy = y + (i // 2) * 62
            c = CATEGORY_COLORS[tr["category"]]
            card = pygame.Rect(cx, cy, col_w, 54)
            T.panel(surf, card, border=c, fill=T.mix(T.PANEL, c, 0.08), corner=6)
            T.text(surf, f"[{tr['tag']}] {tr['title'].upper()}", (card.x + 10, card.y + 7), 12, c, bold=True)
            T.text_block(surf, tr["description"], pygame.Rect(card.x + 10, card.y + 25, card.w - 20, 28), 11, T.DIM,
                         line_gap=2, max_lines=2)

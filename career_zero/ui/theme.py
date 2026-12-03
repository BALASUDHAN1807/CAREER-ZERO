"""Cyberpunk look: colours, fonts, text wrapping and drawing helpers."""
from __future__ import annotations  # pygbag loads pygame.font lazily, so keep hints unevaluated
import math
import random
from functools import lru_cache
from typing import List, Optional, Tuple

import pygame

BG = (5, 8, 11)
PANEL = (10, 16, 21)
PANEL_2 = (14, 22, 29)
GRID = (18, 40, 52)
TEXT = (229, 231, 235)
DIM = (107, 114, 128)
FAINT = (55, 65, 81)
RED = (229, 57, 53)
CYAN = (56, 189, 248)
ORANGE = (255, 107, 53)
GREEN = (57, 217, 138)
PURPLE = (167, 139, 250)
YELLOW = (250, 204, 21)

MONO = ["consolas", "jetbrainsmono", "cascadiamono", "dejavusansmono", "menlo", "couriernew", "monospace"]
SANS = ["segoeui", "inter", "helveticaneue", "dejavusans", "arial"]


@lru_cache(maxsize=64)
def font(size: int, bold: bool = False, mono: bool = True) -> pygame.font.Font:
    names = ",".join(MONO if mono else SANS)
    try:
        f = pygame.font.SysFont(names, size, bold=bold)
    except Exception:
        f = pygame.font.Font(None, int(size * 1.3))
    return f


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    return tuple(int(lerp(a, b, t)) for a, b in zip(c1, c2))


def with_alpha(color, a):
    return (*color[:3], a)


@lru_cache(maxsize=2048)
def _render(text: str, size: int, bold: bool, mono: bool, color: Tuple[int, ...]) -> pygame.Surface:
    return font(size, bold, mono).render(text, True, color)


def text(surf, s: str, pos, size=18, color=TEXT, bold=False, mono=True, anchor="topleft", alpha=255) -> pygame.Rect:
    img = _render(str(s), size, bold, mono, tuple(color))
    if alpha < 255:
        img = img.copy()
        img.set_alpha(alpha)
    r = img.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
    surf.blit(img, r)
    return r


def glow_text(surf, s, pos, size=48, color=RED, bold=True, anchor="center", strength=3):
    for i in range(strength, 0, -1):
        img = _render(s, size, bold, True, tuple(color)).copy()
        img.set_alpha(40)
        r = img.get_rect(**{anchor: pos})
        for dx, dy in ((-i, 0), (i, 0), (0, -i), (0, i)):
            surf.blit(img, r.move(dx, dy))
    return text(surf, s, pos, size, mix(color, (255, 255, 255), 0.25), bold, anchor=anchor)


def wrap(s: str, size: int, width: int, mono: bool = True) -> List[str]:
    f = font(size, False, mono)
    lines: List[str] = []
    for para in s.split("\n"):
        if not para.strip():
            lines.append("")
            continue
        indent = len(para) - len(para.lstrip(" "))
        words = para.strip().split(" ")
        line = " " * indent
        for w in words:
            trial = (line + " " + w) if line.strip() else (line + w)
            if f.size(trial)[0] <= width:
                line = trial
            else:
                if line.strip():
                    lines.append(line)
                while f.size(w)[0] > width and len(w) > 1:     # hard-break very long tokens
                    cut = len(w)
                    while f.size(w[:cut])[0] > width:
                        cut -= 1
                    lines.append(w[:cut])
                    w = w[cut:]
                line = " " * indent + w
        lines.append(line)
    return lines


def text_block(surf, s, rect: pygame.Rect, size=18, color=TEXT, line_gap=6, mono=True, max_lines=None) -> int:
    lines = wrap(s, size, rect.width, mono)
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1][:-3] + "..."
    y = rect.y
    h = font(size, False, mono).get_height()
    for ln in lines:
        text(surf, ln, (rect.x, y), size, color, mono=mono)
        y += h + line_gap
    return y - rect.y


def block_height(s, width, size=18, line_gap=6, mono=True) -> int:
    return len(wrap(s, size, width, mono)) * (font(size, False, mono).get_height() + line_gap)


def panel(surf, rect, border=FAINT, fill=PANEL, alpha=235, corner=12, glow: Optional[tuple] = None):
    rect = pygame.Rect(rect)
    s = pygame.Surface(rect.size, pygame.SRCALPHA)
    s.fill(with_alpha(fill, alpha))
    surf.blit(s, rect)
    if glow:
        g = pygame.Surface((rect.w + 16, rect.h + 16), pygame.SRCALPHA)
        pygame.draw.rect(g, with_alpha(glow, 40), g.get_rect(), 8, border_radius=6)
        surf.blit(g, (rect.x - 8, rect.y - 8))
    pygame.draw.rect(surf, border, rect, 1)
    c = corner
    col = glow or border
    for (x, y, dx, dy) in ((rect.left, rect.top, 1, 1), (rect.right - 1, rect.top, -1, 1),
                           (rect.left, rect.bottom - 1, 1, -1), (rect.right - 1, rect.bottom - 1, -1, -1)):
        pygame.draw.line(surf, col, (x, y), (x + c * dx, y), 2)
        pygame.draw.line(surf, col, (x, y), (x, y + c * dy), 2)


def bar(surf, rect, pct, color, back=PANEL_2, label: Optional[str] = None, segments: int = 0):
    rect = pygame.Rect(rect)
    pygame.draw.rect(surf, back, rect)
    pct = max(0.0, min(1.0, pct))
    fill = rect.copy()
    fill.w = int(rect.w * pct)
    if fill.w:
        pygame.draw.rect(surf, color, fill)
        hi = fill.copy()
        hi.h = max(1, rect.h // 3)
        pygame.draw.rect(surf, mix(color, (255, 255, 255), 0.3), hi)
    if segments:
        for i in range(1, segments):
            x = rect.x + rect.w * i // segments
            pygame.draw.line(surf, BG, (x, rect.y), (x, rect.bottom - 1), 2)
    pygame.draw.rect(surf, FAINT, rect, 1)
    if label:
        text(surf, label, (rect.right + 8, rect.centery), 14, DIM, anchor="midleft")


def ring(surf, center, radius, pct, color, width=6):
    pygame.draw.circle(surf, PANEL_2, center, radius, width)
    if pct <= 0:
        return
    pts = []
    steps = max(2, int(60 * pct))
    for i in range(steps + 1):
        a = -math.pi / 2 + 2 * math.pi * pct * i / steps
        pts.append((center[0] + radius * math.cos(a), center[1] + radius * math.sin(a)))
    pygame.draw.lines(surf, color, False, pts, width)


class Background:
    """Scrolling perspective grid, drifting particles and CRT scanlines."""

    def __init__(self, size, accent=RED):
        self.w, self.h = size
        self.t = 0.0
        self.accent = accent
        self.dots = [[random.uniform(0, self.w), random.uniform(0, self.h), random.uniform(6, 30),
                      random.choice([CYAN, RED, PURPLE])] for _ in range(60)]
        self.scan = pygame.Surface(size, pygame.SRCALPHA)
        for y in range(0, self.h, 3):
            pygame.draw.line(self.scan, (0, 0, 0, 55), (0, y), (self.w, y))
        self.vignette = pygame.Surface(size, pygame.SRCALPHA)
        for i in range(40):
            a = int(110 * (1 - i / 40) ** 2)
            pygame.draw.rect(self.vignette, (0, 0, 0, a), (i * 4, i * 3, self.w - i * 8, self.h - i * 6), 4)

    def update(self, dt):
        self.t += dt
        for d in self.dots:
            d[1] -= d[2] * dt
            if d[1] < -4:
                d[0], d[1] = random.uniform(0, self.w), self.h + 4

    def draw(self, surf, danger: float = 0.0):
        surf.fill(mix(BG, (40, 6, 6), danger * 0.6))
        horizon = int(self.h * 0.42)
        grid = mix(GRID, (80, 20, 20), danger)
        off = (self.t * 40) % 40
        for i in range(16):
            y = horizon + ((i * 40 + off) ** 1.35) / 6
            if y > self.h:
                break
            pygame.draw.line(surf, grid, (0, y), (self.w, y), 1)
        for i in range(-20, 21):
            x0 = self.w / 2 + i * 30
            x1 = self.w / 2 + i * 260
            pygame.draw.line(surf, grid, (x0, horizon), (x1, self.h), 1)
        for x in range(0, self.w, 64):
            pygame.draw.line(surf, mix(BG, grid, 0.35), (x, 0), (x, horizon))
        for x, y, sp, c in self.dots:
            pygame.draw.circle(surf, mix(BG, c, 0.6), (int(x), int(y)), 1 if sp < 18 else 2)

    def overlay(self, surf):
        surf.blit(self.scan, (0, 0))
        surf.blit(self.vignette, (0, 0))


class Particles:
    def __init__(self):
        self.items = []

    def burst(self, pos, color, n=40, speed=260):
        for _ in range(n):
            a = random.uniform(0, math.tau)
            v = random.uniform(speed * 0.3, speed)
            self.items.append([pos[0], pos[1], math.cos(a) * v, math.sin(a) * v, random.uniform(0.4, 1.0), color])

    def update(self, dt):
        for p in self.items:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[3] += 300 * dt
            p[4] -= dt
        self.items = [p for p in self.items if p[4] > 0]

    def draw(self, surf):
        for x, y, _, _, life, c in self.items:
            pygame.draw.rect(surf, mix(BG, c, min(1, life * 1.5)), (int(x), int(y), 3, 3))


def glitch(surf, amount: float):
    """Horizontal slice displacement for wrong answers / overload."""
    if amount <= 0:
        return
    w, h = surf.get_size()
    for _ in range(int(6 * amount) + 1):
        y = random.randrange(0, h - 24)
        hh = random.randint(4, 24)
        dx = random.randint(-int(30 * amount), int(30 * amount))
        strip = surf.subsurface((0, y, w, hh)).copy()
        surf.blit(strip, (dx, y))
    tint = pygame.Surface((w, h), pygame.SRCALPHA)
    tint.fill((229, 57, 53, int(40 * amount)))
    surf.blit(tint, (0, 0))


def state_color(state: str):
    return {"CRITICAL": RED, "WEAK": ORANGE, "DEVELOPING": YELLOW, "STRONG": GREEN, "MASTERED": GREEN,
            "UNTESTED": DIM, "CALIBRATING": CYAN}.get(state, DIM)

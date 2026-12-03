"""Title screen."""
import math
import random

import pygame

from .. import config
from ..core.fetchers import sources_for
from ..core.progression import SKILLS
from ..ui import theme as T
from ..ui.widgets import Button
from .base import Scene


class TitleScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        cx = config.WIDTH // 2
        y = 420
        if self.engine.has_save:
            p = self.engine.player
            self.buttons.append(Button((cx - 170, y, 340, 56), "CONTINUE", self.cont, T.RED, pygame.K_RETURN,
                                       sub=f"{p['name']}  //  LVL {self.engine.level()[0]}", key_label="ENT"))
            y += 70
        self.buttons.append(Button((cx - 170, y, 340, 56), "NEW GAME", self.new, T.CYAN, pygame.K_n, key_label="N"))
        y += 70
        if not config.WEB:
            self.buttons.append(Button((cx - 170, y, 340, 56), "QUIT", app.quit, T.DIM, pygame.K_ESCAPE,
                                       key_label="ESC"))
        self.glitch_t = 0.0

    def cont(self):
        from .map import MapScene
        self.app.audio.play("start")
        self.app.switch(MapScene(self.app))

    def new(self):
        from .setup import SetupScene
        self.app.switch(SetupScene(self.app))

    def update(self, dt):
        super().update(dt)
        self.glitch_t -= dt
        if self.glitch_t < -random.uniform(1.5, 4):
            self.glitch_t = 0.15

    def draw(self, surf):
        cx = config.WIDTH // 2
        jitter = random.randint(-6, 6) if self.glitch_t > 0 else 0
        T.text(surf, "ADAPTIVE PLACEMENT SURVIVAL SIMULATOR", (cx, 150), 16, T.DIM, anchor="center")
        if self.glitch_t > 0:
            T.text(surf, "CAREER//ZERO", (cx + jitter + 4, 230), 92, T.CYAN, bold=True, anchor="center", alpha=160)
        T.glow_text(surf, "CAREER//ZERO", (cx + jitter, 230), 92, T.RED, strength=4)
        pulse = (math.sin(self.t * 3) + 1) / 2
        T.text(surf, "Survive the placement season. Land the offer.", (cx, 310), 20,
               T.mix(T.DIM, T.TEXT, pulse), anchor="center")

        counts = self.engine.db.count_by_skill()
        total = sum(counts.values())
        online = [s for s in ("opentdb", "quizapi", "gemini") if any(s in sources_for(k) for k in SKILLS)]
        status = f"QUESTION BANK: {total}  //  LIVE SOURCES: {', '.join(online) if online and config.ONLINE else 'offline'}"
        T.text(surf, status, (cx, config.HEIGHT - 40), 14, T.FAINT, anchor="center")
        super().draw(surf)

"""Scene base class."""
from typing import List

import pygame

from ..ui.widgets import Button


class Scene:
    accent = None

    def __init__(self, app):
        self.app = app
        self.buttons: List[Button] = []
        self.t = 0.0

    @property
    def engine(self):
        return self.app.engine

    def handle(self, event):
        for b in list(self.buttons):
            if b.handle(event, self.app.audio):
                return True
        return False

    def update(self, dt):
        self.t += dt
        for b in self.buttons:
            b.update(dt)

    def draw(self, surf):
        for b in self.buttons:
            b.draw(surf)

    def danger(self) -> float:
        return 0.0

    def refresh_hover(self):
        """Recompute hover state after buttons are rebuilt under a stationary mouse."""
        pos = pygame.mouse.get_pos()
        ev = pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0))
        for b in self.buttons:
            b.handle(ev)

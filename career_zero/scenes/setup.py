"""New game: callsign then target role."""
import pygame

from .. import config
from ..core.progression import ROLES, SKILL_LABELS
from ..ui import theme as T
from ..ui.widgets import Button, TextInput
from .base import Scene

ROLE_COLORS = {"SOFTWARE_DEVELOPER": T.ORANGE, "DATA_ANALYST": T.PURPLE, "PRODUCT_ANALYST": T.GREEN}


class SetupScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.step = 0
        self.input = TextInput((config.WIDTH // 2 - 260, 330, 520, 70))
        self._name_buttons()

    def _name_buttons(self):
        cx = config.WIDTH // 2
        self.buttons = [
            Button((cx - 150, 440, 300, 54), "CONFIRM", self.confirm_name, T.RED, pygame.K_RETURN, key_label="ENT"),
            Button((40, config.HEIGHT - 80, 160, 46), "BACK", self.back, T.DIM, pygame.K_ESCAPE, key_label="ESC", size=16),
        ]

    def back(self):
        from .title import TitleScene
        if self.step == 1:
            self.step = 0
            self._name_buttons()
        else:
            self.app.switch(TitleScene(self.app))

    def confirm_name(self):
        self.step = 1
        self.buttons = []
        w, gap = 360, 30
        x0 = (config.WIDTH - (3 * w + 2 * gap)) // 2
        for i, (key, role) in enumerate(ROLES.items()):
            self.buttons.append(Button((x0 + i * (w + gap), 520, w, 54), "SELECT", lambda k=key: self.pick(k),
                                       ROLE_COLORS[key], pygame.K_1 + i, key_label=str(i + 1)))
        self.buttons.append(Button((40, config.HEIGHT - 80, 160, 46), "BACK", self.back, T.DIM, pygame.K_ESCAPE,
                                   key_label="ESC", size=16))
        self.refresh_hover()

    def pick(self, role):
        from .map import MapScene
        self.engine.new_game(self.input.value or "CANDIDATE", role)
        self.app.audio.play("start")
        self.app.switch(MapScene(self.app, intro=True))

    def handle(self, event):
        if self.step == 0:
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.confirm_name()
                return True
            self.input.handle(event)
        return super().handle(event)

    def update(self, dt):
        super().update(dt)
        self.input.update(dt)

    def draw(self, surf):
        cx = config.WIDTH // 2
        if self.step == 0:
            T.text(surf, "STEP 1 / 2", (cx, 170), 14, T.DIM, anchor="center")
            T.glow_text(surf, "IDENTIFY YOURSELF", (cx, 230), 44, T.CYAN, strength=2)
            T.text(surf, "Your callsign appears on the HUD and the final offer letter.", (cx, 285), 17, T.DIM,
                   anchor="center")
            self.input.draw(surf)
            if self.engine.has_save:
                T.text(surf, "Warning: starting a new game erases your current progress.", (cx, 520), 15, T.RED,
                       anchor="center")
        else:
            T.text(surf, "STEP 2 / 2", (cx, 90), 14, T.DIM, anchor="center")
            T.glow_text(surf, "CHOOSE YOUR TARGET ROLE", (cx, 140), 40, T.RED, strength=2)
            T.text(surf, "Your role decides which skills count most toward career readiness.", (cx, 190), 17,
                   T.DIM, anchor="center")
            for i, (key, role) in enumerate(ROLES.items()):
                b = self.buttons[i]
                col = ROLE_COLORS[key]
                card = pygame.Rect(b.rect.x, 230, b.rect.w, 280)
                T.panel(surf, card, border=T.mix(T.FAINT, col, 0.5 + 0.5 * b.hover), glow=col if b.hover > 0.5 else None)
                T.text(surf, role["label"].upper(), (card.x + 20, card.y + 20), 22, col, bold=True)
                T.text_block(surf, role["blurb"], pygame.Rect(card.x + 20, card.y + 58, card.w - 40, 60), 15, T.DIM)
                y = card.y + 120
                for skill, w in sorted(role["weights"].items(), key=lambda kv: -kv[1])[:5]:
                    T.text(surf, SKILL_LABELS[skill], (card.x + 20, y), 14, T.TEXT)
                    T.bar(surf, (card.x + 170, y + 3, card.w - 240, 10), w / 0.32, col)
                    T.text(surf, f"{int(w * 100)}%", (card.right - 20, y), 14, T.DIM, anchor="topright")
                    y += 28
        super().draw(surf)

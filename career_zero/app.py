"""Main loop, scene switching and global overlays."""
import asyncio
import sys

import pygame

from . import config, webstore
from .core.db import Database
from .core.engine import GameEngine
from .core.fetchers import FetchManager
from .ui import theme as T
from .ui.audio import Audio


class App:
    def __init__(self, db_path=None, headless=False):
        pygame.init()
        pygame.display.set_caption("CAREER//ZERO")
        flags = pygame.SCALED | pygame.RESIZABLE if not (headless or config.WEB) else 0
        self.screen = pygame.display.set_mode((config.WIDTH, config.HEIGHT), flags)
        self.clock = pygame.time.Clock()
        self.audio = Audio(config.SOUND and not headless)
        self.db_file = db_path or config.db_path()
        webstore.restore(self.db_file)
        self.db = Database(self.db_file)
        fetcher = FetchManager(self.db.get, self.db.set) if config.ONLINE else None
        self.engine = GameEngine(self.db, fetcher)
        self.bg = T.Background((config.WIDTH, config.HEIGHT))
        self.toasts = []
        self._warned = set()
        self.running = True
        self.fade = 1.0
        from .scenes.title import TitleScene
        self.scene = TitleScene(self)
        self._next = None
        # Top up thin skill pools in the background as soon as the game starts.
        self.engine.request_refill(["aptitude", "cs_fundamentals", "sql", "communication", "interview"])

    def switch(self, scene):
        self._next = scene

    def quit(self):
        self.running = False

    def toast(self, msg, color=T.CYAN):
        self.toasts.append([msg, color, 4.0])
        self.toasts = self.toasts[-4:]

    def step(self, dt, events):
        for event in events:
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
                pygame.display.toggle_fullscreen()
            else:
                self.scene.handle(event)
        for msg in self.engine.absorb_fetched():
            if msg.startswith("+0 ") or ": +" in msg:
                continue
            if not msg.startswith("+"):                 # source errors: show each source once per session
                source = msg.split(":")[0]
                if source in self._warned:
                    continue
                self._warned.add(source)
            self.toast(msg, T.PURPLE if msg.startswith("+") else T.DIM)
        self.scene.update(dt)
        self.bg.update(dt)
        for t in self.toasts:
            t[2] -= dt
        self.toasts = [t for t in self.toasts if t[2] > 0]
        if self._next:
            self.scene, self._next = self._next, None
            self.fade = 1.0
            webstore.persist(self.db_file)       # web build: keep progress across reloads
        self.fade = max(0.0, self.fade - dt * 4)

    def render(self):
        self.bg.draw(self.screen, self.scene.danger())
        self.scene.draw(self.screen)
        self.draw_toasts()
        self.bg.overlay(self.screen)
        if self.fade > 0:
            veil = pygame.Surface(self.screen.get_size(), pygame.SRCALPHA)
            veil.fill((0, 0, 0, int(255 * self.fade)))
            self.screen.blit(veil, (0, 0))

    def draw_toasts(self):
        y = 8
        for msg, color, life in self.toasts:
            a = min(1.0, life)
            img = T.font(13).render(msg, True, color)
            r = img.get_rect(midtop=(config.WIDTH // 2, y))
            bg = pygame.Surface((r.w + 20, r.h + 10), pygame.SRCALPHA)
            bg.fill((5, 8, 11, int(220 * a)))
            self.screen.blit(bg, (r.x - 10, r.y - 5))
            pygame.draw.rect(self.screen, T.mix(T.BG, color, 0.6 * a), (r.x - 10, r.y - 5, r.w + 20, r.h + 10), 1)
            img.set_alpha(int(255 * a))
            self.screen.blit(img, r)
            y += r.h + 14

    async def run(self):
        # async so the same loop works on desktop and in the browser (pygbag needs a yield every frame)
        while self.running:
            dt = min(self.clock.tick(config.FPS) / 1000.0, 0.05)
            self.step(dt, pygame.event.get())
            self.render()
            pygame.display.flip()
            await asyncio.sleep(0)
        self.db.close()
        if not config.WEB:
            pygame.quit()


async def main_async():
    await App().run()


def main():
    asyncio.run(main_async())
    sys.exit(0)

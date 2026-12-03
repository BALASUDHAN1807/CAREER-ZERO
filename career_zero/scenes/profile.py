"""Survival profile: every skill, the question bank and live-source status."""
import pygame

from .. import config
from ..core import campaign
from ..core.fetchers import sources_for
from ..core.progression import ROLES, SKILLS, SKILL_LABELS, level_title
from ..ui import theme as T
from ..ui.widgets import Button
from .base import Scene


class ProfileScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.buttons = [Button((40, config.HEIGHT - 76, 220, 50), "BACK", self.back, T.DIM, pygame.K_ESCAPE,
                               key_label="ESC", size=15)]

    def back(self):
        from .map import MapScene
        self.app.switch(MapScene(self.app))

    def draw(self, surf):
        e, p = self.engine, self.engine.player
        lvl, to_next, pct = e.level()
        T.text(surf, "SURVIVAL PROFILE", (40, 30), 30, T.CYAN, bold=True)
        T.text(surf, f"{p['name']}  //  {ROLES[p['role']]['label'].upper()}  //  LVL {lvl} {level_title(lvl).upper()}",
               (40, 72), 16, T.TEXT)

        left = pygame.Rect(40, 110, 740, 520)
        T.panel(surf, left)
        T.text(surf, "SKILL MATRIX", (left.x + 20, left.y + 16), 13, T.DIM, bold=True)
        weights = ROLES[p["role"]]["weights"]
        counts = e.db.count_by_skill()
        y = left.y + 48
        for s in SKILLS:
            m = e.mastery(s)
            st = e.state(s)
            c = T.state_color(st)
            hist = e.db.skill_history(s, 500)
            acc = (sum(h["correct"] for h in hist) / len(hist) * 100) if hist else 0
            T.text(surf, SKILL_LABELS[s], (left.x + 20, y), 16, T.TEXT, bold=True)
            if weights.get(s):
                T.text(surf, f"role weight {int(weights[s] * 100)}%", (left.x + 20, y + 20), 11, T.FAINT)
            T.bar(surf, (left.x + 200, y + 6, 330, 12), m / 100, c)
            T.text(surf, f"{m:.0f}%", (left.x + 545, y + 2), 15, c, bold=True)
            T.text(surf, st, (left.right - 20, y + 4), 12, c, bold=True, anchor="topright")
            T.text(surf, f"{len(hist)} answered  //  {acc:.0f}% accuracy  //  {counts.get(s, 0)} in bank",
                   (left.x + 200, y + 24), 11, T.DIM)
            y += 52

        right = pygame.Rect(810, 110, 430, 250)
        T.panel(surf, right)
        T.text(surf, "CAMPAIGN", (right.x + 20, right.y + 16), 13, T.DIM, bold=True)
        rows = [("Career readiness", f"{e.readiness():.0f}%"), ("Total XP", str(p["xp"])),
                ("Questions answered", str(p["answers"])), ("Runs played", str(p["missions_played"])),
                ("Best streak", f"x{p['best_streak']}"),
                ("Bosses defeated", f"{campaign.bosses_defeated(p['campaign'])}/{len(campaign.DISTRICTS)}"),
                ("Interview best", f"{p['final']['best_score']}/100" + ("  OFFER" if p["final"]["offer"] else ""))]
        yy = right.y + 46
        for k, v in rows:
            T.text(surf, k, (right.x + 20, yy), 14, T.DIM)
            T.text(surf, v, (right.right - 20, yy), 14, T.TEXT, bold=True, anchor="topright")
            yy += 27

        bank = pygame.Rect(810, 376, 430, 254)
        T.panel(surf, bank, border=T.PURPLE)
        T.text(surf, "QUESTION BANK // LIVE SOURCES", (bank.x + 20, bank.y + 16), 13, T.PURPLE, bold=True)
        src = e.db.count_by_source()
        all_sources = {s for k in SKILLS for s in sources_for(k)}
        yy = bank.y + 46
        for key, name in (("seed", "Core bank (offline)"), ("opentdb", "Open Trivia DB"),
                          ("quizapi", "QuizAPI.io"), ("gemini", "Gemini AI")):
            if key == "seed":
                status, c = "built-in", T.GREEN
            elif not config.ONLINE:
                status, c = "offline mode", T.FAINT
            elif key in all_sources:
                status, c = "active", T.GREEN
            else:
                status, c = "add key in .env", T.FAINT
            T.text(surf, name, (bank.x + 20, yy), 14, T.TEXT)
            T.text(surf, f"{src.get(key, 0)}", (bank.x + 260, yy), 14, T.TEXT, bold=True, anchor="topright")
            T.text(surf, status, (bank.right - 20, yy), 12, c, anchor="topright")
            yy += 27
        log = e.fetcher.log[-4:] if e.fetcher else []
        T.text(surf, "RECENT SYNC", (bank.x + 20, yy + 6), 11, T.FAINT, bold=True)
        yy += 24
        for line in log or ["nothing yet: press SYNC on the map"]:
            T.text(surf, line[:52], (bank.x + 20, yy), 11, T.DIM)
            yy += 17
        super().draw(surf)

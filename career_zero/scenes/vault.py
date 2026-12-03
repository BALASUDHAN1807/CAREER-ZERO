"""Memory Vault screen: retention, schedule and the recall drill."""
import pygame

from .. import config
from ..core import memory
from ..core.progression import SKILL_LABELS
from ..ui import theme as T
from ..ui.widgets import Button
from .base import Scene

LEVEL_COLORS = {"FRESH": T.GREEN, "DECAYING": T.YELLOW, "CRITICAL": T.RED}


def _until(seconds: float) -> str:
    if seconds <= 0:
        return "DUE NOW"
    if seconds < 3600:
        return f"in {int(seconds // 60) + 1}m"
    if seconds < 86400:
        return f"in {int(seconds // 3600)}h"
    return f"in {int(seconds // 86400)}d"


class VaultScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        e = self.engine
        self.summary = e.vault_summary()
        self.items = e.vault_items()
        due = self.summary["due"]
        self.buttons = [
            Button((40, config.HEIGHT - 66, 200, 46), "BACK", self.back, T.DIM, pygame.K_ESCAPE, key_label="ESC", size=15),
            Button((config.WIDTH - 420, config.HEIGHT - 72, 380, 56), "START RECALL DRILL", self.start, T.CYAN,
                   pygame.K_RETURN, key_label="ENT", enabled=due > 0,
                   sub=f"{min(8, due)} fading concepts" if due else "Nothing due. Come back later."),
        ]
        self.questions = {}
        for it in self.items[:9]:
            q = e.db.get_question(it["question_id"])
            if q:
                self.questions[it["question_id"]] = q

    def back(self):
        from .map import MapScene
        self.app.switch(MapScene(self.app))

    def start(self):
        from .run import RunScene
        self.app.switch(RunScene(self.app, "recall", "vault"))

    def draw(self, surf):
        s, now = self.summary, self.engine.now()
        T.text(surf, "MEMORY VAULT", (40, 30), 30, T.CYAN, bold=True)
        T.text(surf, "Every concept you answer is stored here, and it fades unless you recall it on schedule.",
               (40, 70), 15, T.DIM)

        stats = [("CONCEPTS", str(s["total"]), T.TEXT), ("DUE FOR RECALL", str(s["due"]), T.ORANGE if s["due"] else T.GREEN),
                 ("AVG RETENTION", f"{s['retention']:.0f}%", T.state_color("STRONG") if s["retention"] >= 75 else T.YELLOW),
                 ("CRITICAL", str(s["levels"]["CRITICAL"]), T.RED)]
        for i, (k, v, c) in enumerate(stats):
            r = pygame.Rect(40 + i * 160, 104, 148, 76)
            T.panel(surf, r)
            T.text(surf, k, (r.x + 12, r.y + 10), 11, T.DIM, bold=True)
            T.text(surf, v, (r.x + 12, r.y + 30), 28, c, bold=True)

        sched = pygame.Rect(40, 196, 628, 150)
        T.panel(surf, sched)
        T.text(surf, "RECALL SCHEDULE", (sched.x + 16, sched.y + 12), 12, T.DIM, bold=True)
        w = (sched.w - 32 - 4 * 10) // 5
        biggest = max(1, max(s["stages"]))
        for k, name in enumerate(memory.STAGES):
            col = T.mix(T.CYAN, T.GREEN, k / 4)
            x = sched.x + 16 + k * (w + 10)
            h = int(70 * s["stages"][k] / biggest)
            pygame.draw.rect(surf, T.PANEL_2, (x, sched.y + 40, w, 70))
            pygame.draw.rect(surf, col, (x, sched.y + 110 - h, w, h))
            T.text(surf, str(s["stages"][k]), (x + w // 2, max(sched.y + 52, sched.y + 96 - h)), 14,
                   T.BG if h > 40 else T.TEXT, bold=True, anchor="center")
            T.text(surf, name, (x + w // 2, sched.y + 126), 10, col, bold=True, anchor="center")

        sk = pygame.Rect(40, 362, 628, 260)
        T.panel(surf, sk)
        T.text(surf, "RETENTION BY SKILL", (sk.x + 16, sk.y + 12), 12, T.DIM, bold=True)
        y = sk.y + 40
        if not s["skills"]:
            T.text(surf, "Empty. Play a mission to start filling your vault.", (sk.x + 16, y), 14, T.FAINT)
        for skill, r in sorted(s["skills"].items(), key=lambda kv: kv[1])[:8]:
            lv = memory.decay_level(r)
            T.text(surf, SKILL_LABELS.get(skill, skill), (sk.x + 16, y), 14, T.TEXT)
            T.bar(surf, (sk.x + 190, y + 3, 330, 10), r / 100, LEVEL_COLORS[lv])
            T.text(surf, f"{r:.0f}% {lv}", (sk.right - 16, y), 12, LEVEL_COLORS[lv], anchor="topright")
            y += 26

        lst = pygame.Rect(690, 104, 550, 518)
        T.panel(surf, lst, border=T.mix(T.FAINT, T.CYAN, 0.4))
        T.text(surf, "MOST FADED CONCEPTS", (lst.x + 16, lst.y + 12), 12, T.DIM, bold=True)
        y = lst.y + 40
        for it in self.items[:9]:
            q = self.questions.get(it["question_id"])
            if not q:
                continue
            col = LEVEL_COLORS[it["level"]]
            title = (q.get("title") or "").upper()[:34] or SKILL_LABELS.get(q["skill"], q["skill"]).upper()
            T.text(surf, title, (lst.x + 16, y), 13, T.TEXT, bold=True)
            T.text(surf, _until(it["next_due"] - now), (lst.right - 16, y), 12, T.ORANGE if it["due"] else T.DIM,
                   bold=it["due"], anchor="topright")
            T.text(surf, q["question"].replace("\n", " ")[:62], (lst.x + 16, y + 18), 11, T.FAINT)
            T.bar(surf, (lst.x + 16, y + 36, 300, 6), it["retention"] / 100, col)
            T.text(surf, f"{it['retention']:.0f}%  {it['stage_name']}", (lst.x + 326, y + 31), 11, col)
            y += 52
        super().draw(surf)

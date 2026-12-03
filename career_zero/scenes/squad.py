"""Squad HQ: squadmates, the shared team goal, achievements and the squad raid."""
import math

import pygame

from .. import config
from ..core import squad as S
from ..ui import theme as T
from ..ui.widgets import Button
from .base import Scene

PLAYER_COLOR = T.ORANGE


class SquadScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        e = self.engine
        unlocked = e.raid_unlocked()
        wins = e.squad["raid"]["wins"]
        self.buttons = [
            Button((40, config.HEIGHT - 66, 200, 46), "BACK", self.back, T.DIM, pygame.K_ESCAPE, key_label="ESC", size=15),
            Button((config.WIDTH - 420, config.HEIGHT - 72, 380, 56), f"RAID {S.RAID_BOSS}", self.raid, T.RED,
                   pygame.K_RETURN, key_label="ENT", enabled=unlocked,
                   sub=(f"Rematch: {wins} win{'s' * (wins != 1)}" if wins else f"{len(S.MEMBERS) + 1} phases, {S.RAID_HP} HP")
                   if unlocked else "Defeat any district boss to unlock"),
        ]

    def back(self):
        from .map import MapScene
        self.app.switch(MapScene(self.app))

    def raid(self):
        from .run import RunScene
        self.app.switch(RunScene(self.app, "raid", "raid"))

    def draw(self, surf):
        sq, p = self.engine.squad, self.engine.player
        lvl = S.level(sq)
        T.text(surf, f"SQUAD // {sq['name']}", (40, 30), 30, T.GREEN, bold=True)
        T.text(surf, f"SQUAD LVL {lvl}  //  {sq['xp']} SQUAD XP  //  {sq['goals_done']} team goals completed",
               (40, 70), 15, T.DIM)
        T.text(surf, "AI squadmates: they clear missions while you play and back you up in raids.",
               (config.WIDTH - 40, 40), 12, T.FAINT, anchor="topright")

        # ---- team goal ----
        goal = pygame.Rect(40, 104, 1200, 116)
        T.panel(surf, goal, border=T.mix(T.FAINT, T.GREEN, 0.5))
        total, target = S.goal_total(sq), sq["goal_target"]
        T.text(surf, f"TEAM GOAL: CLEAR {target} MISSIONS AS A SQUAD", (goal.x + 20, goal.y + 14), 14, T.TEXT, bold=True)
        T.text(surf, f"{total}/{target}   reward +{S.GOAL_BONUS} XP", (goal.right - 20, goal.y + 14), 14, T.GREEN,
               bold=True, anchor="topright")
        bar = pygame.Rect(goal.x + 20, goal.y + 42, goal.w - 40, 22)
        pygame.draw.rect(surf, T.PANEL_2, bar)
        x = bar.x
        who = [("player", p["name"], PLAYER_COLOR)] + [(m["id"], m["callsign"], m["color"]) for m in S.MEMBERS]
        for key, _, col in who:
            w = int(bar.w * sq["progress"][key] / target)
            if w:
                pygame.draw.rect(surf, col, (x, bar.y, w, bar.h))
                x += w
        pygame.draw.rect(surf, T.FAINT, bar, 1)
        lx = goal.x + 20
        for key, name, col in who:
            n = sq["progress"][key]
            pct = n / total * 100 if total else 0
            pygame.draw.rect(surf, col, (lx, goal.y + 80, 12, 12))
            r = T.text(surf, f"{name}  {n}  ({pct:.0f}%)", (lx + 18, goal.y + 78), 13, T.TEXT)
            lx = r.right + 40

        # ---- members ----
        cards = [("player", p["name"], "You", "Team lead", PLAYER_COLOR)] + \
                [(m["id"], m["callsign"], m["specialty"], m["ability"], m["color"]) for m in S.MEMBERS]
        cw = (1200 - 3 * 16) // 4
        for i, (key, name, spec, ability, col) in enumerate(cards):
            r = pygame.Rect(40 + i * (cw + 16), 236, cw, 186)
            T.panel(surf, r, border=col, fill=T.mix(T.PANEL, col, 0.05))
            cx, cy = r.x + 34, r.y + 38
            pts = [(cx + 20 * math.cos(math.pi / 3 * k + math.pi / 6), cy + 20 * math.sin(math.pi / 3 * k + math.pi / 6))
                   for k in range(6)]
            pygame.draw.polygon(surf, T.mix(T.BG, col, 0.3), pts)
            pygame.draw.polygon(surf, col, pts, 2)
            T.text(surf, name[:1], (cx, cy), 18, col, bold=True, anchor="center")
            T.text(surf, name, (r.x + 64, r.y + 20), 18, col, bold=True)
            T.text(surf, spec.upper(), (r.x + 64, r.y + 44), 11, T.DIM)
            if key == "player":
                T.text(surf, f"Runs played: {p['missions_played']}", (r.x + 16, r.y + 76), 13, T.TEXT)
                T.text(surf, f"Level {self.engine.level()[0]}", (r.x + 16, r.y + 98), 13, T.TEXT)
                T.text(surf, "Leads the final raid phase", (r.x + 16, r.y + 146), 11, T.FAINT)
                continue
            st = sq["members"][key]
            ml = S.member_level(sq, key)
            T.text(surf, f"SYNC LVL {ml}", (r.x + 16, r.y + 72), 13, T.TEXT, bold=True)
            T.bar(surf, (r.x + 120, r.y + 76, r.w - 136, 8), ml / 5, col, segments=5)
            status_col = {"IN MISSION": T.YELLOW, "ONLINE": T.GREEN}.get(st["status"], T.DIM)
            T.text(surf, f"{st['status']}  //  {st['missions']} missions", (r.x + 16, r.y + 94), 12, status_col)
            T.text(surf, f"> {st['activity']}"[:34], (r.x + 16, r.y + 114), 11, T.FAINT)
            mem = S.MEMBER_BY_ID[key]
            T.text(surf, ability, (r.x + 16, r.y + 140), 11, col, bold=True)
            T.text_block(surf, mem["ability_desc"], pygame.Rect(r.x + 16, r.y + 156, r.w - 32, 30), 10, T.DIM,
                         line_gap=1, max_lines=2)

        # ---- achievements ----
        ach = pygame.Rect(40, 438, 590, 196)
        T.panel(surf, ach)
        T.text(surf, f"SQUAD ACHIEVEMENTS  {len(sq['achievements'])}/{len(S.ACHIEVEMENTS)}", (ach.x + 16, ach.y + 12),
               12, T.DIM, bold=True)
        y = ach.y + 38
        for key, (title, desc, xp) in S.ACHIEVEMENTS.items():
            got = key in sq["achievements"]
            c = T.YELLOW if got else T.FAINT
            T.text(surf, ("[x] " if got else "[ ] ") + title, (ach.x + 16, y), 13, c, bold=got)
            T.text(surf, desc[:50], (ach.x + 196, y + 1), 11, T.DIM if got else T.FAINT)
            T.text(surf, f"+{xp}", (ach.right - 16, y), 12, c, anchor="topright")
            y += 25

        # ---- raid + log ----
        raid = pygame.Rect(650, 438, 590, 120)
        T.panel(surf, raid, border=T.RED)
        T.text(surf, f"SQUAD RAID // {S.RAID_BOSS}", (raid.x + 16, raid.y + 12), 14, T.RED, bold=True)
        T.text(surf, f'"{S.RAID_LINE}"', (raid.x + 16, raid.y + 34), 12, T.DIM)
        for k, ph in enumerate(S.raid_plan(["role"])):
            m = S.MEMBER_BY_ID.get(ph["member"])
            col = m["color"] if m else PLAYER_COLOR
            T.text(surf, f"{k + 1}. {ph['name']}", (raid.x + 16 + (k % 2) * 290, raid.y + 58 + (k // 2) * 22), 12, col)
        log = sq["log"][-3:]
        y = raid.bottom + 10
        T.text(surf, "SQUAD LOG", (raid.x, y), 11, T.FAINT, bold=True)
        for entry in reversed(log or [{"text": "No activity yet. Clear a mission.", "kind": "info"}]):
            y += 16
            c = {"success": T.GREEN, "alert": T.RED}.get(entry["kind"], T.DIM)
            T.text(surf, entry["text"][:70], (raid.x, y), 11, c)
        super().draw(surf)

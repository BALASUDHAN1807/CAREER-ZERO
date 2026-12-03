"""Campaign map: the hub between runs."""
import math

import pygame

from .. import config
from ..core import campaign
from ..core.campaign import DISTRICTS, FINAL, DISTRICT_BY_ID
from ..core.fetchers import sources_for
from ..core.progression import ROLES, SKILL_LABELS, level_title
from ..ui import theme as T
from ..ui.widgets import Button
from .base import Scene

MAP = pygame.Rect(24, 84, 830, 610)
SIDE = pygame.Rect(878, 84, 378, 610)
NODES = DISTRICTS + [FINAL]


def node_pos(d):
    return int(MAP.x + d.pos[0] * MAP.w), int(MAP.y + d.pos[1] * MAP.h)


class MapScene(Scene):
    def __init__(self, app, intro=False, select=None):
        super().__init__(app)
        self.intro = intro
        self.selected = select or self.engine.recommended_district()
        self.hover_node = None
        self.build_buttons()
        due = self.engine.vault_summary()["due"]
        if due and not intro and not getattr(app, "decay_alerted", False):
            app.decay_alerted = True
            app.toast(f"MEMORY DECAY: {due} concepts are fading. Press V to open the vault.", T.ORANGE)

    # ---------------- actions ----------------
    def build_buttons(self):
        prog = self.engine.player["campaign"]
        d = DISTRICT_BY_ID[self.selected]
        bx, bw = SIDE.x + 20, SIDE.w - 40
        self.buttons = []
        if d.id == "final":
            unlocked = campaign.final_unlocked(prog)
            self.buttons.append(Button((bx, SIDE.bottom - 250, bw, 58), "ENTER INTERVIEW", self.start_final, T.RED,
                                       pygame.K_RETURN, enabled=unlocked, key_label="ENT",
                                       sub="10 questions // 3 rounds" if unlocked else
                                       f"Defeat {campaign.BOSSES_TO_UNLOCK_FINAL} district bosses to unlock"))
        else:
            self.buttons.append(Button((bx, SIDE.bottom - 320, bw, 58), "START MISSION", self.start_mission, d.color,
                                       pygame.K_RETURN, key_label="ENT",
                                       sub=f"{campaign.MISSION_LENGTH} questions // clear {campaign.MISSION_PASS} to pass"))
            unlocked = campaign.boss_unlocked(prog, d.id)
            beaten = prog[d.id]["boss_defeated"]
            self.buttons.append(Button((bx, SIDE.bottom - 252, bw, 58), f"FIGHT {d.boss}", self.start_boss, T.RED,
                                       pygame.K_b, enabled=unlocked, key_label="B", size=16,
                                       sub=("DEFEATED // rematch for XP" if beaten else "Boss battle // 8 questions")
                                       if unlocked else f"Clear {d.missions_for_boss} missions to unlock"))
        half = (bw - 20) // 3
        due = self.engine.vault_summary()["due"]
        row1, row2 = SIDE.bottom - 128, SIDE.bottom - 72
        self.buttons += [
            Button((bx, row1, half, 46), "DNA", self.dna, T.RED, pygame.K_d, key_label="D", size=14),
            Button((bx + half + 10, row1, half, 46), "SQUAD", self.squad, T.GREEN, pygame.K_q, key_label="Q", size=14),
            Button((bx + 2 * (half + 10), row1, half, 46), f"VAULT {due}" if due else "VAULT", self.vault,
                   T.ORANGE if due else T.CYAN, pygame.K_v, key_label="V", size=14),
            Button((bx, row2, half, 46), "PROFILE", self.profile, T.CYAN, pygame.K_p, key_label="P", size=14),
            Button((bx + half + 10, row2, half, 46), "SYNC", self.sync, T.PURPLE, pygame.K_s, key_label="S", size=14),
            Button((bx + 2 * (half + 10), row2, half, 46), "MENU", self.menu, T.DIM, pygame.K_ESCAPE,
                   key_label="ESC", size=14),
        ]
        self.refresh_hover()

    def start_mission(self):
        from .run import RunScene
        self.app.switch(RunScene(self.app, "mission", self.selected))

    def start_boss(self):
        from .run import RunScene
        self.app.switch(RunScene(self.app, "boss", self.selected))

    def start_final(self):
        from .run import RunScene
        self.app.switch(RunScene(self.app, "final", "final"))

    def dna(self):
        from .dna import DNAScene
        self.app.switch(DNAScene(self.app))

    def squad(self):
        from .squad import SquadScene
        self.app.switch(SquadScene(self.app))

    def vault(self):
        from .vault import VaultScene
        self.app.switch(VaultScene(self.app))

    def profile(self):
        from .profile import ProfileScene
        self.app.switch(ProfileScene(self.app))

    def sync(self):
        n = self.engine.sync_all()
        if config.WEB:
            self.app.toast("Live API questions are in the desktop version. The web build uses the built-in bank.", T.YELLOW)
        elif not config.ONLINE:
            self.app.toast("Offline mode is on (CAREER_ZERO_OFFLINE=1)", T.YELLOW)
        elif n:
            self.app.toast(f"Syncing {n} skill pools from live sources...", T.PURPLE)
        elif self.engine.fetcher and self.engine.fetcher.busy:
            self.app.toast("Sync already running...", T.PURPLE)
        else:
            self.app.toast("No live sources configured. See README to add API keys.", T.YELLOW)

    def menu(self):
        from .title import TitleScene
        self.app.switch(TitleScene(self.app))

    def select(self, did):
        if did != self.selected:
            self.selected = did
            self.app.audio.play("click")
            self.build_buttons()

    # ---------------- events ----------------
    def handle(self, event):
        if self.intro:
            if event.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                self.intro = False
                self.app.audio.play("click")
            return True
        if event.type == pygame.MOUSEMOTION:
            self.hover_node = self._node_at(event.pos)
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            n = self._node_at(event.pos)
            if n:
                self.select(n)
                return True
        if event.type == pygame.KEYDOWN and pygame.K_1 <= event.key <= pygame.K_6:
            self.select(NODES[event.key - pygame.K_1].id)
            return True
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_TAB):
            ids = [n.id for n in NODES]
            step = -1 if event.key == pygame.K_LEFT else 1
            self.select(ids[(ids.index(self.selected) + step) % len(ids)])
            return True
        return super().handle(event)

    def _node_at(self, pos):
        for d in NODES:
            x, y = node_pos(d)
            if math.hypot(pos[0] - x, pos[1] - y) < 46:
                return d.id
        return None

    # ---------------- drawing ----------------
    def draw(self, surf):
        e, p = self.engine, self.engine.player
        prog = p["campaign"]
        self.draw_topbar(surf)
        T.panel(surf, MAP, alpha=170)
        T.text(surf, "CAMPAIGN MAP", (MAP.x + 18, MAP.y + 14), 14, T.DIM, bold=True)
        T.text(surf, f"BOSSES DEFEATED {campaign.bosses_defeated(prog)}/{len(DISTRICTS)}", (MAP.right - 18, MAP.y + 14),
               14, T.DIM, anchor="topright")

        # links
        fx, fy = node_pos(FINAL)
        order = ["aptitude", "tech", "data", "human", "debug", "aptitude"]
        for a, b in zip(order, order[1:]):
            pygame.draw.line(surf, T.FAINT, node_pos(DISTRICT_BY_ID[a]), node_pos(DISTRICT_BY_ID[b]), 2)
        for d in DISTRICTS:
            beaten = prog[d.id]["boss_defeated"]
            col = T.mix(T.FAINT, T.RED, 0.8) if beaten else T.mix(T.BG, T.FAINT, 0.7)
            x, y = node_pos(d)
            self._dashed(surf, (x, y), (fx, fy), col, 1 + beaten)
            if beaten:  # data packet travelling toward the arena
                k = (self.t * 0.6 + d.pos[0]) % 1
                pygame.draw.circle(surf, T.RED, (int(T.lerp(x, fx, k)), int(T.lerp(y, fy, k))), 3)

        rec = e.recommended_district()
        for i, d in enumerate(NODES):
            self.draw_node(surf, d, i, d.id == self.selected, d.id == rec, prog)

        self.draw_side(surf)
        super().draw(surf)
        if self.intro:
            self.draw_intro(surf)

    def _dashed(self, surf, a, b, col, width):
        dist = math.hypot(b[0] - a[0], b[1] - a[1])
        n = int(dist / 14)
        for i in range(0, n, 2):
            p1 = (T.lerp(a[0], b[0], i / n), T.lerp(a[1], b[1], i / n))
            p2 = (T.lerp(a[0], b[0], (i + 1) / n), T.lerp(a[1], b[1], (i + 1) / n))
            pygame.draw.line(surf, col, p1, p2, width)

    def draw_node(self, surf, d, i, selected, recommended, prog):
        x, y = node_pos(d)
        final = d.id == "final"
        locked = final and not campaign.final_unlocked(prog)
        col = T.FAINT if locked else d.color
        r = 40 if final else 34
        pulse = (math.sin(self.t * 4 + i) + 1) / 2
        if selected:
            pygame.draw.circle(surf, T.mix(T.BG, col, 0.25), (x, y), r + 16 + int(pulse * 4))
        pts = [(x + (r + 4) * math.cos(math.pi / 3 * k + math.pi / 6), y + (r + 4) * math.sin(math.pi / 3 * k + math.pi / 6))
               for k in range(6)]
        pygame.draw.polygon(surf, T.mix(T.BG, col, 0.18), pts)
        pygame.draw.polygon(surf, col, pts, 3 if selected or d.id == self.hover_node else 1)
        label = "!" if final else str(i + 1)
        T.text(surf, "LOCK" if locked else label, (x, y), 15 if locked else 26, col, bold=True, anchor="center")
        T.text(surf, d.name, (x, y + r + 16), 15, T.TEXT if selected else T.DIM, bold=True, anchor="center")
        if not final:
            dp = prog[d.id]
            pips = d.missions_for_boss
            for k in range(pips):
                c = col if dp["missions_cleared"] > k else T.FAINT
                pygame.draw.rect(surf, c, (x - pips * 9 + k * 18, y + r + 32, 14, 5))
            if dp["boss_defeated"]:
                T.text(surf, "BOSS DOWN", (x, y - r - 18), 12, T.RED, bold=True, anchor="center")
        if recommended and not final:
            T.text(surf, "RECOMMENDED", (x, y - r - (34 if not final and prog[d.id]["boss_defeated"] else 18)),
                   12, T.mix(T.YELLOW, T.BG, 0.3 * pulse), bold=True, anchor="center")

    def draw_topbar(self, surf):
        e, p = self.engine, self.engine.player
        lvl, to_next, pct = e.level()
        T.text(surf, "CAREER//ZERO", (24, 26), 24, T.RED, bold=True)
        T.text(surf, f"{p['name']}  //  {ROLES[p['role']]['label'].upper()}", (230, 22), 16, T.TEXT, bold=True)
        T.text(surf, f"LVL {lvl}  {level_title(lvl).upper()}", (230, 46), 13, T.CYAN)
        T.bar(surf, (520, 36, 260, 10), pct / 100, T.CYAN)
        T.text(surf, f"{p['xp']} XP  ({to_next} to next)", (790, 30), 13, T.DIM)
        rd = e.readiness()
        T.text(surf, "CAREER READINESS", (SIDE.right - 80, 22), 12, T.DIM, anchor="topright")
        col = T.GREEN if rd >= 75 else T.YELLOW if rd >= 55 else T.RED
        T.text(surf, f"{rd:.0f}%", (SIDE.right - 80, 38), 26, col, bold=True, anchor="topright")
        T.ring(surf, (SIDE.right - 30, 42), 22, rd / 100, col, 5)

    def draw_side(self, surf):
        e = self.engine
        d = DISTRICT_BY_ID[self.selected]
        T.panel(surf, SIDE, border=T.mix(T.FAINT, d.color, 0.5), glow=d.color, alpha=220)
        x, y = SIDE.x + 20, SIDE.y + 18
        T.text(surf, f"DISTRICT {NODES.index(d) + 1:02d}" if d.id != "final" else "FINAL STAGE", (x, y), 12, T.DIM)
        T.text(surf, d.name, (x, y + 18), 26, d.color, bold=True)
        y += 56
        y += T.text_block(surf, d.tagline, pygame.Rect(x, y, SIDE.w - 40, 40), 13, T.DIM, max_lines=2) + 6
        T.text(surf, "BOSS", (x, y), 11, T.DIM)
        T.text(surf, d.boss, (x + 46, y - 2), 15, T.RED, bold=True)
        T.text(surf, f'"{d.boss_line}"'[:44], (x, y + 20), 12, T.FAINT)
        y += 48
        skills = d.skills if d.id != "final" else ("dsa", "sql", "communication", "interview")
        T.text(surf, "SKILL MASTERY", (x, y), 12, T.DIM)
        y += 18
        counts = e.db.count_by_skill()
        for s in skills:
            m = e.mastery(s)
            st = e.state(s)
            col = T.state_color(st)
            T.text(surf, SKILL_LABELS[s], (x, y), 14, T.TEXT)
            T.text(surf, f"{m:.0f}% {st}" if st != "UNTESTED" else st, (SIDE.right - 20, y), 12, col, anchor="topright")
            T.bar(surf, (x, y + 18, SIDE.w - 40, 6), m / 100, col)
            live = "+live" if sources_for(s) and config.ONLINE else ""
            T.text(surf, f"{counts.get(s, 0)} q {live}", (x + 150, y + 1), 11, T.FAINT)
            y += 30
        if d.id == "final":
            info = e.player["final"]
            T.text(surf, f"Attempts: {info['attempts']}   Best score: {info['best_score']}", (x, y + 4), 14, T.DIM)
            if info["offer"]:
                T.text(surf, "OFFER SECURED", (x, y + 26), 16, T.GREEN, bold=True)

    def draw_intro(self, surf):
        shade = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 200))
        surf.blit(shade, (0, 0))
        box = pygame.Rect(0, 0, 760, 400)
        box.center = (config.WIDTH // 2, config.HEIGHT // 2)
        T.panel(surf, box, border=T.RED, glow=T.RED)
        p = self.engine.player
        T.text(surf, "INCOMING TRANSMISSION", (box.x + 30, box.y + 26), 13, T.RED, bold=True)
        T.text(surf, f"Welcome, {p['name']}.", (box.x + 30, box.y + 54), 28, T.TEXT, bold=True)
        msg = ("Placement season has begun. Five districts stand between you and the INTERVIEW ARENA.\n\n"
               "Clear missions to train a district's skills, then defeat its boss. "
               f"Beat {campaign.BOSSES_TO_UNLOCK_FINAL} bosses to face THE ARCHITECT.\n\n"
               "Watch your C.O.R.E. stress meter: wrong answers and slow answers push it up. "
               "Hit 100% and the run collapses. There is no game over, though: you always come back stronger.\n\n"
               "The question bank grows on its own: new questions are pulled from live sources while you play.")
        T.text_block(surf, msg, pygame.Rect(box.x + 30, box.y + 100, box.w - 60, 260), 15, T.DIM)
        T.text(surf, "PRESS ANY KEY", (box.centerx, box.bottom - 28), 14,
               T.mix(T.DIM, T.TEXT, (math.sin(self.t * 4) + 1) / 2), bold=True, anchor="center")

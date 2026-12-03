"""After-run debrief: rewards, unlocks, level-ups, recovery plan and the final verdict."""
import pygame

from .. import config
from ..core import campaign
from ..core.campaign import DISTRICT_BY_ID
from ..core.progression import ROLES, SKILL_LABELS, level_title
from ..ui import theme as T
from ..ui.widgets import Button
from .base import Scene

BOSS_BONUS_FIRST, BOSS_BONUS_REMATCH, OFFER_BONUS, SHORTLIST_BONUS = 300, 100, 500, 200


class ResultScene(Scene):
    def __init__(self, app, run, level_before):
        super().__init__(app)
        self.run = run
        self.district = DISTRICT_BY_ID[run.district_id]
        e, p = self.engine, self.engine.player
        self.out = run.outcome()
        self.bonus = 0
        self.unlocks = []
        self.verdict = None
        prog = p["campaign"]
        p["missions_played"] += 1
        if run.mode == "raid":
            self.bonus = 0          # raid bonus is paid by the squad below
        if run.mode == "mission" and self.out["won"]:
            before = campaign.boss_unlocked(prog, self.district.id)
            prog[self.district.id]["missions_cleared"] += 1
            if not before and campaign.boss_unlocked(prog, self.district.id):
                self.unlocks.append(f"BOSS UNLOCKED: {self.district.boss}")
        elif run.mode == "boss":
            dp = prog[self.district.id]
            dp["boss_attempts"] += 1
            if self.out["won"]:
                final_before = campaign.final_unlocked(prog)
                self.bonus = BOSS_BONUS_REMATCH if dp["boss_defeated"] else BOSS_BONUS_FIRST
                dp["boss_defeated"] = True
                if not final_before and campaign.final_unlocked(prog):
                    self.unlocks.append("INTERVIEW ARENA UNLOCKED")
        elif run.mode == "final":
            score = run.final_score()
            f = p["final"]
            f["attempts"] += 1
            f["best_score"] = max(f["best_score"], score)
            if score >= 80:
                self.verdict = ("OFFER EXTENDED", T.GREEN)
                self.bonus = OFFER_BONUS if not f["offer"] else SHORTLIST_BONUS
                f["offer"] = True
            elif score >= 60:
                self.verdict = ("SHORTLISTED", T.YELLOW)
                self.bonus = SHORTLIST_BONUS
            else:
                self.verdict = ("NOT SELECTED // YET", T.RED)
            self.score = score
        elif run.mode == "recall":
            items = {it["question_id"]: it for it in e.vault_items()}
            self.recall = {"strengthened": sum(1 for q, ok in zip(run.questions, run.results) if ok),
                           "reset": sum(1 for ok in run.results if not ok),
                           "stages": [items[q["id"]]["stage_name"] for q in run.questions[:len(run.results)]
                                      if q["id"] in items]}
        p["xp"] += self.bonus
        e.save()
        self.squad_events, squad_bonus = e.squad_after_run(run.mode, self.out["won"],
                                                           run.flawless_stage() if run.mode == "raid" else False)
        self.bonus += squad_bonus
        self.level_after = e.level()[0]
        self.leveled = self.level_after > level_before
        self.weak = e.weakest_skills(3)
        app.audio.play("level" if self.leveled else ("win" if self.out["won"] else "lose"))
        self.particles = T.Particles()
        if self.out["won"]:
            self.particles.burst((config.WIDTH // 2, 160), T.GREEN if run.mode != "boss" else T.RED, 120, 420)

        cx = config.WIDTH // 2
        y = config.HEIGHT - 86
        back = {"recall": "MEMORY VAULT", "raid": "SQUAD HQ"}.get(run.mode, "CAMPAIGN MAP")
        self.buttons = [Button((cx - 320, y, 300, 54), back, self.to_map, T.CYAN, pygame.K_RETURN,
                               key_label="ENT"),
                        Button((cx + 20, y, 300, 54), "RETRY" if run.mode != "final" else "RETAKE INTERVIEW",
                               self.retry, self.district.color, pygame.K_r, key_label="R")]

    def to_map(self):
        from .run import home_scene
        self.app.switch(home_scene(self.app, self.run.mode, self.district.id))

    def retry(self):
        from .run import RunScene
        self.app.switch(RunScene(self.app, self.run.mode, self.district.id))

    def update(self, dt):
        super().update(dt)
        self.particles.update(dt)

    def draw(self, surf):
        if self.run.mode == "final":
            self.draw_final(surf)
        else:
            self.draw_run(surf)
        self.particles.draw(surf)
        if self.leveled:
            self.draw_levelup(surf)
        super().draw(surf)

    def headline(self):
        o, mode = self.out, self.run.mode
        if mode == "mission":
            if o["won"]:
                return "MISSION CLEARED", T.GREEN
            return ("SYSTEM OVERLOAD" if o["overloaded"] else "MISSION FAILED"), T.RED
        if mode == "recall":
            return ("MEMORY RESTORED", T.GREEN) if o["won"] else ("MEMORY FRAGMENTED", T.ORANGE)
        if o["won"]:
            return f"{self.district.boss} DEFEATED", T.GREEN
        return ("YOU WERE OVERLOADED" if o["overloaded"] else f"{self.district.boss} SURVIVED"), T.RED

    def draw_run(self, surf):
        cx = config.WIDTH // 2
        head, col = self.headline()
        T.text(surf, self.district.name, (cx, 70), 16, T.DIM, bold=True, anchor="center")
        T.glow_text(surf, head, (cx, 120), 50, col, strength=3)
        o = self.out
        stats = [("ACCURACY", f"{o['accuracy'] * 100:.0f}%"), ("CORRECT", f"{o['correct']}/{o['answered']}"),
                 ("BEST STREAK", f"x{o['best_streak']}"), ("XP", f"+{o['xp'] + self.bonus}")]
        w = 220
        x0 = cx - (len(stats) * w + (len(stats) - 1) * 16) // 2
        for i, (k, v) in enumerate(stats):
            r = pygame.Rect(x0 + i * (w + 16), 180, w, 90)
            T.panel(surf, r)
            T.text(surf, k, (r.x + 16, r.y + 14), 12, T.DIM, bold=True)
            T.text(surf, v, (r.x + 16, r.y + 38), 32, T.TEXT, bold=True)
        y = 300
        msgs = list(self.unlocks)
        if self.bonus:
            msgs.insert(0, f"BONUS +{self.bonus} XP")
        if self.run.mode == "recall":
            msgs.append(f"{self.recall['strengthened']} concepts moved up the schedule, "
                        f"{self.recall['reset']} sent back to DAY 1")
        msgs += [text for text, kind in self.squad_events if kind == "success"]
        team = [text for text, kind in self.squad_events if kind != "success"]
        if team:
            sq = self.engine.squad
            from ..core import squad as squad_rules
            msgs.append(f"SQUAD: {'; '.join(team[:2])}  //  goal {squad_rules.goal_total(sq)}/{sq['goal_target']}")
        if self.run.mode == "mission":
            dp = self.engine.player["campaign"][self.district.id]
            need = self.district.missions_for_boss
            if dp["missions_cleared"] < need:
                msgs.append(f"Missions cleared: {dp['missions_cleared']}/{need} to unlock {self.district.boss}")
        for m in msgs[:5]:
            T.text(surf, m, (cx, y), 18 if len(m) < 70 else 14, T.YELLOW if not m.startswith("SQUAD:") else T.PURPLE,
                   bold=True, anchor="center")
            y += 28
        self.draw_recovery(surf, max(y + 10, 360), won=self.out["won"])

    def draw_recovery(self, surf, y, won):
        cx = config.WIDTH // 2
        box = pygame.Rect(cx - 420, y, 840, config.HEIGHT - 110 - y)
        T.panel(surf, box, border=T.FAINT)
        title = "NEXT TARGETS" if won else "RECOVERY PROTOCOL // no game over: train these and come back"
        T.text(surf, title, (box.x + 20, box.y + 14), 13, T.YELLOW if not won else T.CYAN, bold=True)
        yy = box.y + 44
        for s in self.weak:
            if yy > box.bottom - 30:
                break
            m = self.engine.mastery(s)
            st = self.engine.state(s)
            c = T.state_color(st)
            home = next((d.name for d in campaign.DISTRICTS if s in d.skills), "INTERVIEW ARENA")
            T.text(surf, SKILL_LABELS[s], (box.x + 20, yy), 16, T.TEXT, bold=True)
            T.bar(surf, (box.x + 210, yy + 4, 240, 10), m / 100, c)
            T.text(surf, f"{m:.0f}% {st}", (box.x + 465, yy), 13, c)
            T.text(surf, f"train in {home}", (box.right - 20, yy), 13, T.DIM, anchor="topright")
            yy += 36

    def draw_final(self, surf):
        cx = config.WIDTH // 2
        e, p = self.engine, self.engine.player
        verdict, col = self.verdict
        T.text(surf, "THE ARCHITECT HAS DECIDED", (cx, 50), 15, T.DIM, bold=True, anchor="center")
        T.glow_text(surf, verdict, (cx, 100), 54, col, strength=4)
        T.text(surf, f"INTERVIEW SCORE {self.score}/100   //   CAREER READINESS {e.readiness():.0f}%   //   "
                     f"{ROLES[p['role']]['label'].upper()}", (cx, 150), 16, T.TEXT, anchor="center")
        stages = self.run.stage_breakdown()
        w = 300
        x0 = cx - (len(stages) * w + (len(stages) - 1) * 16) // 2
        for i, st in enumerate(stages):
            r = pygame.Rect(x0 + i * (w + 16), 180, w, 80)
            ok = st["correct"] / max(1, st["total"])
            c = T.GREEN if ok >= .75 else T.YELLOW if ok >= .5 else T.RED
            T.panel(surf, r, border=c)
            T.text(surf, st["name"], (r.x + 16, r.y + 12), 13, T.DIM, bold=True)
            T.text(surf, f"{st['correct']}/{st['total']}", (r.x + 16, r.y + 34), 30, c, bold=True)
        letter = pygame.Rect(cx - 420, 280, 840, 120)
        T.panel(surf, letter, border=col)
        if verdict.startswith("OFFER"):
            body = (f"Dear {p['name']}, we are pleased to offer you the position of "
                    f"{ROLES[p['role']]['label']}. Your technical depth and composure under pressure stood out. "
                    f"Bonus +{self.bonus} XP.")
        elif verdict.startswith("SHORT"):
            body = (f"{p['name']}, you've been shortlisted, but the offer needs 80+. "
                    f"Strengthen your weak areas below and retake the interview. Bonus +{self.bonus} XP.")
        else:
            body = (f"{p['name']}, not this time. Every rejection is data: the Architect flagged the skills below. "
                    "Clear more missions in those districts and come back.")
        T.text_block(surf, body, pygame.Rect(letter.x + 20, letter.y + 18, letter.w - 40, 90), 16, T.TEXT)
        self.draw_recovery(surf, 416, won=verdict.startswith("OFFER"))

    def draw_levelup(self, surf):
        k = min(1, self.t / 0.5)
        if self.t > 2.4:
            return
        a = 1 if self.t < 1.8 else max(0, 1 - (self.t - 1.8) / 0.6)
        band = pygame.Surface((config.WIDTH, 140), pygame.SRCALPHA)
        band.fill((0, 20, 30, int(230 * a)))
        y = config.HEIGHT // 2 - 70
        surf.blit(band, (0, y))
        pygame.draw.line(surf, T.CYAN, (0, y), (config.WIDTH * k, y), 2)
        pygame.draw.line(surf, T.CYAN, (config.WIDTH * (1 - k), y + 139), (config.WIDTH, y + 139), 2)
        T.text(surf, f"LEVEL UP  //  LVL {self.level_after}", (config.WIDTH // 2, y + 50), 40, T.CYAN, bold=True,
               anchor="center", alpha=int(255 * a))
        T.text(surf, level_title(self.level_after).upper(), (config.WIDTH // 2, y + 98), 20, T.TEXT, anchor="center",
               alpha=int(255 * a))

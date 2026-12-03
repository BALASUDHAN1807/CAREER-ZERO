"""Mission, boss battle and final interview gameplay."""
import math
import random

import pygame

from .. import config
from ..core import campaign, squad
from ..core.campaign import DISTRICT_BY_ID
from ..core.progression import SKILL_LABELS
from ..core.session import Run
from ..ui import theme as T
from ..ui.widgets import Button
from .base import Scene

LETTERS = "ABCD"
Q_RECT = pygame.Rect(40, 196, 880, 230)
SIDE = pygame.Rect(950, 84, 300, 610)


class RunScene(Scene):
    def __init__(self, app, mode, district_id):
        super().__init__(app)
        self.mode, self.district = mode, DISTRICT_BY_ID[district_id]
        e = self.engine
        self.level_before = e.level()[0]
        if mode == "final":
            qs, marks, names = [], [], []
            for name, skills, n in campaign.FINAL_STAGES:
                marks.append(len(qs))
                names.append(name)
                qs += e.pick_questions(list(skills), n, boss=True)
            self.run = Run(mode, district_id, qs, stage_marks=marks, stage_names=names)
        elif mode == "recall":
            self.run = Run(mode, district_id, e.vault_due(8))
        elif mode == "raid":
            plan = e.build_raid()
            self.run = Run(mode, district_id, plan.pop("questions"), **plan)
        else:
            n = campaign.BOSS_QUESTIONS if mode == "boss" else campaign.MISSION_LENGTH
            self.run = Run(mode, district_id, e.pick_questions(list(self.district.skills), n, boss=mode == "boss"))
        self.state = "intro"
        self.state_t = 0.0
        self.elapsed = 0.0
        self.limit = 1.0
        self.feedback = None
        self.choice = None
        self.order_seq = []
        self.shake = 0.0
        self.glitch = 0.0
        self.boss_flash = 0.0
        self.particles = T.Particles()
        self.last_tick = 0
        self.stage_banner = 0.0
        self.calm_note = ("", 0.0)
        self.abort = not self.run.questions

    @property
    def color(self):
        return self.district.color

    # ---------------- flow ----------------
    def begin_question(self):
        self.state = "question"
        self.elapsed = 0.0
        self.limit = self.run.time_limit()
        self.choice = None
        self.order_seq = []
        self.last_tick = 0
        if self.run.stage_marks and self.run.index in self.run.stage_marks and self.run.index > 0:
            self.stage_banner = 2.0
        calm = self.run.enter_stage()
        if calm:
            self.calm_note = (f"ECHO STEADY VOICE: -{calm} STRESS", 3.0)
        self.build_option_buttons()

    def build_option_buttons(self):
        self.buttons = []
        q = self.run.current
        opts = self.run.shown_options()
        q_h = self._question_height()
        y = Q_RECT.y + q_h + 24
        if q["kind"] == "mcq":
            h = 54 if len(opts) <= 2 else 50
            for i, o in enumerate(opts):
                lines = T.wrap(o, 16, Q_RECT.w - 90)
                bh = max(h, 22 * len(lines) + 20)
                b = Button((Q_RECT.x, y, Q_RECT.w, bh), "", lambda i=i: self.submit(i), self.color,
                           key_label=LETTERS[i])
                b.option_text = o
                b.hotkeys = (pygame.K_a + i, pygame.K_1 + i, pygame.K_KP1 + i)
                self.buttons.append(b)
                y += bh + 10
        else:
            w = (Q_RECT.w - 10) // 2
            for i, o in enumerate(opts):
                b = Button((Q_RECT.x + (i % 2) * (w + 10), y + (i // 2) * 60, w, 50), "",
                           lambda i=i: self.pick_block(i), self.color, key_label=str(i + 1))
                b.option_text = o
                b.hotkeys = (pygame.K_1 + i, pygame.K_KP1 + i)
                self.buttons.append(b)
            y += ((len(opts) + 1) // 2) * 60 + 70
            self.order_y = y - 62
            self.buttons.append(Button((Q_RECT.x, y + 4, 200, 46), "UNDO", self.undo_block, T.DIM, pygame.K_BACKSPACE,
                                       key_label="BKSP", size=15))
            self.buttons.append(Button((Q_RECT.right - 220, y + 4, 220, 46), "SUBMIT", self.submit_order, self.color,
                                       pygame.K_RETURN, key_label="ENT", size=15))
        self.refresh_hover()

    def _question_height(self):
        q = self.run.current
        return 34 + T.block_height(q["question"], Q_RECT.w - 40, 19)

    def pick_block(self, i):
        if i not in self.order_seq:
            self.order_seq.append(i)
        if len(self.order_seq) == len(self.run.shown_options()):
            self.submit_order()

    def undo_block(self):
        if self.order_seq:
            self.order_seq.pop()

    def submit_order(self):
        if len(self.order_seq) == len(self.run.shown_options()):
            self.submit(list(self.order_seq))

    def submit(self, choice):
        if self.state != "question":
            return
        run, e = self.run, self.engine
        q = run.current
        correct = run.check(choice)
        streak = run.streak + 1 if correct else 0
        xp = e.record_answer(q, correct, self.elapsed, self.limit, streak, mode=self.mode)
        self.choice = choice
        self.feedback = run.answer(choice, self.elapsed, xp)
        self.state = "feedback"
        self.state_t = 0.0
        self.buttons_frozen = self.buttons
        if correct:
            self.app.audio.play("boss_hit" if self.mode in ("boss", "raid") else "correct")
            self.particles.burst((Q_RECT.centerx, Q_RECT.y + 40), T.GREEN, 50)
            if self.mode in ("boss", "raid"):
                self.boss_flash = 1.0
                self.particles.burst((640, 130), T.RED, 70, 340)
        else:
            self.app.audio.play("wrong")
            self.shake = 0.5
            self.glitch = 0.6
        cont = Button((SIDE.x + 20, SIDE.bottom - 66, SIDE.w - 40, 48), "CONTINUE", self.next, T.TEXT,
                      pygame.K_SPACE, key_label="SPC", size=16)
        self.buttons = [cont]
        self.refresh_hover()

    def next(self):
        if self.run.finished:
            self.finish()
        else:
            self.begin_question()

    def finish(self):
        from .results import ResultScene
        self.app.switch(ResultScene(self.app, self.run, self.level_before))

    def quit_run(self):
        self.app.switch(home_scene(self.app, self.mode, self.district.id))

    # ---------------- events ----------------
    def handle(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.quit_run()
            return True
        if self.state == "intro":
            if event.type == pygame.KEYDOWN or (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1):
                self.state_t = 99
            return True
        if self.state == "question" and event.type == pygame.KEYDOWN:
            for b in self.buttons:
                if event.key in getattr(b, "hotkeys", ()):
                    self.app.audio.play("click")
                    b.flash = 1
                    b.on_click()
                    return True
        if self.state == "feedback" and event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.next()
            return True
        return super().handle(event)

    # ---------------- update ----------------
    def update(self, dt):
        if self.abort:
            self.abort = False
            self.app.toast("No questions available for this district yet.", T.YELLOW)
            self.quit_run()
            return
        super().update(dt)
        self.state_t += dt
        self.particles.update(dt)
        self.shake = max(0, self.shake - dt)
        self.glitch = max(0, self.glitch - dt * 1.5)
        self.boss_flash = max(0, self.boss_flash - dt * 2)
        self.stage_banner = max(0, self.stage_banner - dt)
        self.calm_note = (self.calm_note[0], max(0.0, self.calm_note[1] - dt))
        if self.state == "intro" and self.state_t > 2.6:
            self.begin_question()
        elif self.state == "question":
            self.elapsed += dt
            left = self.limit - self.elapsed
            self.run.tick_stress(left, self.limit, dt)
            if left <= 5 and int(left) != self.last_tick and left > 0:
                self.last_tick = int(left)
                self.app.audio.play("tick")
            if left <= 0:
                self.submit(None)
            elif self.run.stress >= 100:
                self.submit(None)

    def danger(self):
        if self.state != "question":
            return min(1, self.run.stress / 140)
        return min(1, self.run.stress / 120 + max(0, 1 - (self.limit - self.elapsed) / 6) * 0.3)

    # ---------------- drawing ----------------
    def draw(self, surf):
        self.draw_hud(surf)
        if self.state == "intro":
            self.draw_intro(surf)
            return
        if self.mode in ("boss", "raid"):
            self.draw_boss(surf)
        elif self.mode == "final":
            self.draw_architect(surf)
        else:
            self.draw_mission_header(surf)
        self.draw_question(surf)
        self.draw_side(surf)
        if self.state == "feedback":
            self.draw_feedback(surf)
        else:
            super().draw(surf)
            self.draw_option_text(surf)
        self.particles.draw(surf)
        if self.stage_banner > 0:
            self.draw_stage_banner(surf)
        if self.shake > 0:
            dx, dy = random.randint(-8, 8), random.randint(-5, 5)
            snap = surf.copy()
            surf.blit(snap, (dx, dy))
        T.glitch(surf, self.glitch)

    def draw_hud(self, surf):
        r = self.run
        label = {"mission": "MISSION", "boss": "BOSS BATTLE", "final": "FINAL INTERVIEW",
                 "recall": "RECALL DRILL", "raid": "SQUAD RAID"}[self.mode]
        name = self.district.name if self.mode not in ("recall", "raid") else squad.RAID_BOSS if self.mode == "raid" \
            else "MEMORY VAULT"
        T.text(surf, f"{label} // {name}", (40, 26), 22, self.color, bold=True)
        n = len(r.questions)
        shown = min(r.index + (0 if self.state == "feedback" else 1), n)
        T.text(surf, f"QUESTION {max(1, shown)}/{n}", (40, 56), 14, T.DIM)
        for i in range(n):
            c = T.FAINT
            if i < len(r.results):
                c = T.GREEN if r.results[i] else T.RED
            elif i == r.index:
                c = self.color
            pygame.draw.rect(surf, c, (190 + i * 22, 60, 16, 6))
        T.text(surf, "ESC  abort run", (SIDE.right, 30), 12, T.FAINT, anchor="topright")

    def draw_mission_header(self, surf):
        q = self.run.current if self.state != "feedback" else self.run.questions[self.run.index - 1]
        T.text(surf, f"{SKILL_LABELS.get(q['skill'], q['skill']).upper()}  //  {q.get('title') or ''}".upper()[:80],
               (40, 120), 15, T.DIM, bold=True)
        sub = f"DIFFICULTY {q['difficulty']}/3"
        if self.mode == "recall":
            item = self.engine.db.memory_get(q["id"])
            if item:
                from ..core import memory
                sub += f"   //   VAULT STAGE: {memory.STAGES[item['stage']]}   //   last seen " \
                       f"{_ago(self.engine.now() - item['last_review'])}"
        T.text(surf, sub, (40, 146), 13, T.FAINT)
        src = {"seed": "CORE BANK", "opentdb": "OPEN TRIVIA DB", "quizapi": "QUIZAPI", "gemini": "AI GENERATED"}.get(
            q.get("source"), "")
        T.text(surf, src, (Q_RECT.right, 146), 12, T.FAINT, anchor="topright")

    def draw_boss(self, surf):
        r = self.run
        box = pygame.Rect(40, 84, 880, 100)
        T.panel(surf, box, border=T.RED, glow=T.RED if self.boss_flash > 0 else None)
        cx, cy = box.x + 60, box.centery
        hp = r.boss_hp / r.boss_max
        wob = math.sin(self.t * 3) * 3
        pts = [(cx + 36 * math.cos(math.pi / 3 * k + self.t * 0.6), cy + wob + 36 * math.sin(math.pi / 3 * k + self.t * 0.6))
               for k in range(6)]
        pygame.draw.polygon(surf, T.mix(T.BG, T.RED, 0.25 + 0.5 * self.boss_flash), pts)
        pygame.draw.polygon(surf, T.RED, pts, 2)
        eye = 6 + 4 * math.sin(self.t * 6)
        pygame.draw.circle(surf, T.mix(T.RED, (255, 255, 255), self.boss_flash), (cx, int(cy + wob)), int(eye) + 6)
        pygame.draw.circle(surf, T.BG, (cx, int(cy + wob)), max(2, int(eye) - 2))
        T.text(surf, self.district.boss, (box.x + 120, box.y + 16), 22, T.RED, bold=True)
        if self.mode == "raid":
            stage = r.stage if self.state != "feedback" else (sum(1 for m in r.stage_marks if r.index - 1 >= m) - 1)
            stage = max(0, min(stage, len(r.stage_names) - 1))
            mid = r.stage_members[stage]
            m = squad.MEMBER_BY_ID.get(mid)
            line = f"PHASE {stage + 1}/{len(r.stage_names)}  //  {r.stage_names[stage]}"
            if m:
                line += f"  //  {m['callsign']} ASSIST +{r.assist_damage.get(stage, 0)} DMG"
            T.text(surf, line, (box.x + 120, box.y + 44), 13, m["color"] if m else T.TEXT, bold=True)
        else:
            T.text(surf, f'"{self.district.boss_line}"', (box.x + 120, box.y + 44), 13, T.DIM)
        T.bar(surf, (box.x + 120, box.y + 68, box.w - 220, 14), hp, T.RED, segments=10)
        T.text(surf, f"{r.boss_hp} HP", (box.right - 20, box.y + 66), 15, T.RED, bold=True, anchor="topright")

    def draw_architect(self, surf):
        r = self.run
        box = pygame.Rect(40, 84, 880, 100)
        T.panel(surf, box, border=T.RED)
        stage = r.stage if self.state != "feedback" else (sum(1 for m in r.stage_marks if r.index - 1 >= m) - 1)
        T.text(surf, "THE ARCHITECT", (box.x + 24, box.y + 14), 22, T.RED, bold=True)
        T.text(surf, f"ROUND {stage + 1}/3 // {r.stage_names[stage]}", (box.x + 24, box.y + 44), 15, T.TEXT)
        answered = max(1, len(r.results))
        confidence = r.correct_count / answered if r.results else 0.5
        T.text(surf, "INTERVIEWER CONFIDENCE", (box.x + 24, box.y + 70), 12, T.DIM)
        T.bar(surf, (box.x + 220, box.y + 72, box.w - 260, 10), confidence,
              T.GREEN if confidence >= .7 else T.YELLOW if confidence >= .5 else T.RED)

    def _current_q(self):
        return self.run.current if self.state != "feedback" else self.run.questions[self.run.index - 1]

    def draw_question(self, surf):
        q = self._current_q()
        h = self._question_height_for(q)
        rect = pygame.Rect(Q_RECT.x, Q_RECT.y, Q_RECT.w, h)
        T.panel(surf, rect, border=T.mix(T.FAINT, self.color, 0.5))
        if q["kind"] == "order":
            T.text(surf, "ARRANGE IN ORDER", (rect.x + 20, rect.y + 10), 12, self.color, bold=True)
        T.text_block(surf, q["question"], pygame.Rect(rect.x + 20, rect.y + 28, rect.w - 40, h), 19, T.TEXT)

    def _question_height_for(self, q):
        return 34 + T.block_height(q["question"], Q_RECT.w - 40, 19)

    def draw_option_text(self, surf):
        q = self.run.current
        for i, b in enumerate(self.buttons):
            if not hasattr(b, "option_text"):
                continue
            x = b.rect.x + 62
            if q["kind"] == "order" and i in self.order_seq:
                pygame.draw.rect(surf, T.mix(T.BG, self.color, 0.15), b.rect)
                T.text(surf, f"#{self.order_seq.index(i) + 1}", (b.rect.right - 14, b.rect.centery), 16, self.color,
                       bold=True, anchor="midright")
            lines = T.wrap(b.option_text, 16, b.rect.w - 90)
            y = b.rect.centery - len(lines) * 11
            for ln in lines:
                T.text(surf, ln, (x, y), 16, T.TEXT)
                y += 22
        if q["kind"] == "order":
            opts = self.run.shown_options()
            seq = "  →  ".join(opts[i] for i in self.order_seq) or "Click the blocks (or press 1-4) in the correct order."
            T.text_block(surf, seq, pygame.Rect(Q_RECT.x, self.order_y, Q_RECT.w, 50), 14,
                         T.TEXT if self.order_seq else T.FAINT, max_lines=2)

    def draw_side(self, surf):
        r = self.run
        T.panel(surf, SIDE, alpha=200)
        cx = SIDE.centerx
        if self.state == "question":
            left = max(0.0, self.limit - self.elapsed)
            pct = left / self.limit
        else:
            left, pct = 0, 0
        col = T.GREEN if pct > .5 else T.YELLOW if pct > .25 else T.RED
        T.ring(surf, (cx, SIDE.y + 90), 58, pct, col, 8)
        T.text(surf, f"{left:0.0f}" if self.state == "question" else "--", (cx, SIDE.y + 86), 40, col, bold=True,
               anchor="center")
        T.text(surf, "SECONDS", (cx, SIDE.y + 118), 11, T.DIM, anchor="center")

        y = SIDE.y + 175
        T.text(surf, "C.O.R.E. STRESS", (SIDE.x + 20, y), 13, T.DIM, bold=True)
        sc = T.GREEN if r.stress < 40 else T.YELLOW if r.stress < 70 else T.RED
        T.text(surf, f"{r.stress:.0f}%", (SIDE.right - 20, y), 13, sc, bold=True, anchor="topright")
        T.bar(surf, (SIDE.x + 20, y + 20, SIDE.w - 40, 16), r.stress / 100, sc, segments=10)
        if self.calm_note[1] > 0:
            T.text(surf, self.calm_note[0], (SIDE.x + 20, y + 42), 11, T.GREEN, bold=True,
                   alpha=int(255 * min(1, self.calm_note[1])))
        elif r.stress >= 70:
            T.text(surf, "WARNING: OVERLOAD IMMINENT", (SIDE.x + 20, y + 42), 11,
                   T.mix(T.RED, T.BG, (math.sin(self.t * 10) + 1) / 3), bold=True)
        y += 70
        if self.mode != "final":
            T.text(surf, "INTEGRITY", (SIDE.x + 20, y), 13, T.DIM, bold=True)
            T.text(surf, f"{r.integrity}", (SIDE.right - 20, y), 13, T.CYAN, bold=True, anchor="topright")
            T.bar(surf, (SIDE.x + 20, y + 20, SIDE.w - 40, 16), r.integrity / campaign.INTEGRITY_MAX, T.CYAN, segments=10)
            y += 66
        if self.state == "feedback":
            return
        stats = [("STREAK", f"x{r.streak}", T.ORANGE if r.streak >= 3 else T.TEXT),
                 ("CORRECT", f"{r.correct_count}/{len(r.results)}", T.TEXT),
                 ("XP EARNED", f"+{r.xp}", T.CYAN)]
        if self.mode == "mission":
            stats.append(("TO PASS", f"{min(campaign.MISSION_PASS, len(r.questions))} correct", T.DIM))
        for k, v, c in stats:
            T.text(surf, k, (SIDE.x + 20, y), 13, T.DIM)
            T.text(surf, v, (SIDE.right - 20, y), 16, c, bold=True, anchor="topright")
            y += 30
        q = self._current_q()
        T.text(surf, "KEYS", (SIDE.x + 20, SIDE.bottom - 70), 11, T.FAINT, bold=True)
        hint = "A-D or 1-4 to answer" if q["kind"] == "mcq" else "1-4 pick, BKSP undo, ENT submit"
        T.text(surf, hint, (SIDE.x + 20, SIDE.bottom - 50), 12, T.FAINT)
        T.text(surf, "SPACE continue  //  ESC abort", (SIDE.x + 20, SIDE.bottom - 32), 12, T.FAINT)

    def draw_feedback(self, surf):
        fb = self.feedback
        q = self.run.questions[self.run.index - 1]
        view = self.run.views[self.run.index - 1]
        # replay option boxes with result colouring
        for i, b in enumerate(self.buttons_frozen):
            if not hasattr(b, "option_text"):
                continue
            is_correct = (q["kind"] == "mcq" and view[i] == q["answer"])
            chosen = (q["kind"] == "mcq" and self.choice == i)
            col = T.GREEN if is_correct else (T.RED if chosen else T.FAINT)
            T.panel(surf, b.rect, border=col, fill=T.mix(T.PANEL, col, 0.15 if (is_correct or chosen) else 0), corner=8)
            lines = T.wrap(b.option_text, 16, b.rect.w - 90)
            y = b.rect.centery - len(lines) * 11
            for ln in lines:
                T.text(surf, ln, (b.rect.x + 62, y), 16, T.TEXT if (is_correct or chosen) else T.DIM)
                y += 22
            if q["kind"] == "mcq":
                T.text(surf, LETTERS[i], (b.rect.x + 29, b.rect.centery), 13, col, bold=True, anchor="center")
                if is_correct or chosen:
                    T.text(surf, "CORRECT" if is_correct else "YOUR PICK", (b.rect.right - 14, b.rect.centery), 12, col,
                           bold=True, anchor="midright")
        top = SIDE.y + (330 if self.mode != "final" else 270)
        box = pygame.Rect(SIDE.x + 12, top, SIDE.w - 24, SIDE.bottom - 80 - top)
        col = T.GREEN if fb.correct else T.RED
        T.panel(surf, box, border=col, glow=col, alpha=245)
        head = "ACCESS GRANTED" if fb.correct else ("TIME OUT" if fb.timed_out else "ACCESS DENIED")
        T.text(surf, head, (box.x + 16, box.y + 12), 20, col, bold=True)
        extra = [f"+{fb.xp} XP"]
        if fb.boss_damage:
            extra.append(f"{fb.boss_damage} DAMAGE" + (f" (+{fb.assist_damage} ASSIST)" if fb.assist_damage else ""))
        if fb.shielded:
            extra.append("BYTE HOTFIX: NO DAMAGE")
        if fb.integrity_loss:
            extra.append(f"-{fb.integrity_loss} INTEGRITY")
        T.text(surf, "   ".join(extra), (box.x + 16, box.y + 40), 12, T.TEXT, bold=True)
        body = ""
        if not fb.correct:
            body = f"Answer: {fb.correct_text}\n\n"
        body += fb.explanation or ""
        T.text_block(surf, body.strip(), pygame.Rect(box.x + 16, box.y + 66, box.w - 32, box.h - 74), 13, T.DIM,
                     max_lines=max(2, (box.h - 74) // 21))
        super().draw(surf)

    def draw_intro(self, surf):
        cx, cy = config.WIDTH // 2, config.HEIGHT // 2
        k = min(1, self.state_t / 0.4)
        title = {"mission": "MISSION BRIEFING", "boss": "BOSS ENCOUNTER", "final": "FINAL INTERVIEW",
                 "recall": "MEMORY VAULT", "raid": "SQUAD RAID"}[self.mode]
        T.text(surf, title, (cx, cy - 120), 16, T.DIM, bold=True, anchor="center")
        name = {"mission": self.district.name, "recall": "RECALL DRILL"}.get(self.mode, self.district.boss)
        T.glow_text(surf, name, (cx, cy - 60), int(56 * (0.8 + 0.2 * k)), T.RED if self.mode != "mission" else self.color)
        if self.mode == "mission":
            sub = f"{len(self.run.questions)} questions // " + ", ".join(SKILL_LABELS[s] for s in self.district.skills)
        elif self.mode == "boss":
            sub = f'"{self.district.boss_line}"  //  Drain its {campaign.BOSS_HP} HP in {len(self.run.questions)} questions.'
        elif self.mode == "recall":
            sub = f"{len(self.run.questions)} fading concepts. Recall them to push them up the schedule."
        elif self.mode == "raid":
            sub = f"{len(self.run.stage_names)} phases, {self.run.boss_max} HP. NOVA, BYTE and ECHO are on comms."
        else:
            sub = "3 rounds: Technical, Systems & Data, Behavioural. Score 60+ to be shortlisted, 80+ for the offer."
        T.text(surf, sub, (cx, cy + 4), 16, T.TEXT, anchor="center")
        n = 3 - int(self.state_t / 0.8)
        if n > 0:
            T.text(surf, str(n), (cx, cy + 90), 64, T.TEXT, bold=True, anchor="center")
        else:
            T.glow_text(surf, "GO", (cx, cy + 90), 64, T.GREEN)
        T.text(surf, "press any key to skip", (cx, config.HEIGHT - 50), 12, T.FAINT, anchor="center")

    def draw_stage_banner(self, surf):
        r = self.run
        a = min(1, self.stage_banner)
        band = pygame.Surface((config.WIDTH, 120), pygame.SRCALPHA)
        band.fill((10, 0, 0, int(220 * a)))
        surf.blit(band, (0, config.HEIGHT // 2 - 60))
        word = "PHASE" if self.mode == "raid" else "ROUND"
        T.text(surf, f"{word} {r.stage + 1}: {r.stage_names[r.stage]}", (config.WIDTH // 2, config.HEIGHT // 2), 36,
               T.RED, bold=True, anchor="center", alpha=int(255 * a))


def _ago(seconds: float) -> str:
    if seconds < 3600:
        return f"{max(1, int(seconds // 60))}m ago"
    if seconds < 86400:
        return f"{int(seconds // 3600)}h ago"
    return f"{int(seconds // 86400)}d ago"


def home_scene(app, mode, district_id):
    """Where to go after a run or when aborting one."""
    if mode == "recall":
        from .vault import VaultScene
        return VaultScene(app)
    if mode == "raid":
        from .squad import SquadScene
        return SquadScene(app)
    from .map import MapScene
    return MapScene(app, select=district_id)

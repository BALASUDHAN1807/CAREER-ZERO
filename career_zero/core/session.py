"""A single run: a district mission, a boss battle or the final interview.

Pure game rules, no Pygame, so it can be unit-tested.
"""
import random
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Union

from . import campaign

TIME_LIMITS = {1: 30.0, 2: 40.0, 3: 50.0}


@dataclass
class Feedback:
    correct: bool
    timed_out: bool
    xp: int
    correct_text: str
    explanation: str
    boss_damage: int = 0
    integrity_loss: int = 0
    stress_change: int = 0
    assist_damage: int = 0
    shielded: bool = False


@dataclass
class Run:
    mode: str                                  # "mission" | "boss" | "final" | "recall" | "raid"
    district_id: str
    questions: List[Dict[str, Any]]
    rng: random.Random = field(default_factory=random.Random)
    index: int = 0
    integrity: int = campaign.INTEGRITY_MAX    # player HP
    stress: int = 0                            # C.O.R.E. stress meter, 100 = overload
    boss_hp: int = campaign.BOSS_HP
    streak: int = 0
    best_streak: int = 0
    xp: int = 0
    results: List[bool] = field(default_factory=list)
    stage_marks: List[int] = field(default_factory=list)   # final: index where each stage starts
    stage_names: List[str] = field(default_factory=list)
    boss_max: int = campaign.BOSS_HP
    # raid support from squadmates: stage index -> member id / bonus damage
    stage_members: List[Optional[str]] = field(default_factory=list)
    assist_damage: Dict[int, int] = field(default_factory=dict)
    bonus_time: Dict[int, float] = field(default_factory=dict)   # stage -> extra seconds (NOVA)
    shields: int = 0                                             # free wrong answers (BYTE)
    calm_per_stage: int = 0                                      # stress relief per stage (ECHO)
    shield_used: bool = False

    def __post_init__(self):
        self.boss_hp = self.boss_max
        self._calmed = set()
        # Shuffle options per question so the correct answer isn't always in the same slot.
        self.views = []
        for q in self.questions:
            n = len(q["options"])
            perm = list(range(n))
            self.rng.shuffle(perm)
            if q["kind"] == "order" and perm == sorted(perm) and n > 1:
                perm = perm[1:] + perm[:1]       # never show an order puzzle already solved
            self.views.append(perm)

    # ---------------- state ----------------
    @property
    def current(self) -> Optional[Dict[str, Any]]:
        return self.questions[self.index] if self.index < len(self.questions) else None

    def shown_options(self, i: Optional[int] = None) -> List[str]:
        i = self.index if i is None else i
        q = self.questions[i]
        return [q["options"][k] for k in self.views[i]]

    def time_limit(self) -> float:
        q = self.current
        t = TIME_LIMITS.get(q["difficulty"], 40.0) + (10 if q["kind"] == "order" else 0)
        t *= {"boss": 0.8, "raid": 0.85, "final": 0.9}.get(self.mode, 1.0)
        t += self.bonus_time.get(self.stage, 0)
        return round(t + (8 if len(q["question"]) > 180 else 0), 1)

    def enter_stage(self) -> int:
        """Call when a question starts. Applies once-per-stage effects; returns stress relieved."""
        if self.calm_per_stage and self.stage_marks and self.stage not in self._calmed:
            self._calmed.add(self.stage)
            before = self.stress
            self.stress = max(0, self.stress - self.calm_per_stage)
            return int(before - self.stress)
        return 0

    @property
    def stage(self) -> int:
        return sum(1 for m in self.stage_marks if self.index >= m) - 1 if self.stage_marks else 0

    @property
    def correct_count(self) -> int:
        return sum(self.results)

    # ---------------- answering ----------------
    def check(self, choice: Union[int, Sequence[int], None]) -> bool:
        """choice is an index into shown_options() (mcq) or a sequence of shown indices (order)."""
        q, view = self.current, self.views[self.index]
        if choice is None:
            return False
        if q["kind"] == "order":
            return [view[c] for c in choice] == list(q["answer"])
        return view[choice] == q["answer"]

    def answer(self, choice, seconds: float, xp: int = 0) -> Feedback:
        q = self.current
        correct = self.check(choice)
        timed_out = choice is None
        self.results.append(correct)
        self.xp += xp
        limit = self.time_limit()
        stage = self.stage
        fb = Feedback(correct, timed_out, xp, self._correct_text(q), q.get("explanation", ""))
        if correct:
            self.streak += 1
            self.best_streak = max(self.best_streak, self.streak)
            fb.stress_change = -12 if seconds < limit * 0.5 else -6
            if self.mode in ("boss", "raid"):
                fb.boss_damage = 15 + 5 * q["difficulty"] + (5 if seconds < limit * 0.5 else 0) + min(10, 2 * self.streak)
                fb.assist_damage = self.assist_damage.get(stage, 0)
                fb.boss_damage += fb.assist_damage
        else:
            self.streak = 0
            fb.stress_change = {"recall": 12}.get(self.mode, 30 if timed_out else 22)
            fb.integrity_loss = {"mission": 15, "boss": 22, "final": 12, "recall": 0, "raid": 18}[self.mode]
            if self.shields and not self.shield_used and fb.integrity_loss:
                self.shield_used = True
                fb.shielded = True
                fb.integrity_loss = 0
        self.stress = max(0, min(100, self.stress + fb.stress_change))
        self.integrity = max(0, self.integrity - fb.integrity_loss)
        self.boss_hp = max(0, self.boss_hp - fb.boss_damage)
        self.index += 1
        return fb

    def tick_stress(self, seconds_left: float, limit: float, dt: float) -> None:
        """Stress creeps up while the clock runs low."""
        if seconds_left < limit * 0.25:
            self.stress = min(100, self.stress + dt * 6)

    @staticmethod
    def _correct_text(q) -> str:
        if q["kind"] == "order":
            return "  →  ".join(q["options"][i] for i in q["answer"])
        return q["options"][q["answer"]]

    # ---------------- outcome ----------------
    @property
    def overloaded(self) -> bool:
        return self.stress >= 100 or self.integrity <= 0

    @property
    def finished(self) -> bool:
        if self.mode in ("boss", "raid") and self.boss_hp <= 0:
            return True
        if self.mode not in ("final", "recall") and self.overloaded:
            return True
        return self.index >= len(self.questions)

    def outcome(self) -> Dict[str, Any]:
        n = len(self.results)
        acc = self.correct_count / n if n else 0.0
        if self.mode == "mission":
            won = self.correct_count >= min(campaign.MISSION_PASS, len(self.questions)) and not self.overloaded
        elif self.mode in ("boss", "raid"):
            won = self.boss_hp <= 0
        elif self.mode == "recall":
            won = acc >= 0.6
        else:
            won = self.final_score() >= 60
        return {"won": won, "accuracy": acc, "correct": self.correct_count, "answered": n,
                "xp": self.xp, "best_streak": self.best_streak, "overloaded": self.overloaded}

    def final_score(self) -> int:
        """Interview score 0-100: accuracy, with a composure bonus/penalty from stress."""
        if not self.results:
            return 0
        acc = self.correct_count / len(self.questions) * 100
        composure = (100 - self.stress) / 100 * 10
        return int(round(max(0, min(100, acc * 0.92 + composure))))

    def flawless_stage(self) -> bool:
        """True if any fully-played stage was answered entirely correctly."""
        return any(st["total"] and st["correct"] == st["total"] and st["played"] == st["total"]
                   for st in self.stage_breakdown())

    def stage_breakdown(self) -> List[Dict[str, Any]]:
        marks = self.stage_marks + [len(self.questions)]
        out = []
        for k, name in enumerate(self.stage_names):
            seg = self.results[marks[k]:marks[k + 1]]
            out.append({"name": name, "correct": sum(seg), "total": marks[k + 1] - marks[k], "played": len(seg)})
        return out

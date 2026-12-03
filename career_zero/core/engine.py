"""Game state: player save, adaptive question selection and answer recording."""
import json
import random
import time
from typing import Any, Dict, List, Optional

from .. import config
from . import campaign, dna, memory, progression, squad
from .db import Database


class GameEngine:
    def __init__(self, db: Database, fetcher=None, rng: Optional[random.Random] = None):
        self.db = db
        self.fetcher = fetcher
        self.rng = rng or random.Random()
        self.ensure_seed_questions()
        self.player: Optional[Dict[str, Any]] = db.get("player")
        self._mastery_cache: Dict[str, float] = {}
        if self.player and "squad" not in self.player:       # save from before squads existed
            self.player["squad"] = squad.new_squad()
            self.save()
        if self.player and not self.db.memory_all():          # save from before the vault existed
            self._backfill_vault()

    @staticmethod
    def now() -> float:
        return time.time() + config.TIME_SHIFT_DAYS * memory.DAY

    def _backfill_vault(self) -> None:
        for a in self.db.all_attempts():
            item = self.db.memory_get(a["question_id"])
            self.db.memory_put(memory.update(item, a["question_id"], a["skill"], bool(a["correct"]), a["ts"], False))

    # ---------------- setup ----------------
    def ensure_seed_questions(self) -> int:
        seeds = json.loads(config.SEED_FILE.read_text(encoding="utf-8"))
        return self.db.add_questions(seeds)

    @property
    def has_save(self) -> bool:
        return bool(self.player and self.player.get("role"))

    def new_game(self, name: str, role: str) -> None:
        self.db.reset_progress()
        self._mastery_cache.clear()
        self.player = {
            "name": name.strip()[:16] or "CANDIDATE", "role": role, "xp": 0, "best_streak": 0,
            "campaign": campaign.default_campaign(), "missions_played": 0, "answers": 0,
            "final": {"attempts": 0, "best_score": 0, "offer": False}, "created": time.time(),
            "squad": squad.new_squad(),
        }
        self.save()

    def save(self) -> None:
        self.db.set("player", self.player)

    # ---------------- stats ----------------
    def mastery(self, skill: str) -> float:
        if skill not in self._mastery_cache:
            self._mastery_cache[skill] = progression.calculate_mastery(self.db.skill_history(skill, 40))
        return self._mastery_cache[skill]

    def state(self, skill: str) -> str:
        n = len(self.db.skill_history(skill, 4))
        if n == 0:
            return "UNTESTED"
        if n < 4:
            return "CALIBRATING"
        return progression.skill_state(self.mastery(skill))

    def masteries(self) -> Dict[str, float]:
        return {s: self.mastery(s) for s in progression.SKILLS}

    def readiness(self) -> float:
        return progression.career_readiness(self.player["role"], self.masteries())

    def level(self):
        return progression.calculate_level(self.player["xp"])

    def weakest_skills(self, n: int = 3) -> List[str]:
        weights = progression.ROLES[self.player["role"]]["weights"]
        m = self.masteries()
        return sorted(progression.SKILLS, key=lambda s: (m[s] - weights.get(s, 0) * 40))[:n]

    def recommended_district(self) -> str:
        return campaign.recommended_district(self.masteries(), progression.ROLES[self.player["role"]]["weights"])

    # ---------------- question selection ----------------
    def pick_questions(self, skills: List[str], count: int, difficulty: Optional[int] = None,
                       boss: bool = False) -> List[Dict[str, Any]]:
        """Adaptive, no-repeat selection: unseen questions first, then ones past their cooldown,
        closest to the target difficulty, spread across the weakest skills."""
        now = time.time()
        last = self.db.last_attempts()
        by_skill: Dict[str, List[Dict]] = {s: [] for s in skills}
        for q in self.db.questions_for(skills):
            by_skill[q["skill"]].append(q)

        def priority(q):
            a = last.get(q["id"])
            if a is None:
                return 0, 0.0
            cooldown = (progression.COOLDOWN_CORRECT_H if a["correct"] else progression.COOLDOWN_WRONG_H) * 3600
            return (1 if now - a["ts"] >= cooldown else 2), a["ts"]

        order = sorted(skills, key=self.mastery)            # weakest skill gets the first slot
        chosen: List[Dict] = []
        used = set()
        total = sum(len(v) for v in by_skill.values())
        i = 0
        while len(chosen) < min(count, total) and i < count * len(order) * 2:
            skill = order[i % len(order)]
            i += 1
            pool = [q for q in by_skill[skill] if q["id"] not in used]
            if not pool:
                continue
            target = difficulty or progression.adaptive_difficulty(self.mastery(skill))
            if boss:
                target = min(3, target + 1)
            pool.sort(key=lambda q: (priority(q)[0], abs(q["difficulty"] - target), priority(q)[1], self.rng.random()))
            q = pool[0]
            used.add(q["id"])
            chosen.append(q)
        self.request_refill(skills)
        return chosen

    def request_refill(self, skills: List[str]) -> None:
        if not self.fetcher:
            return
        for skill in skills:
            if self.db.unseen_count(skill) < config.REFILL_THRESHOLD:
                avoid = [q["question"] for q in self.rng.sample(self.db.questions_for([skill]),
                                                                k=min(15, self.db.count_by_skill().get(skill, 0)))]
                self.fetcher.request(skill, progression.adaptive_difficulty(self.mastery(skill)), avoid)

    def absorb_fetched(self) -> List[str]:
        """Store questions the background fetcher finished. Returns log lines."""
        msgs = []
        if not self.fetcher:
            return msgs
        for skill, questions, log in self.fetcher.poll():
            added = self.db.add_questions(questions)
            msgs.append(f"+{added} new {progression.SKILL_LABELS.get(skill, skill)} questions")
            msgs += log
        return msgs

    def sync_all(self) -> int:
        """Ask every configured source for every skill (manual 'SYNC' button)."""
        n = 0
        if not self.fetcher:
            return 0
        for skill in progression.SKILLS:
            n += self.fetcher.request(skill, progression.adaptive_difficulty(self.mastery(skill)),
                                      [q["question"] for q in self.db.questions_for([skill])[:15]])
        return n

    # ---------------- answers ----------------
    def record_answer(self, q: Dict[str, Any], correct: bool, seconds: float, time_limit: float, streak: int,
                      mode: str = "mission") -> int:
        last = self.db.last_attempts().get(q["id"])
        # Recall drills are supposed to repeat questions, so they skip the anti-farming decay.
        repeats = 0 if mode == "recall" or not last else last["count"] + 1
        xp = progression.calculate_xp(q["difficulty"], correct, seconds, time_limit, streak, repeat_count=repeats)
        self.db.record_attempt(q, correct, seconds, ts=time.time(), mode=mode, time_limit=time_limit)
        now = self.now()
        self.db.memory_put(memory.update(self.db.memory_get(q["id"]), q["id"], q["skill"], correct, now,
                                         recall=mode == "recall"))
        self._mastery_cache.pop(q["skill"], None)
        self.player["xp"] += xp
        self.player["answers"] += 1
        self.player["best_streak"] = max(self.player["best_streak"], streak if correct else 0)
        self.save()
        return xp

    # ---------------- memory vault ----------------
    def vault_items(self) -> List[Dict[str, Any]]:
        """All vault items with live retention, weakest first."""
        now = self.now()
        items = []
        for it in self.db.memory_all():
            r = memory.retention(it, now)
            items.append({**it, "retention": r, "level": memory.decay_level(r), "due": memory.is_due(it, now),
                          "stage_name": memory.STAGES[it["stage"]]})
        return sorted(items, key=lambda i: (not i["due"], i["retention"]))

    def vault_due(self, limit: int = 8) -> List[Dict[str, Any]]:
        qs = []
        for it in self.vault_items():
            if not it["due"] or len(qs) >= limit:
                break
            q = self.db.get_question(it["question_id"])
            if q:
                qs.append(q)
        return qs

    def vault_summary(self) -> Dict[str, Any]:
        items = self.vault_items()
        due = sum(1 for i in items if i["due"])
        avg = sum(i["retention"] for i in items) / len(items) if items else 0.0
        by_skill: Dict[str, List[float]] = {}
        for i in items:
            by_skill.setdefault(i["skill"], []).append(i["retention"])
        return {"total": len(items), "due": due, "retention": round(avg, 1),
                "stages": [sum(1 for i in items if i["stage"] == k) for k in range(len(memory.STAGES))],
                "levels": {lv: sum(1 for i in items if i["level"] == lv) for lv in ("FRESH", "DECAYING", "CRITICAL")},
                "skills": {s: round(sum(v) / len(v), 1) for s, v in by_skill.items()}}

    # ---------------- career DNA ----------------
    def dna(self) -> Dict[str, Any]:
        v = self.vault_summary()
        return dna.compute(self.db.all_attempts(), self.masteries(), self.player["campaign"], v["retention"], v["total"])

    # ---------------- squad ----------------
    @property
    def squad(self) -> Dict[str, Any]:
        return self.player["squad"]

    def raid_unlocked(self) -> bool:
        return squad.raid_unlocked(campaign.bosses_defeated(self.player["campaign"]))

    def build_raid(self) -> Dict[str, Any]:
        weights = progression.ROLES[self.player["role"]]["weights"]
        role_skills = [s for s, _ in sorted(weights.items(), key=lambda kv: -kv[1])
                       if s not in ("sql", "debugging", "problem_solving", "communication", "interview")][:2]
        qs, marks, names, members, assist, bonus_time = [], [], [], [], {}, {}
        for k, phase in enumerate(squad.raid_plan(role_skills or ["dsa"])):
            marks.append(len(qs))
            names.append(phase["name"])
            members.append(phase["member"])
            qs += self.pick_questions(phase["skills"], squad.RAID_PER_PHASE, boss=True)
            if phase["member"]:
                assist[k] = 4 + 2 * squad.member_level(self.squad, phase["member"])
            if phase["member"] == "nova":
                bonus_time[k] = 10.0
        return {"questions": qs, "stage_marks": marks, "stage_names": names, "stage_members": members,
                "assist_damage": assist, "bonus_time": bonus_time, "shields": 1, "calm_per_stage": 15,
                "boss_max": squad.RAID_HP}

    def squad_after_run(self, mode: str, won: bool, flawless: bool = False):
        events, bonus = squad.on_player_run(self.squad, mode, won, self.rng)
        if mode == "raid":
            ev2, b2 = squad.on_raid(self.squad, won, flawless)
            events = ev2 + events
            bonus += b2
        self.player["xp"] += bonus
        self.save()
        return events, bonus

"""XP, levels, mastery and career readiness (ported from the original FastAPI engine)."""
from typing import Dict, List, Tuple

SKILLS = ["aptitude", "dsa", "sql", "complexity", "cs_fundamentals",
          "debugging", "problem_solving", "communication", "interview"]

SKILL_LABELS = {
    "aptitude": "Aptitude", "dsa": "DSA", "sql": "SQL", "complexity": "Complexity",
    "cs_fundamentals": "CS Core", "debugging": "Debugging", "problem_solving": "Problem Solving",
    "communication": "Communication", "interview": "Interview",
}

ROLES = {
    "SOFTWARE_DEVELOPER": {
        "label": "Software Developer",
        "blurb": "DSA, debugging and systems. The classic SDE track.",
        "weights": {"dsa": .30, "debugging": .20, "problem_solving": .15, "complexity": .10,
                    "cs_fundamentals": .10, "communication": .10, "sql": .05},
    },
    "DATA_ANALYST": {
        "label": "Data Analyst",
        "blurb": "SQL and aptitude first, with enough DSA to pass the screen.",
        "weights": {"sql": .30, "aptitude": .25, "problem_solving": .15, "dsa": .10,
                    "communication": .10, "cs_fundamentals": .05, "debugging": .05},
    },
    "PRODUCT_ANALYST": {
        "label": "Product Analyst",
        "blurb": "Problem solving, aptitude and communication under pressure.",
        "weights": {"problem_solving": .25, "aptitude": .25, "communication": .25, "sql": .15, "dsa": .10},
    },
}

LEVEL_THRESHOLDS = [0, 500, 1200, 2000, 3000, 4200, 5600, 7200, 9000, 11000]
LEVEL_TITLES = ["Intern Signal", "Code Runner", "Bug Hunter", "Stack Climber", "System Breaker",
                "Data Ghost", "Logic Warden", "Core Architect", "Offer Magnet", "Zero Legend"]

COOLDOWN_CORRECT_H = 24
COOLDOWN_WRONG_H = 6
BASE_MASTERY = 35.0


def calculate_xp(difficulty: int, correct: bool, seconds: float, time_limit: float,
                 streak: int = 1, repeat_count: int = 0) -> int:
    base = {1: 50, 2: 100, 3: 175, 4: 300}.get(difficulty, 50)
    if not correct:
        return max(10, int(base * 0.20))
    speed = 1.0
    if time_limit > 0 and seconds < time_limit * 0.5:
        speed = 1.25
    elif time_limit > 0 and seconds < time_limit * 0.75:
        speed = 1.10
    streak_mult = min(1.30, 1.0 + max(0, streak - 1) * 0.06)
    decay = 1.0 / (1.0 + max(0, repeat_count - 1) * 0.5)   # anti-farming on repeats
    return max(15, int(base * speed * streak_mult * decay))


def calculate_level(xp: int) -> Tuple[int, int, float]:
    """(level, xp_to_next, progress_pct)"""
    for lvl in range(len(LEVEL_THRESHOLDS), 0, -1):
        cur = LEVEL_THRESHOLDS[lvl - 1]
        if xp >= cur:
            nxt = LEVEL_THRESHOLDS[lvl] if lvl < len(LEVEL_THRESHOLDS) else cur + 2500
            pct = min(100.0, (xp - cur) / (nxt - cur) * 100.0)
            return lvl, max(0, nxt - xp), round(pct, 1)
    return 1, LEVEL_THRESHOLDS[1], 0.0


def level_title(level: int) -> str:
    return LEVEL_TITLES[min(level, len(LEVEL_TITLES)) - 1]


def skill_state(mastery: float) -> str:
    if mastery < 40:
        return "CRITICAL"
    if mastery < 60:
        return "WEAK"
    if mastery < 75:
        return "DEVELOPING"
    if mastery < 90:
        return "STRONG"
    return "MASTERED"


def calculate_mastery(history: List[Dict]) -> float:
    """history: newest-first attempts [{correct, difficulty, seconds}].
    Mastery = accuracy*.40 + difficulty*.20 + consistency*.20 + recent*.20, blended with a
    prior while there is little data so one lucky answer doesn't read as 'MASTERED'."""
    n = len(history)
    if n == 0:
        return BASE_MASTERY
    acc = sum(h["correct"] for h in history) / n * 100
    correct_diffs = [h["difficulty"] for h in history if h["correct"]]
    diff_score = (sum(correct_diffs) / len(correct_diffs) / 3 * 100) if correct_diffs else 0
    window = history[:10]
    recent = sum(h["correct"] for h in window) / len(window) * 100
    chunks = [history[i:i + 5] for i in range(0, min(n, 20), 5)]
    rates = [sum(h["correct"] for h in c) / len(c) for c in chunks]
    spread = (max(rates) - min(rates)) * 100 if len(rates) > 1 else 0
    # Being consistently wrong is not a strength: scale consistency by accuracy.
    consistency = (100 - spread) * min(1.0, acc / 60)
    raw = acc * .40 + diff_score * .20 + consistency * .20 + recent * .20
    confidence = min(1.0, n / 12)
    return round(max(5.0, min(100.0, BASE_MASTERY * (1 - confidence) + raw * confidence)), 1)


def adaptive_difficulty(mastery: float) -> int:
    if mastery < 45:
        return 1
    if mastery < 75:
        return 2
    return 3


def career_readiness(role: str, masteries: Dict[str, float]) -> float:
    weights = ROLES.get(role, ROLES["SOFTWARE_DEVELOPER"])["weights"]
    total = sum(weights.values())
    return round(sum(masteries.get(s, BASE_MASTERY) * w for s, w in weights.items()) / total, 1)

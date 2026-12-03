"""Districts, bosses and campaign unlock rules."""
from dataclasses import dataclass
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class District:
    id: str
    name: str
    tagline: str
    skills: Tuple[str, ...]
    color: Tuple[int, int, int]
    pos: Tuple[float, float]           # map position (0-1)
    boss: str
    boss_line: str
    missions_for_boss: int = 2


DISTRICTS: List[District] = [
    District("aptitude", "APTITUDE DISTRICT", "Numbers, ratios, probability, logic.",
             ("aptitude",), (56, 189, 248), (0.16, 0.26), "THE CALCULATOR",
             "Every second you hesitate, I compound."),
    District("tech", "TECH CORE", "Algorithms, Big-O and CS fundamentals.",
             ("dsa", "complexity", "cs_fundamentals"), (255, 107, 53), (0.44, 0.20), "THE BROKEN SERVER",
             "O(n!) is my love language."),
    District("data", "DATA VAULT", "Queries, joins, indexes and transactions.",
             ("sql",), (167, 139, 250), (0.74, 0.28), "THE NULL POINTER",
             "SELECT * FROM your_hopes WHERE exists = NULL."),
    District("debug", "DEBUG SECTOR", "Broken code, system design, trade-offs.",
             ("debugging", "problem_solving"), (250, 204, 21), (0.28, 0.58), "THE SYSTEM FAILURE",
             "It works on my machine."),
    District("human", "HUMAN ZONE", "Teamwork, conflict and stakeholder pressure.",
             ("communication",), (57, 217, 138), (0.64, 0.60), "THE SILENT MANAGER",
             "Per my last email..."),
]

FINAL = District("final", "INTERVIEW ARENA", "The Architect is waiting. One shot at the offer.",
                 ("interview",), (229, 57, 53), (0.46, 0.86), "THE ARCHITECT",
                 "Walk me through your thinking.")

# Not on the map: reached from the Memory Vault and Squad screens.
VAULT = District("vault", "MEMORY VAULT", "Recall fading concepts before they're gone.",
                 ("memory",), (56, 189, 248), (0, 0), "THE FORGETTING CURVE", "Use it or lose it.")
RAID = District("raid", "SQUAD RAID", "Four phases. Your squad has your back.",
                ("squad",), (229, 57, 53), (0, 0), "THE BLACKOUT", "Every system goes dark eventually.")

DISTRICT_BY_ID: Dict[str, District] = {d.id: d for d in DISTRICTS + [FINAL, VAULT, RAID]}
BOSSES_TO_UNLOCK_FINAL = 3

# Final interview stages: (name, skill pool, questions)
FINAL_STAGES = [
    ("TECHNICAL ROUND", ("dsa", "complexity", "cs_fundamentals"), 4),
    ("SYSTEMS & DATA ROUND", ("sql", "debugging", "problem_solving"), 3),
    ("BEHAVIOURAL ROUND", ("communication", "interview"), 3),
]

MISSION_LENGTH = 5
MISSION_PASS = 3
BOSS_HP = 100
BOSS_QUESTIONS = 8
INTEGRITY_MAX = 100


def default_campaign() -> Dict:
    return {d.id: {"missions_cleared": 0, "boss_defeated": False, "boss_attempts": 0} for d in DISTRICTS}


def boss_unlocked(progress: Dict, district_id: str) -> bool:
    d = DISTRICT_BY_ID[district_id]
    return progress[district_id]["missions_cleared"] >= d.missions_for_boss


def bosses_defeated(progress: Dict) -> int:
    return sum(1 for d in DISTRICTS if progress[d.id]["boss_defeated"])


def final_unlocked(progress: Dict) -> bool:
    return bosses_defeated(progress) >= BOSSES_TO_UNLOCK_FINAL


def recommended_district(masteries: Dict[str, float], role_weights: Dict[str, float]) -> str:
    """District holding the role's weakest weighted skill."""
    def need(d: District) -> float:
        return max((role_weights.get(s, 0.02) * (100 - masteries.get(s, 35))) for s in d.skills)
    return max(DISTRICTS, key=need).id

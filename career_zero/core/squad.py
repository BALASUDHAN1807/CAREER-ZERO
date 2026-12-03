"""Squad challenges with three AI squadmates.

The squad shares a team goal (missions cleared by everyone). Your squadmates clear missions
on their own as you play, level up their sync, and back you up in the squad raid against
THE BLACKOUT, where each of them leads one phase and lends an ability.
"""
import random
from typing import Any, Dict, List, Tuple

MEMBERS = [
    {"id": "nova", "callsign": "NOVA", "specialty": "SQL & Data", "skills": ("sql",),
     "color": (167, 139, 250), "activity": 0.55,
     "ability": "INDEX BOOST", "ability_desc": "+10s on every question in her phase",
     "phase": "DATA BREACH", "log": ["patched a slow JOIN", "cleared a Data Vault mission", "normalised a schema"]},
    {"id": "byte", "callsign": "BYTE", "specialty": "Debugging & Systems", "skills": ("debugging", "problem_solving"),
     "color": (250, 204, 21), "activity": 0.5,
     "ability": "HOTFIX", "ability_desc": "Your first wrong answer in the raid costs no integrity",
     "phase": "KERNEL PANIC", "log": ["fixed a race condition", "cleared a Debug Sector mission", "scaled a queue"]},
    {"id": "echo", "callsign": "ECHO", "specialty": "Communication", "skills": ("communication", "interview"),
     "color": (57, 217, 138), "activity": 0.45,
     "ability": "STEADY VOICE", "ability_desc": "-15 stress at the start of every phase",
     "phase": "MORALE COLLAPSE", "log": ["calmed a war-room call", "cleared a Human Zone mission", "ran a mock HR round"]},
]
MEMBER_BY_ID = {m["id"]: m for m in MEMBERS}

RAID_BOSS = "THE BLACKOUT"
RAID_LINE = "Every system goes dark eventually."
RAID_HP = 240
RAID_PER_PHASE = 3
RAID_BONUS_FIRST, RAID_BONUS_REMATCH = 400, 150
GOAL_START, GOAL_STEP, GOAL_BONUS = 20, 5, 250
XP_PER_TEAM_MISSION = 40

ACHIEVEMENTS = {
    "first_goal": ("First Contact", "Complete your first team goal.", 150),
    "carry": ("Carry Mode", "Clear half of a team goal yourself.", 150),
    "raid_down": ("Lights On", f"Defeat {RAID_BOSS}.", 300),
    "flawless_phase": ("Flawless Phase", "Ace every question in one raid phase.", 120),
    "synced": ("Full Sync", "Get every squadmate to sync level 3.", 200),
    "three_goals": ("Unbreakable", "Complete three team goals.", 300),
}


def new_squad(name: str = "ZERO DAY") -> Dict[str, Any]:
    return {"name": name, "xp": 0, "goals_done": 0, "goal_target": GOAL_START,
            "progress": {"player": 0, **{m["id"]: 0 for m in MEMBERS}},
            "members": {m["id"]: {"missions": 0, "status": "STANDBY", "activity": "awaiting orders"} for m in MEMBERS},
            "raid": {"attempts": 0, "wins": 0}, "achievements": [], "log": []}


def level(squad: Dict) -> int:
    return 1 + squad["xp"] // 500


def member_level(squad: Dict, mid: str) -> int:
    return min(5, 1 + squad["members"][mid]["missions"] // 6)


def goal_total(squad: Dict) -> int:
    return sum(squad["progress"].values())


def raid_unlocked(bosses_defeated: int) -> bool:
    return bosses_defeated >= 1


def _log(squad: Dict, text: str, kind: str = "info") -> None:
    squad["log"] = (squad["log"] + [{"text": text, "kind": kind}])[-12:]


def _unlock(squad: Dict, key: str, events: List[Tuple[str, str]]) -> int:
    if key in squad["achievements"]:
        return 0
    squad["achievements"].append(key)
    title, _, xp = ACHIEVEMENTS[key]
    events.append((f"SQUAD ACHIEVEMENT: {title} (+{xp} XP)", "success"))
    _log(squad, f"Achievement unlocked: {title}", "success")
    return xp


def on_player_run(squad: Dict, mode: str, won: bool, rng: random.Random) -> Tuple[List[Tuple[str, str]], int]:
    """Advance the squad after one of your runs. Returns (events, bonus XP for you)."""
    events: List[Tuple[str, str]] = []
    bonus = 0
    if won:
        squad["progress"]["player"] += 1
        squad["xp"] += XP_PER_TEAM_MISSION
    for m in MEMBERS:
        state = squad["members"][m["id"]]
        if rng.random() < m["activity"]:
            state["missions"] += 1
            squad["progress"][m["id"]] += 1
            squad["xp"] += XP_PER_TEAM_MISSION
            state["status"] = "IN MISSION"
            state["activity"] = rng.choice(m["log"])
            events.append((f"{m['callsign']} {state['activity']}", "info"))
            _log(squad, f"{m['callsign']} {state['activity']}")
        else:
            state["status"] = rng.choice(["ONLINE", "STANDBY"])

    if goal_total(squad) >= squad["goal_target"]:
        squad["goals_done"] += 1
        player_share = squad["progress"]["player"] / goal_total(squad)
        bonus += GOAL_BONUS
        events.append((f"TEAM GOAL COMPLETE (+{GOAL_BONUS} XP)", "success"))
        _log(squad, f"Team goal {squad['goal_target']} missions complete", "success")
        bonus += _unlock(squad, "first_goal", events)
        if player_share >= 0.5:
            bonus += _unlock(squad, "carry", events)
        if squad["goals_done"] >= 3:
            bonus += _unlock(squad, "three_goals", events)
        squad["goal_target"] += GOAL_STEP
        squad["progress"] = {k: 0 for k in squad["progress"]}
    if all(member_level(squad, m["id"]) >= 3 for m in MEMBERS):
        bonus += _unlock(squad, "synced", events)
    return events, bonus


def raid_plan(role_skills: List[str]) -> List[Dict[str, Any]]:
    """Four phases: one led by each squadmate, then yours."""
    phases = [{"name": f"{m['callsign']} // {m['phase']}", "skills": list(m["skills"]), "member": m["id"]}
              for m in MEMBERS]
    phases.append({"name": "YOU // CORE OVERRIDE", "skills": role_skills, "member": None})
    return phases


def on_raid(squad: Dict, won: bool, flawless_phase: bool) -> Tuple[List[Tuple[str, str]], int]:
    events: List[Tuple[str, str]] = []
    squad["raid"]["attempts"] += 1
    bonus = 0
    if won:
        bonus = RAID_BONUS_REMATCH if squad["raid"]["wins"] else RAID_BONUS_FIRST
        squad["raid"]["wins"] += 1
        squad["xp"] += 200
        _log(squad, f"{RAID_BOSS} defeated", "success")
        bonus += _unlock(squad, "raid_down", events)
    else:
        _log(squad, f"Raid failed against {RAID_BOSS}", "alert")
    if flawless_phase:
        bonus += _unlock(squad, "flawless_phase", events)
    return events, bonus

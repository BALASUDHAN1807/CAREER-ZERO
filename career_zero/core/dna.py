"""Career DNA: a play-style profile computed from your real answer telemetry."""
import math
from typing import Any, Dict, List, Sequence

MIN_ATTEMPTS = 12
PRESSURE_MODES = ("boss", "raid", "final")

VECTORS = [("speed", "Speed"), ("accuracy", "Accuracy"), ("consistency", "Consistency"),
           ("exploration", "Exploration"), ("risk", "Risk Taking"), ("pressure", "Pressure"),
           ("memory", "Memory"), ("communication", "Communication"), ("technical", "Technical")]

ARCHETYPES = {
    "TECH": ("SYSTEMS ENGINEER", "You win on raw technical depth."),
    "APTITUDE": ("QUANT STRATEGIST", "Numbers and logic are your home turf."),
    "HUMAN": ("TEAM CATALYST", "You read people and situations well."),
    "PRESSURE": ("CLUTCH PERFORMER", "You get sharper when the stakes go up."),
    "MEMORY": ("KNOWLEDGE VAULT", "What you learn, you keep."),
}


# Small helpers instead of the statistics module, which the pygbag web runtime doesn't ship.
def _mean(xs: Sequence[float]) -> float:
    xs = list(xs)
    return sum(xs) / len(xs)


def _pstdev(xs: Sequence[float]) -> float:
    m = _mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / len(xs))


def _clamp(x: float) -> int:
    return int(round(max(0.0, min(100.0, x))))


def compute(attempts: List[Dict[str, Any]], masteries: Dict[str, float], campaign: Dict[str, Dict],
            vault_retention: float, vault_size: int) -> Dict[str, Any]:
    """attempts: oldest-first rows with correct, seconds, time_limit, difficulty, mode, skill."""
    n = len(attempts)
    acc = sum(a["correct"] for a in attempts) / n * 100 if n else 0.0

    ratios = [min(1.0, a["seconds"] / max(1.0, a["time_limit"])) for a in attempts]
    speed = 100 - (_mean(ratios) * 100 if ratios else 50)

    chunks = [attempts[i:i + 5] for i in range(0, n - n % 5, 5)]
    rates = [sum(a["correct"] for a in c) / 5 for c in chunks]
    spread = _pstdev(rates) * 200 if len(rates) >= 2 else 30
    consistency = (100 - spread) * min(1.0, acc / 60)

    skills_tried = {a["skill"] for a in attempts}
    districts_tried = sum(1 for d in campaign.values() if d["missions_cleared"] or d["boss_attempts"])
    exploration = len(skills_tried) / 9 * 60 + districts_tried / max(1, len(campaign)) * 40

    pressure_rows = [a for a in attempts if a["mode"] in PRESSURE_MODES]
    hard = sum(1 for a in attempts if a["difficulty"] >= 3) / n if n else 0
    risk = 25 + (len(pressure_rows) / n * 70 if n else 0) + hard * 60
    if len(pressure_rows) >= 4:
        pressure = sum(a["correct"] for a in pressure_rows) / len(pressure_rows) * 100
    else:
        pressure = acc * 0.8          # not enough boss data yet: assume a small pressure penalty

    recall_rows = [a for a in attempts if a["mode"] == "recall"]
    if len(recall_rows) >= 4:
        memory = 0.6 * (sum(a["correct"] for a in recall_rows) / len(recall_rows) * 100) + 0.4 * vault_retention
    else:
        memory = vault_retention if vault_size else 0

    communication = (masteries.get("communication", 35) * 2 + masteries.get("interview", 35)) / 3
    technical = _mean(masteries.get(s, 35) for s in ("dsa", "sql", "debugging", "complexity",
                                                                 "cs_fundamentals"))
    vectors = {"speed": speed, "accuracy": acc, "consistency": consistency, "exploration": exploration,
               "risk": risk, "pressure": pressure, "memory": memory, "communication": communication,
               "technical": technical}
    vectors = {k: _clamp(v) for k, v in vectors.items()}

    attributes = {
        "TECH": vectors["technical"],
        "APTITUDE": _clamp(masteries.get("aptitude", 35) * 0.7 + masteries.get("problem_solving", 35) * 0.3),
        "HUMAN": vectors["communication"],
        "PRESSURE": _clamp(vectors["pressure"] * 0.75 + vectors["speed"] * 0.25),
        "MEMORY": vectors["memory"],
    }
    top = max(attributes, key=attributes.get)
    low = min(attributes, key=attributes.get)
    archetype, line = ARCHETYPES[top]
    return {"attempts": n, "ready": n >= MIN_ATTEMPTS, "vectors": vectors, "attributes": attributes,
            "archetype": archetype, "top": top, "low": low, "traits": traits(vectors, n, len(pressure_rows)),
            "narrative": f"{line} Your weakest strand is {low}: that is where the next offer is won or lost."}


def traits(v: Dict[str, int], n: int, pressure_n: int) -> List[Dict[str, str]]:
    """Play-style badges. category: STRENGTH | FOCUS | VULNERABILITY | BEHAVIOR"""
    out = []

    def add(tag, title, desc, cat):
        out.append({"tag": tag, "title": title, "description": desc, "category": cat})

    if n < MIN_ATTEMPTS:
        return out
    if v["speed"] >= 65:
        add("FAST", "Fast Solver", "You lock answers in well before the clock runs low.", "STRENGTH")
    elif v["speed"] <= 35:
        add("SLOW", "Deliberate Thinker", "You use most of the clock. Good for accuracy, risky in timed tests.", "BEHAVIOR")
    if v["accuracy"] >= 78:
        add("AIM", "Accuracy Focused", "Most of your answers land. Push harder questions.", "STRENGTH")
    if v["speed"] >= 65 and v["accuracy"] < 55:
        add("RUSH", "Trigger Happy", "Fast but often wrong. Read the full question before answering.", "VULNERABILITY")
    if pressure_n >= 4 and v["pressure"] < v["accuracy"] - 12:
        add("PRESS", "Pressure Vulnerability", "Your accuracy drops in boss fights and interviews.", "VULNERABILITY")
    if pressure_n >= 4 and v["pressure"] >= v["accuracy"] + 5:
        add("CLUTCH", "Clutch Player", "You score better when the stakes are high.", "STRENGTH")
    if v["risk"] >= 65:
        add("RISK", "High Risk Taker", "You seek out bosses and hard questions.", "BEHAVIOR")
    if v["memory"] >= 75:
        add("RETAIN", "Strong Retention", "Concepts stick. Your vault stays fresh.", "STRENGTH")
    elif v["memory"] < 45:
        add("FADE", "Memory Leak", "Concepts fade between sessions. Run Memory Vault recalls.", "FOCUS")
    if v["communication"] >= 72:
        add("TALK", "Diplomatic Communicator", "Strong in teamwork and interview scenarios.", "STRENGTH")
    if v["exploration"] >= 75:
        add("SCOUT", "Meticulous Explorer", "You train across every district instead of grinding one.", "BEHAVIOR")
    elif v["exploration"] < 40:
        add("TUNNEL", "Tunnel Vision", "You stick to a few skills. Placement tests cover them all.", "FOCUS")
    if v["consistency"] >= 75:
        add("STEADY", "Steady Signal", "Your performance barely swings between runs.", "STRENGTH")
    return out

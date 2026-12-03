"""Memory Vault: spaced repetition over the concepts you have actually answered.

Every question you answer becomes a vault item. Its retention follows a forgetting curve
R = exp(-t / S), where the strength S grows each time you recall it on schedule.
The schedule mirrors the original design: Day 1 learn -> Day 2 recall -> Day 4 apply ->
Day 7 boss rematch -> stable.
"""
import math
from typing import Any, Dict, Optional

DAY = 86400.0
STAGES = ["DAY 1: LEARN", "DAY 2: RECALL", "DAY 4: APPLY", "DAY 7: REMATCH", "STABLE"]
INTERVAL_DAYS = [1, 2, 3, 7, 21]          # wait this long after reaching stage i
RELEARN_SECONDS = 10 * 60                 # a forgotten concept comes back after 10 minutes
TARGET_AT_DUE = 0.70                      # retention when an item falls due
STRENGTH_DAYS = [d / math.log(1 / TARGET_AT_DUE) for d in INTERVAL_DAYS]


def retention(item: Dict[str, Any], now: float) -> float:
    """Estimated recall probability, 0-100."""
    elapsed = max(0.0, now - item["last_review"]) / DAY
    if item["next_due"] - item["last_review"] <= RELEARN_SECONDS:
        return 25.0                       # just got it wrong: weak until you relearn it
    return round(100 * math.exp(-elapsed / STRENGTH_DAYS[item["stage"]]), 1)


def decay_level(r: float) -> str:
    if r >= 80:
        return "FRESH"
    if r >= 50:
        return "DECAYING"
    return "CRITICAL"


def is_due(item: Dict[str, Any], now: float) -> bool:
    return now >= item["next_due"]


def update(item: Optional[Dict[str, Any]], qid: str, skill: str, correct: bool, now: float,
           recall: bool) -> Dict[str, Any]:
    """Return the vault item after an answer.

    * New concept: correct -> scheduled for Day 2, wrong -> relearn in 10 minutes.
    * Recall run, or a normal run that meets a due item: correct promotes it a stage,
      wrong drops it back to Day 1.
    * A normal run that meets a not-yet-due item only resets it when you get it wrong.
    """
    if item is None:
        item = {"question_id": qid, "skill": skill, "stage": 0, "next_due": now, "last_review": now,
                "reviews": 0, "lapses": 0}
        if correct:
            item["next_due"] = now + INTERVAL_DAYS[0] * DAY
        else:
            item["lapses"] = 1
            item["next_due"] = now + RELEARN_SECONDS
        return item

    item = dict(item)
    reviewing = recall or is_due(item, now)
    if not correct:
        item.update(stage=0, lapses=item["lapses"] + 1, last_review=now, next_due=now + RELEARN_SECONDS,
                    reviews=item["reviews"] + 1)
    elif reviewing:
        relearning = item["next_due"] - item["last_review"] <= RELEARN_SECONDS
        stage = 0 if relearning else min(len(STAGES) - 1, item["stage"] + 1)
        item.update(stage=stage, last_review=now, next_due=now + INTERVAL_DAYS[stage] * DAY,
                    reviews=item["reviews"] + 1)
    return item

import json
import random
import time
import urllib.parse

import pytest

from career_zero import config
from career_zero.core import campaign, fetchers, progression
from career_zero.core.db import Database
from career_zero.core.engine import GameEngine
from career_zero.core.session import Run


@pytest.fixture
def engine(tmp_path):
    e = GameEngine(Database(tmp_path / "t.db"), rng=random.Random(1))
    e.new_game("tester", "SOFTWARE_DEVELOPER")
    return e


def mcq(i, skill="dsa", diff=1):
    return {"id": f"t:{i}", "skill": skill, "difficulty": diff, "kind": "mcq", "question": f"Question {i}?",
            "options": ["a", "b", "c", "d"], "answer": 2, "explanation": "", "source": "test"}


# ---------------- question bank ----------------
def test_seed_bank_is_valid():
    seeds = json.loads(config.SEED_FILE.read_text(encoding="utf-8"))
    assert len(seeds) >= 200
    assert len({q["id"] for q in seeds}) == len(seeds)
    for q in seeds:
        assert q["skill"] in progression.SKILLS
        assert 1 <= q["difficulty"] <= 3
        if q["kind"] == "mcq":
            assert 0 <= q["answer"] < len(q["options"]) and len(set(q["options"])) == len(q["options"])
        else:
            assert sorted(q["answer"]) == list(range(len(q["options"])))
    # every skill has enough offline questions for a full mission
    for skill in progression.SKILLS:
        assert sum(q["skill"] == skill for q in seeds) >= campaign.MISSION_LENGTH


def test_duplicates_are_skipped_by_content(tmp_path):
    db = Database(tmp_path / "d.db")
    assert db.add_questions([mcq(1)]) == 1
    clone = dict(mcq(1), id="other:1", question="  question 1 ?? ", options=["D", "c", "b", "a"])
    assert db.add_questions([clone]) == 0


# ---------------- selection ----------------
def test_mission_picks_unseen_questions_first(engine):
    seen = set()
    for _ in range(4):
        qs = engine.pick_questions(["aptitude"], 5)
        assert len(qs) == 5
        for q in qs:
            assert q["id"] not in seen
            seen.add(q["id"])
            engine.record_answer(q, True, 5, 30, 1)


def test_cooldown_questions_come_last(tmp_path):
    e = GameEngine(Database(tmp_path / "c.db"))
    e.new_game("x", "DATA_ANALYST")
    e.db.add_questions([mcq(i, "interview_test") for i in range(3)])
    q0 = e.db.questions_for(["interview_test"])[0]
    e.db.record_attempt(q0, True, 3, ts=time.time())
    picked = e.pick_questions(["interview_test"], 2)
    assert q0["id"] not in [q["id"] for q in picked]


def test_adaptive_difficulty_scales_with_mastery():
    assert progression.adaptive_difficulty(30) == 1
    assert progression.adaptive_difficulty(60) == 2
    assert progression.adaptive_difficulty(90) == 3


# ---------------- progression ----------------
def test_xp_rewards_speed_and_punishes_repeats():
    fast = progression.calculate_xp(2, True, 5, 40)
    slow = progression.calculate_xp(2, True, 39, 40)
    assert fast > slow
    assert progression.calculate_xp(2, True, 5, 40, repeat_count=3) < fast
    assert progression.calculate_xp(2, False, 5, 40) == 20


def test_levels():
    assert progression.calculate_level(0)[0] == 1
    assert progression.calculate_level(500)[0] == 2
    assert progression.calculate_level(11000)[0] == 10


def test_mastery_moves_with_performance():
    good = [{"correct": 1, "difficulty": 3, "seconds": 5}] * 15
    bad = [{"correct": 0, "difficulty": 1, "seconds": 30}] * 15
    assert progression.calculate_mastery(good) > 85
    assert progression.calculate_mastery(bad) < 20
    assert progression.calculate_mastery([]) == progression.BASE_MASTERY


# ---------------- runs ----------------
def _run(mode, n=5, **kw):
    qs = [mcq(i, diff=2) for i in range(n)]
    return Run(mode, "tech", qs, rng=random.Random(3), **kw)


def correct_choice(run):
    return run.views[run.index].index(run.current["answer"])


def test_mission_win_and_overload():
    r = _run("mission")
    for _ in range(5):
        r.answer(correct_choice(r), 5)
    assert r.outcome()["won"]

    r = _run("mission")
    while not r.finished:
        r.answer((correct_choice(r) + 1) % 4, 5)
    out = r.outcome()
    assert not out["won"] and out["overloaded"]


def test_boss_dies_when_hp_hits_zero():
    r = _run("boss", n=8)
    while not r.finished:
        r.answer(correct_choice(r), 3)
    assert r.boss_hp == 0 and r.outcome()["won"] and len(r.results) < 8


def test_order_puzzle_checks_sequence():
    q = {"id": "o", "skill": "sql", "difficulty": 1, "kind": "order", "question": "order",
         "options": ["SELECT", "*", "FROM", "t"], "answer": [0, 1, 2, 3]}
    r = Run("mission", "data", [q], rng=random.Random(0))
    view = r.views[0]
    assert view != [0, 1, 2, 3]
    good = [view.index(i) for i in range(4)]
    assert r.check(good) and not r.check(good[::-1])


def test_final_interview_runs_all_questions():
    r = _run("final", n=10, stage_marks=[0, 4, 7], stage_names=["a", "b", "c"])
    while not r.finished:
        r.answer(None, 60)  # time-outs never end the interview early
    assert len(r.results) == 10 and r.final_score() < 60
    assert [s["total"] for s in r.stage_breakdown()] == [4, 3, 3]


def test_campaign_unlocks():
    prog = campaign.default_campaign()
    assert not campaign.boss_unlocked(prog, "tech")
    prog["tech"]["missions_cleared"] = 2
    assert campaign.boss_unlocked(prog, "tech")
    for d in ("tech", "data", "human"):
        prog[d]["boss_defeated"] = True
    assert campaign.final_unlocked(prog)


# ---------------- API parsers ----------------
def test_parse_opentdb():
    q = urllib.parse.quote
    payload = {"response_code": 0, "results": [{
        "category": q("Science: Computers"), "difficulty": "hard", "type": "multiple",
        "question": q("What does &quot;CPU&quot; stand for?"), "correct_answer": q("Central Processing Unit"),
        "incorrect_answers": [q("Central Process Unit"), q("Computer Personal Unit"), q("Central Processor Unit")]}]}
    out = fetchers.parse_opentdb(payload, "cs_fundamentals")
    assert len(out) == 1
    assert out[0]["options"][out[0]["answer"]] == "Central Processing Unit"
    assert out[0]["difficulty"] == 3 and out[0]["source"] == "opentdb"


def test_parse_quizapi_skips_multi_answer():
    items = [
        {"id": 7, "question": "Which SQL clause filters groups?", "category": "SQL", "difficulty": "Easy",
         "multiple_correct_answers": "false",
         "answers": {"answer_a": "WHERE", "answer_b": "HAVING", "answer_c": None, "answer_d": "ORDER BY"},
         "correct_answers": {"answer_a_correct": "false", "answer_b_correct": "true", "answer_d_correct": "false"}},
        {"id": 8, "question": "Pick two", "multiple_correct_answers": "true", "answers": {}, "correct_answers": {}},
    ]
    out = fetchers.parse_quizapi(items, "sql")
    assert len(out) == 1 and out[0]["options"] == ["WHERE", "HAVING", "ORDER BY"] and out[0]["answer"] == 1


def test_parse_quizapi_current_format():
    payload = {"success": True, "meta": {}, "data": [
        {"id": "q1", "text": "What does `ls -a` show?", "type": "MULTIPLE_CHOICE", "difficulty": "EASY",
         "category": "Linux", "explanation": "-a includes dotfiles.",
         "answers": [{"id": "a", "text": "Hidden files too", "isCorrect": True},
                     {"id": "b", "text": "Only folders", "isCorrect": False},
                     {"id": "c", "text": "File sizes", "isCorrect": False}]},
        {"id": "q2", "text": "True or false?", "type": "TRUE_FALSE",
         "answers": [{"text": "True", "isCorrect": True}, {"text": "False", "isCorrect": False}]},
    ]}
    out = fetchers.parse_quizapi(payload, "cs_fundamentals")
    assert len(out) == 1 and out[0]["answer"] == 0 and out[0]["difficulty"] == 1


def test_parse_gemini():
    items = [{"topic": "joins", "difficulty": 2, "question": "Which join keeps all left rows?",
              "options": ["INNER", "LEFT", "CROSS", "SELF"], "answer_index": 1, "explanation": "LEFT keeps them."},
             {"question": "broken", "options": ["a", "a"], "answer_index": 5, "difficulty": 1, "explanation": ""}]
    payload = {"candidates": [{"content": {"parts": [{"text": "```json\n" + json.dumps(items) + "\n```"}]}}]}
    out = fetchers.parse_gemini(payload, "sql")
    assert len(out) == 1 and out[0]["options"][out[0]["answer"]] == "LEFT"


def test_fetch_manager_runs_in_background(monkeypatch):
    monkeypatch.setattr(config, "ONLINE", True)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "fake")
    monkeypatch.setattr(fetchers, "fetch_gemini", lambda skill, **kw: [mcq(99, skill)])
    state = {}
    fm = fetchers.FetchManager(state.get, state.__setitem__)
    assert fm.request("communication")
    assert not fm.request("communication")   # already pending
    deadline = time.time() + 5
    done = []
    while not done and time.time() < deadline:
        done = fm.poll()
        time.sleep(0.01)
    assert done and done[0][1][0]["id"] == "t:99"


def test_fetch_errors_never_crash(monkeypatch):
    monkeypatch.setattr(config, "ONLINE", True)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "fake")

    def boom(*a, **k):
        raise ValueError("bad json")
    monkeypatch.setattr(fetchers, "fetch_gemini", boom)
    fm = fetchers.FetchManager({}.get, lambda k, v: None)
    fm.request("interview")
    deadline = time.time() + 5
    done = []
    while not done and time.time() < deadline:
        done = fm.poll()
        time.sleep(0.01)
    assert done[0][1] == [] and "ValueError" in done[0][2][0]


# ---------------- memory vault ----------------
from career_zero.core import dna, memory, squad  # noqa: E402


def test_vault_schedule_promotes_and_resets():
    t0 = 1_000_000.0
    it = memory.update(None, "q", "dsa", True, t0, recall=False)
    assert it["stage"] == 0 and it["next_due"] == t0 + memory.DAY
    assert not memory.is_due(it, t0 + 3600)
    t1 = t0 + memory.DAY
    assert memory.retention(it, t1) == pytest.approx(70, abs=0.5)      # tuned to ~70% at due time
    it = memory.update(it, "q", "dsa", True, t1, recall=True)
    assert it["stage"] == 1 and it["next_due"] == t1 + 2 * memory.DAY
    it = memory.update(it, "q", "dsa", False, t1 + 3 * memory.DAY, recall=True)
    assert it["stage"] == 0 and it["lapses"] == 1
    assert it["next_due"] - it["last_review"] == memory.RELEARN_SECONDS
    assert memory.decay_level(memory.retention(it, it["last_review"])) == "CRITICAL"


def test_not_due_correct_answer_does_not_promote():
    t0 = 1_000_000.0
    it = memory.update(None, "q", "dsa", True, t0, recall=False)
    again = memory.update(it, "q", "dsa", True, t0 + 60, recall=False)
    assert again["stage"] == 0 and again["next_due"] == it["next_due"]


def test_engine_recall_flow(engine, monkeypatch):
    qs = engine.pick_questions(["sql"], 3)
    for q in qs:
        engine.record_answer(q, True, 5, 30, 1)
    assert engine.vault_summary()["total"] == 3 and engine.vault_due() == []
    monkeypatch.setattr(config, "TIME_SHIFT_DAYS", 1.5)
    due = engine.vault_due()
    assert {q["id"] for q in due} == {q["id"] for q in qs}
    engine.record_answer(due[0], True, 5, 30, 1, mode="recall")
    assert len(engine.vault_due()) == 2


# ---------------- career DNA ----------------
def _attempt(correct, mode="mission", skill="dsa", diff=2, sec=10):
    return {"correct": correct, "mode": mode, "skill": skill, "difficulty": diff, "seconds": sec, "time_limit": 40}


def test_dna_needs_data_then_finds_traits():
    camp = campaign.default_campaign()
    m = {s: 50 for s in progression.SKILLS}
    early = dna.compute([_attempt(1)] * 3, m, camp, 0, 0)
    assert not early["ready"] and early["traits"] == []
    rows = [_attempt(1, sec=5) for _ in range(20)] + [_attempt(0, "boss") for _ in range(6)]
    prof = dna.compute(rows, m, camp, 80, 20)
    tags = {t["tag"] for t in prof["traits"]}
    assert prof["ready"] and "FAST" in tags and "PRESS" in tags
    assert set(prof["attributes"]) == {"TECH", "APTITUDE", "HUMAN", "PRESSURE", "MEMORY"}
    assert all(0 <= v <= 100 for v in prof["vectors"].values())


# ---------------- squad ----------------
def test_squad_goal_completes_and_pays_out():
    sq = squad.new_squad()
    sq["goal_target"] = 4
    rng = random.Random(0)
    total_bonus, events = 0, []
    for _ in range(4):
        ev, b = squad.on_player_run(sq, "mission", True, rng)
        total_bonus += b
        events += ev
    assert sq["goals_done"] == 1 and "first_goal" in sq["achievements"]
    assert total_bonus >= squad.GOAL_BONUS
    assert sq["goal_target"] == 4 + squad.GOAL_STEP


def test_raid_uses_squad_abilities(engine):
    engine.player["campaign"]["tech"]["boss_defeated"] = True
    assert engine.raid_unlocked()
    plan = engine.build_raid()
    run = Run("raid", "raid", plan.pop("questions"), rng=random.Random(2), **plan)
    assert len(run.questions) == 12 and run.boss_hp == squad.RAID_HP
    nova_stage = plan["stage_members"].index("nova")
    assert plan["bonus_time"][nova_stage] == 10.0
    # BYTE: first wrong answer is free
    fb = run.answer((run.views[0].index(run.current["answer"]) + 1) % len(run.views[0]), 5)
    assert fb.shielded and fb.integrity_loss == 0
    fb = run.answer(None, 30)
    assert fb.integrity_loss > 0
    # assists add damage on correct answers
    run2 = Run("raid", "raid", engine.build_raid()["questions"], rng=random.Random(2),
               stage_marks=[0, 3, 6, 9], stage_members=["nova", "byte", "echo", None], assist_damage={0: 6})
    q = run2.current
    fb = run2.answer(run2.views[0].index(q["answer"]) if q["kind"] == "mcq" else
                     [run2.views[0].index(i) for i in q["answer"]], 5)
    assert fb.assist_damage == 6


def test_old_save_gets_squad_and_vault(tmp_path):
    db = Database(tmp_path / "old.db")
    e = GameEngine(db)
    e.new_game("x", "SOFTWARE_DEVELOPER")
    q = e.pick_questions(["dsa"], 1)[0]
    e.record_answer(q, True, 4, 30, 1)
    del e.player["squad"]
    e.save()
    db.conn.execute("DELETE FROM memory")
    db.conn.commit()
    e2 = GameEngine(db)
    assert "squad" in e2.player and e2.vault_summary()["total"] == 1


def test_web_save_survives_reload(tmp_path, monkeypatch):
    import sys
    import types
    from career_zero import webstore

    class FakeStorage(dict):
        def getItem(self, k):
            return self.get(k)

        def setItem(self, k, v):
            self[k] = v

    store = FakeStorage()
    monkeypatch.setitem(sys.modules, "platform", types.SimpleNamespace(window=types.SimpleNamespace(localStorage=store)))
    monkeypatch.setattr(config, "WEB", True)
    path = tmp_path / "web.db"
    e = GameEngine(Database(path))
    e.new_game("webby", "DATA_ANALYST")
    e.db.close()
    assert webstore.persist(path)
    path.unlink()                                    # page reload wipes the file system
    assert webstore.restore(path)
    assert GameEngine(Database(path)).player["name"] == "WEBBY"

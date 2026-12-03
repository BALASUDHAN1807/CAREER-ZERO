"""SQLite storage for the question bank, answer history and player save."""
import hashlib
import json
import re
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS questions (
    id          TEXT PRIMARY KEY,
    qhash       TEXT UNIQUE,
    skill       TEXT NOT NULL,
    topic       TEXT,
    difficulty  INTEGER NOT NULL,
    kind        TEXT NOT NULL,
    title       TEXT,
    question    TEXT NOT NULL,
    options     TEXT NOT NULL,
    answer      TEXT NOT NULL,
    explanation TEXT,
    source      TEXT NOT NULL,
    added_at    REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_q_skill ON questions(skill, difficulty);
CREATE TABLE IF NOT EXISTS attempts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    question_id TEXT NOT NULL,
    skill       TEXT NOT NULL,
    difficulty  INTEGER NOT NULL,
    correct     INTEGER NOT NULL,
    seconds     REAL NOT NULL,
    ts          REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_a_q ON attempts(question_id, ts);
CREATE INDEX IF NOT EXISTS idx_a_skill ON attempts(skill, ts);
CREATE TABLE IF NOT EXISTS memory (
    question_id TEXT PRIMARY KEY,
    skill       TEXT NOT NULL,
    stage       INTEGER NOT NULL,
    next_due    REAL NOT NULL,
    last_review REAL NOT NULL,
    reviews     INTEGER NOT NULL DEFAULT 0,
    lapses      INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_m_due ON memory(next_due);
CREATE TABLE IF NOT EXISTS kv (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def question_hash(q: Dict[str, Any]) -> str:
    """Same question text + same option set => duplicate, whatever the source."""
    key = normalize(q["question"]) + "|" + "|".join(sorted(normalize(o) for o in q["options"]))
    return hashlib.sha1(key.encode("utf-8")).hexdigest()


class Database:
    def __init__(self, path: Path | str):
        self.conn = sqlite3.connect(str(path))
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self._migrate()
        self.conn.commit()

    def _migrate(self) -> None:
        """Add columns introduced after the first release (saves from v3.0 keep working)."""
        cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(attempts)")}
        if "mode" not in cols:
            self.conn.execute("ALTER TABLE attempts ADD COLUMN mode TEXT NOT NULL DEFAULT 'mission'")
        if "time_limit" not in cols:
            self.conn.execute("ALTER TABLE attempts ADD COLUMN time_limit REAL NOT NULL DEFAULT 40")

    def close(self) -> None:
        self.conn.close()

    # ---------------- questions ----------------
    def add_questions(self, questions: Iterable[Dict[str, Any]]) -> int:
        """Insert questions, skipping duplicates by id or by content hash. Returns count added."""
        added = 0
        now = time.time()
        for q in questions:
            cur = self.conn.execute(
                "INSERT OR IGNORE INTO questions (id, qhash, skill, topic, difficulty, kind, title, question,"
                " options, answer, explanation, source, added_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (q["id"], question_hash(q), q["skill"], q.get("topic", ""), int(q["difficulty"]),
                 q.get("kind", "mcq"), q.get("title", ""), q["question"], json.dumps(q["options"]),
                 json.dumps(q["answer"]), q.get("explanation", ""), q.get("source", "seed"), now))
            added += cur.rowcount
        self.conn.commit()
        return added

    @staticmethod
    def _row_to_q(row: sqlite3.Row) -> Dict[str, Any]:
        q = dict(row)
        q["options"] = json.loads(q["options"])
        q["answer"] = json.loads(q["answer"])
        q.pop("qhash", None)
        return q

    def questions_for(self, skills: List[str]) -> List[Dict[str, Any]]:
        marks = ",".join("?" * len(skills))
        rows = self.conn.execute(f"SELECT * FROM questions WHERE skill IN ({marks})", skills).fetchall()
        return [self._row_to_q(r) for r in rows]

    def count_by_skill(self) -> Dict[str, int]:
        rows = self.conn.execute("SELECT skill, COUNT(*) n FROM questions GROUP BY skill").fetchall()
        return {r["skill"]: r["n"] for r in rows}

    def count_by_source(self) -> Dict[str, int]:
        rows = self.conn.execute("SELECT source, COUNT(*) n FROM questions GROUP BY source").fetchall()
        return {r["source"]: r["n"] for r in rows}

    def unseen_count(self, skill: str) -> int:
        return self.conn.execute(
            "SELECT COUNT(*) FROM questions q WHERE skill=? AND NOT EXISTS"
            " (SELECT 1 FROM attempts a WHERE a.question_id=q.id)", (skill,)).fetchone()[0]

    # ---------------- attempts ----------------
    def record_attempt(self, q: Dict[str, Any], correct: bool, seconds: float, ts: Optional[float] = None,
                       mode: str = "mission", time_limit: float = 40.0) -> None:
        self.conn.execute(
            "INSERT INTO attempts (question_id, skill, difficulty, correct, seconds, ts, mode, time_limit)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (q["id"], q["skill"], int(q["difficulty"]), int(correct), float(seconds), ts or time.time(),
             mode, float(time_limit)))
        self.conn.commit()

    def all_attempts(self) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT question_id, skill, difficulty, correct, seconds, ts, mode, time_limit FROM attempts ORDER BY ts"
        ).fetchall()
        return [dict(r) for r in rows]

    def get_question(self, qid: str) -> Optional[Dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM questions WHERE id=?", (qid,)).fetchone()
        return self._row_to_q(row) if row else None

    # ---------------- memory vault ----------------
    def memory_get(self, qid: str) -> Optional[Dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM memory WHERE question_id=?", (qid,)).fetchone()
        return dict(row) if row else None

    def memory_put(self, item: Dict[str, Any]) -> None:
        self.conn.execute(
            "INSERT INTO memory (question_id, skill, stage, next_due, last_review, reviews, lapses)"
            " VALUES (:question_id, :skill, :stage, :next_due, :last_review, :reviews, :lapses)"
            " ON CONFLICT(question_id) DO UPDATE SET stage=excluded.stage, next_due=excluded.next_due,"
            " last_review=excluded.last_review, reviews=excluded.reviews, lapses=excluded.lapses", item)
        self.conn.commit()

    def memory_all(self) -> List[Dict[str, Any]]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM memory").fetchall()]

    def last_attempts(self) -> Dict[str, Dict[str, Any]]:
        """question_id -> {ts, correct, count} for the latest attempt of every question."""
        rows = self.conn.execute(
            "SELECT question_id, MAX(ts) ts, COUNT(*) n,"
            " (SELECT correct FROM attempts b WHERE b.question_id=a.question_id ORDER BY ts DESC LIMIT 1) correct"
            " FROM attempts a GROUP BY question_id").fetchall()
        return {r["question_id"]: {"ts": r["ts"], "count": r["n"], "correct": bool(r["correct"])} for r in rows}

    def skill_history(self, skill: str, limit: int = 200) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT correct, difficulty, seconds, ts FROM attempts WHERE skill=? ORDER BY ts DESC LIMIT ?",
            (skill, limit)).fetchall()
        return [dict(r) for r in rows]

    # ---------------- key/value save ----------------
    def get(self, key: str, default: Any = None) -> Any:
        row = self.conn.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        return json.loads(row["value"]) if row else default

    def set(self, key: str, value: Any) -> None:
        self.conn.execute("INSERT INTO kv (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                          (key, json.dumps(value)))
        self.conn.commit()

    def reset_progress(self) -> None:
        """New game: wipe attempts and the save, keep the (expensive) question bank."""
        self.conn.execute("DELETE FROM attempts")
        self.conn.execute("DELETE FROM memory")
        self.conn.execute("DELETE FROM kv WHERE key != 'opentdb_token'")
        self.conn.commit()

"""Online question sources.

Each fetcher returns a list of questions in the game's format:
    {id, skill, topic, difficulty (1-3), kind="mcq", title, question, options[str], answer(int), explanation, source}

Sources:
  * Open Trivia DB  - free, no key. Computer Science + Mathematics categories.
  * QuizAPI.io      - free key (QUIZAPI_KEY). SQL, Linux, DevOps, Docker, programming.
  * Google Gemini   - your key (GEMINI_API_KEY). Generates placement-style questions for any skill.

All network code uses the standard library only.
"""
import hashlib
import json
import random
import re
import threading
import queue
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, List, Optional

from .. import config

TIMEOUT = 15
USER_AGENT = "CAREER-ZERO/3.0 (+https://github.com/BALASUDHAN1807/CAREER-ZERO)"

SKILL_DESCRIPTIONS = {
    "aptitude": "quantitative aptitude for campus placements: percentages, ratios, time & work, speed & distance, probability, number systems, logical reasoning",
    "dsa": "data structures and algorithms: arrays, strings, hashing, linked lists, stacks, queues, trees, graphs, dynamic programming",
    "sql": "SQL queries and DBMS: SELECT, JOIN, GROUP BY, subqueries, window functions, indexes, normalization, transactions",
    "complexity": "time and space complexity analysis with Big-O notation of code snippets and algorithms",
    "debugging": "finding bugs in short Python, Java, C or JavaScript snippets and predicting their output",
    "problem_solving": "system design basics and engineering problem solving: caching, scaling, queues, trade-offs, estimation, logic puzzles",
    "communication": "workplace communication scenarios for software engineers: teamwork, conflict, feedback, stakeholder management",
    "interview": "technical and HR interview strategy questions for software engineering freshers",
    "cs_fundamentals": "core CS subjects: operating systems, computer networks, OOP, DBMS, security, git",
}


def _get_json(url: str, headers: Optional[Dict[str, str]] = None, data: Optional[bytes] = None) -> Any:
    req = urllib.request.Request(url, data=data, headers={"User-Agent": USER_AGENT, **(headers or {})})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _stable_id(prefix: str, text: str) -> str:
    return f"{prefix}:{hashlib.sha1(text.encode('utf-8')).hexdigest()[:16]}"


def _valid(q: Dict[str, Any]) -> bool:
    opts = q.get("options") or []
    return (bool(q.get("question", "").strip()) and 2 <= len(opts) <= 6
            and len({o.strip().lower() for o in opts}) == len(opts)
            and all(o.strip() for o in opts)
            and isinstance(q.get("answer"), int) and 0 <= q["answer"] < len(opts))


# ============================================================================
# Open Trivia DB
# ============================================================================
OPENTDB_CATEGORIES = {18: "cs_fundamentals", 19: "aptitude"}  # Computers, Mathematics
OPENTDB_DIFF = {"easy": 1, "medium": 2, "hard": 3}


def parse_opentdb(payload: Dict[str, Any], skill: str) -> List[Dict[str, Any]]:
    out = []
    for item in payload.get("results", []):
        un = urllib.parse.unquote
        question = un(item["question"])
        correct = un(item["correct_answer"])
        options = [un(x) for x in item["incorrect_answers"]] + [correct]
        random.shuffle(options)
        q = {"id": _stable_id("opentdb", question), "skill": skill, "topic": un(item.get("category", "")),
             "difficulty": OPENTDB_DIFF.get(item.get("difficulty"), 2), "kind": "mcq",
             "title": "Open Trivia DB", "question": question, "options": options,
             "answer": options.index(correct), "explanation": f"Correct answer: {correct}", "source": "opentdb"}
        if _valid(q):
            out.append(q)
    return out


def fetch_opentdb(skill: str, amount: int = 30, token: Optional[str] = None) -> List[Dict[str, Any]]:
    cats = [c for c, s in OPENTDB_CATEGORIES.items() if s == skill]
    if not cats:
        return []
    params = {"amount": amount, "category": cats[0], "type": "multiple", "encode": "url3986"}
    if token:
        params["token"] = token
    payload = _get_json("https://opentdb.com/api.php?" + urllib.parse.urlencode(params))
    code = payload.get("response_code", 0)
    if code == 1 and amount > 10:          # not enough questions left in this category: ask for fewer
        return fetch_opentdb(skill, 10, token)
    if code == 4:                          # token has seen every question: caller should reset it
        raise TokenExhausted()
    if code not in (0, 1):
        raise FetchError(f"Open Trivia DB response code {code}")
    return parse_opentdb(payload, skill)


def opentdb_new_token() -> Optional[str]:
    try:
        return _get_json("https://opentdb.com/api_token.php?command=request").get("token")
    except Exception:
        return None


# ============================================================================
# QuizAPI.io
# ============================================================================
# Current API: GET /api/v1/questions with "Authorization: Bearer KEY", response {success, data:[...], meta}.
# Each question: {id, text, difficulty, category, explanation, answers:[{text, isCorrect}]}.
# The older list-shaped API ({question, answers{answer_a..}, correct_answers{..}}) is still parsed too.
QUIZAPI_CATEGORIES = {"sql": ["SQL"], "cs_fundamentals": ["Linux", "Docker", "Networking"],
                      "problem_solving": ["DevOps"], "debugging": ["Programming", "JavaScript", "Python"]}
QUIZAPI_DIFF = {"easy": 1, "medium": 2, "hard": 3, "expert": 3}


def _quizapi_item(item: Dict[str, Any]) -> Optional[tuple]:
    """Returns (question, options, answer_index) for either API shape, or None."""
    if isinstance(item.get("answers"), list):                       # current API
        opts = [a for a in item["answers"] if str(a.get("text") or "").strip()]
        correct = [i for i, a in enumerate(opts) if a.get("isCorrect") is True]
        if len(correct) != 1:
            return None
        return str(item.get("text") or "").strip(), [str(a["text"]).strip() for a in opts], correct[0]
    if str(item.get("multiple_correct_answers", "false")).lower() == "true":   # legacy API
        return None
    answers = item.get("answers") or {}
    flags = item.get("correct_answers") or {}
    options, answer = [], None
    for key in sorted(answers):
        text = answers[key]
        if not text:
            continue
        if str(flags.get(f"{key}_correct", "false")).lower() == "true":
            answer = len(options)
        options.append(str(text).strip())
    if answer is None:
        return None
    return str(item.get("question") or "").strip(), options, answer


def parse_quizapi(payload: Any, skill: str) -> List[Dict[str, Any]]:
    items = payload.get("data", []) if isinstance(payload, dict) else payload
    out = []
    for item in items or []:
        if str(item.get("type", "MULTIPLE_CHOICE")).upper() not in ("MULTIPLE_CHOICE", "MULTIPLE"):
            continue
        parsed = _quizapi_item(item)
        if not parsed:
            continue
        question, options, answer = parsed
        q = {"id": f"quizapi:{item.get('id')}", "skill": skill, "topic": item.get("category") or "",
             "difficulty": QUIZAPI_DIFF.get(str(item.get("difficulty", "")).lower(), 2), "kind": "mcq",
             "title": f"QuizAPI // {item.get('category') or 'Tech'}", "question": question,
             "options": options, "answer": answer, "explanation": item.get("explanation") or "", "source": "quizapi"}
        if _valid(q):
            out.append(q)
    return out


def fetch_quizapi(skill: str, limit: int = 20) -> List[Dict[str, Any]]:
    if not config.QUIZAPI_KEY or skill not in QUIZAPI_CATEGORIES:
        return []
    category = random.choice(QUIZAPI_CATEGORIES[skill])
    headers = {"Authorization": f"Bearer {config.QUIZAPI_KEY}", "X-Api-Key": config.QUIZAPI_KEY}
    base = {"type": "MULTIPLE_CHOICE", "limit": limit, "random": "true"}
    for extra in ({"category": category}, {"tags": category.lower()}):   # category names vary: fall back to tags
        payload = _get_json(config.QUIZAPI_URL + "?" + urllib.parse.urlencode({**base, **extra}), headers=headers)
        if isinstance(payload, dict) and payload.get("success") is False:
            raise FetchError(str(payload.get("error") or payload.get("message") or payload)[:120])
        got = parse_quizapi(payload, skill)
        if got:
            return got
    return []


# ============================================================================
# Google Gemini (generated questions)
# ============================================================================
GEMINI_SCHEMA = {
    "type": "ARRAY",
    "items": {
        "type": "OBJECT",
        "properties": {
            "topic": {"type": "STRING"},
            "difficulty": {"type": "INTEGER"},
            "question": {"type": "STRING"},
            "options": {"type": "ARRAY", "items": {"type": "STRING"}},
            "answer_index": {"type": "INTEGER"},
            "explanation": {"type": "STRING"},
        },
        "required": ["question", "options", "answer_index", "explanation", "difficulty"],
    },
}


def gemini_prompt(skill: str, count: int, difficulty: int, avoid: List[str]) -> str:
    level = {1: "easy", 2: "medium", 3: "hard"}[difficulty]
    avoid_txt = "\n".join(f"- {a[:90]}" for a in avoid[:15])
    return (
        f"Write {count} original multiple-choice questions on {SKILL_DESCRIPTIONS[skill]}.\n"
        f"Level: {level} (difficulty={difficulty}), suitable for Indian campus placement tests and interviews.\n"
        "Rules: exactly 4 options each, exactly one correct option, options under 80 characters, "
        "question under 300 characters, a one-sentence explanation. Code snippets may use \\n for new lines. "
        "Double-check every answer is correct.\n"
        + (f"Do not repeat these existing questions:\n{avoid_txt}\n" if avoid else "")
    )


def parse_gemini(payload: Dict[str, Any], skill: str) -> List[Dict[str, Any]]:
    try:
        text = payload["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError):
        raise FetchError("Gemini returned no content")
    text = re.sub(r"^```(?:json)?|```$", "", text.strip()).strip()
    items = json.loads(text)
    out = []
    for item in items:
        options = [str(o).strip() for o in item.get("options", [])]
        q = {"id": _stable_id("gemini", item.get("question", "")), "skill": skill,
             "topic": item.get("topic", ""), "difficulty": max(1, min(3, int(item.get("difficulty", 2)))),
             "kind": "mcq", "title": "AI Generated", "question": str(item.get("question", "")).strip(),
             "options": options, "answer": int(item.get("answer_index", -1)),
             "explanation": str(item.get("explanation", "")).strip(), "source": "gemini"}
        if _valid(q) and len(options) == 4:
            out.append(q)
    return out


def fetch_gemini(skill: str, count: int = 10, difficulty: int = 2, avoid: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    if not config.GEMINI_API_KEY:
        return []
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{config.GEMINI_MODEL}:generateContent"
    body = {
        "contents": [{"parts": [{"text": gemini_prompt(skill, count, difficulty, avoid or [])}]}],
        "generationConfig": {"responseMimeType": "application/json", "responseSchema": GEMINI_SCHEMA,
                             "temperature": 0.9},
    }
    payload = _get_json(url, headers={"Content-Type": "application/json", "x-goog-api-key": config.GEMINI_API_KEY},
                        data=json.dumps(body).encode("utf-8"))
    return parse_gemini(payload, skill)


# ============================================================================
# Background fetch manager
# ============================================================================
class FetchError(Exception):
    pass


class TokenExhausted(FetchError):
    pass


def sources_for(skill: str) -> List[str]:
    """Which configured online sources can supply questions for this skill."""
    found = []
    if config.OPENTDB_ENABLED and skill in OPENTDB_CATEGORIES.values():
        found.append("opentdb")
    if config.QUIZAPI_KEY and skill in QUIZAPI_CATEGORIES:
        found.append("quizapi")
    if config.GEMINI_API_KEY:
        found.append("gemini")
    return found


class FetchManager:
    """Runs network fetches on a worker thread. The game loop calls poll() every frame and
    stores results on the main thread (SQLite connections stay single-threaded)."""

    def __init__(self, get_state: Callable[[str, Any], Any], set_state: Callable[[str, Any], None]):
        self.jobs: "queue.Queue[tuple]" = queue.Queue()
        self.results: "queue.Queue[tuple]" = queue.Queue()
        self.get_state, self.set_state = get_state, set_state
        self.pending: set = set()
        self.log: List[str] = []
        self._token = get_state("opentdb_token", None)
        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()

    @property
    def busy(self) -> bool:
        return bool(self.pending)

    def request(self, skill: str, difficulty: int = 2, avoid: Optional[List[str]] = None) -> bool:
        if not config.ONLINE or skill in self.pending or not sources_for(skill):
            return False
        self.pending.add(skill)
        self.jobs.put((skill, difficulty, avoid or []))
        return True

    def poll(self) -> List[tuple]:
        """Returns [(skill, questions, messages)] that finished since the last call."""
        done = []
        while True:
            try:
                skill, questions, msgs, token = self.results.get_nowait()
            except queue.Empty:
                break
            self.pending.discard(skill)
            if token != self._token:
                self._token = token
                self.set_state("opentdb_token", token)
            self.log = (self.log + msgs)[-8:]
            done.append((skill, questions, msgs))
        return done

    def _worker(self) -> None:
        while True:
            skill, difficulty, avoid = self.jobs.get()
            questions, msgs = [], []
            for source in sources_for(skill):
                try:
                    if source == "opentdb":
                        if not self._token:
                            self._token = opentdb_new_token()
                        try:
                            got = fetch_opentdb(skill, token=self._token)
                        except TokenExhausted:
                            self._token = opentdb_new_token()
                            got = fetch_opentdb(skill, token=self._token)
                    elif source == "quizapi":
                        got = fetch_quizapi(skill)
                    else:
                        got = fetch_gemini(skill, difficulty=difficulty, avoid=avoid)
                    questions += got
                    msgs.append(f"{source}: +{len(got)} {skill}")
                except urllib.error.HTTPError as e:
                    msgs.append(f"{source}: HTTP {e.code} {e.reason}"[:70])
                except (urllib.error.URLError, TimeoutError, OSError) as e:
                    msgs.append(f"{source}: offline ({getattr(e, 'reason', e)})"[:70])
                except Exception as e:  # bad payloads must never crash the game
                    msgs.append(f"{source}: {type(e).__name__}: {e}"[:70])
            self.results.put((skill, questions, msgs, self._token))

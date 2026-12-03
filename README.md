# CAREER//ZERO

> An adaptive, cyberpunk-styled **placement-prep survival game**, written entirely in **Python** with **Pygame**.

Train for campus placements by fighting your way through five districts (Aptitude, DSA, SQL, Debugging,
Communication), beating their bosses, and finally facing **THE ARCHITECT** in a three-round mock interview.
The game tracks your mastery of every skill, adapts question difficulty to you, never repeats questions too soon,
and **keeps pulling new questions from live APIs** while you play.

## Play

- **In your browser:** https://balasudhan1807.github.io/CAREER-ZERO/ (click once to start, which also enables sound)
- **Download (full version with live API questions):** [latest release](https://github.com/BALASUDHAN1807/CAREER-ZERO/releases/latest) for Windows, macOS and Linux

The web build runs the same game with the built-in question bank. Browsers don't allow the background
fetching that pulls live questions, so for that use a download or run from source.

> The apps aren't code-signed. On Windows click **More info → Run anyway**. On macOS right-click the app and choose **Open**.

![Campaign map](docs/screenshots/map.png)

| Boss battle | Career DNA |
|---|---|
| ![Boss battle](docs/screenshots/boss.png) | ![Career DNA](docs/screenshots/dna.png) |

| Squad HQ | Memory Vault |
|---|---|
| ![Squad](docs/screenshots/squad.png) | ![Memory Vault](docs/screenshots/vault.png) |

---

## Features

- **Campaign map**: 5 districts plus the Interview Arena. Clear 2 missions to unlock a district boss, and beat 3 bosses to unlock the final interview.
- **Three run types**
  - *Mission*: 5 questions, get 3 right to clear.
  - *Boss battle*: drain the boss's 100 HP within 8 questions. Fast answers and streaks hit harder.
  - *Final interview*: Technical → Systems & Data → Behavioural rounds. 60+ gets you shortlisted, 80+ gets the offer.
- **C.O.R.E. stress meter**: wrong or slow answers raise stress and the screen glitches. At 100% the run collapses. There's no game over, though: you get a recovery plan for your weakest skills instead.
- **Adaptive engine**: per-skill mastery (accuracy, difficulty, consistency and recent form), with difficulty matched to your level. Unseen questions come first, and answered ones go on a cooldown (24h if you got them right, 6h if wrong).
- **Career DNA**: a play-style profile built from your real answers. Nine telemetry vectors (speed, accuracy, consistency, exploration, risk taking, pressure, memory, communication, technical) on a radar chart, five DNA strands, an archetype, and traits like *Fast Solver*, *Pressure Vulnerability* or *Tunnel Vision*.
- **Squad challenges**: you lead squad ZERO DAY with three AI squadmates (NOVA, BYTE, ECHO). They clear missions on their own as you play, toward a shared team goal. Their sync level goes up as they do.
  - *Squad raid* against **THE BLACKOUT**: 4 phases, each led by a squadmate who adds assist damage and an ability. NOVA gives +10s per question, BYTE's Hotfix makes your first mistake free, and ECHO's Steady Voice lowers stress at the start of every phase.
  - Six squad achievements.
- **Memory Vault**: spaced repetition over every concept you answer. Retention fades on a forgetting curve, following the schedule Day 1 learn → Day 2 recall → Day 4 apply → Day 7 rematch → stable. *Recall drills* bring back fading concepts, and getting one wrong sends it back to Day 1.
- **Three target roles** (Software Developer, Data Analyst, Product Analyst). Each one weights the skills differently in your career-readiness score.
- **XP, levels and streaks**, with speed bonuses and anti-farming decay on repeated questions.
- **Two question types**: multiple choice, and order puzzles (arrange code or SQL blocks).
- Procedural sound effects, particles, screen shake and CRT scanlines. No asset files at all.
- Everything is saved locally in SQLite.

## Question sources

| Source | Key needed | Skills it feeds |
|---|---|---|
| Built-in bank (222 questions) | No, works offline | All 9 skills |
| [Open Trivia DB](https://opentdb.com) | No | CS fundamentals, Aptitude (maths) |
| [QuizAPI.io](https://quizapi.io) | Free key | SQL, Linux/Docker, DevOps, programming |
| [Google Gemini](https://aistudio.google.com/apikey) | Free key | **Any skill**, generates fresh placement-style questions |

When a skill's pool of unseen questions runs low, the game fetches more in a background thread. You can also press
**SYNC** on the map. New questions are validated, de-duplicated by content, and stored, so your bank keeps growing.
If you're offline, the game simply uses what it has.

## Getting started

Requires **Python 3.10+**.

```bash
git clone https://github.com/BALASUDHAN1807/CAREER-ZERO.git
cd CAREER-ZERO
pip install -r requirements.txt
python main.py
```

### Optional: enable more question sources

```bash
cp .env.example .env      # Windows: copy .env.example .env
```

Then add your keys to `.env`:

```env
GEMINI_API_KEY=your-gemini-key
QUIZAPI_KEY=your-quizapi-key
```

## Building

```bash
# Desktop app (output in dist/)
pip install pyinstaller
python tools/build_desktop.py

# Web build (output in build/web-src/build/web)
pip install pygbag
mkdir -p build/web-src && cp -r main.py career_zero build/web-src/
python -m pygbag --build build/web-src
```

GitHub Actions does both automatically. Every push to `main` runs the tests and redeploys the web build to
GitHub Pages, and pushing a tag like `v3.1.0` builds the Windows, macOS and Linux apps and attaches them to a release.

## Controls

| Key | Action |
|---|---|
| `A`–`D` or `1`–`4` | Answer |
| `1`–`4`, `Backspace`, `Enter` | Order puzzles: pick, undo, submit |
| `Space` / `Enter` | Continue |
| `1`–`6`, arrows or mouse | Pick a district on the map |
| `Enter` / `B` | Start mission / fight boss |
| `D` / `Q` / `V` | Career DNA / Squad HQ / Memory Vault |
| `P` / `S` | Profile / sync questions |
| `Esc` | Back / abort run |
| `F11` | Fullscreen |

## Project structure

```
career_zero/
├── app.py            # Main loop, scene switching, toasts
├── config.py         # Paths, .env loading, API settings
├── core/             # Game logic (no Pygame, fully unit-tested)
│   ├── db.py         # SQLite: questions, attempts, save data
│   ├── engine.py     # Adaptive no-repeat question selection, XP, mastery
│   ├── fetchers.py   # Open Trivia DB / QuizAPI / Gemini + background fetch thread
│   ├── progression.py# XP, levels, mastery, roles, readiness
│   ├── campaign.py   # Districts, bosses, unlock rules
│   ├── session.py    # Rules for missions, bosses, raids, recall drills, interview
│   ├── dna.py        # Career DNA vectors, strands, traits
│   ├── squad.py      # AI squadmates, team goals, raid plan, achievements
│   └── memory.py     # Memory Vault spaced-repetition schedule
├── scenes/           # Title, setup, map, run, results, profile, DNA, squad, vault screens
├── ui/               # Theme/drawing helpers, widgets, procedural audio
└── data/questions.json
tests/test_core.py    # pytest suite
```

## Tests

```bash
pip install pytest
python -m pytest
```

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | | Enables AI-generated questions |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Gemini model to use |
| `QUIZAPI_KEY` | | Enables QuizAPI.io |
| `OPENTDB_ENABLED` | `1` | Set `0` to turn off Open Trivia DB |
| `CAREER_ZERO_OFFLINE` | `0` | Set `1` to never use the network |
| `CAREER_ZERO_SOUND` | `1` | Set `0` to mute |
| `CAREER_ZERO_SAVE_DIR` | `~/.career_zero` | Where the save database lives |
| `CAREER_ZERO_TIME_SHIFT_DAYS` | `0` | Move the game clock forward to test memory decay |

## License

MIT

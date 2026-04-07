# Chess Tutor

A chess tutor built in a single session as an MVP — from blank file to deployed, gVisor-sandboxed, security-audited app. The point wasn't the chess; it was running the full production process end to end in one go.

---

## What it is

An interactive chess tutor that plays against you, analyses your moves in real time, and coaches you on what you're doing wrong. GPT-4o-mini drives the coaching commentary. Stockfish handles the engine play and move evaluation.

**Stack:**
- FastAPI backend, async throughout
- Stockfish via `python-chess` for engine evaluation and legal move validation
- GPT-4o-mini agent loop with tool use (position analysis, game history lookup, opening identification)
- 3-layer memory system: current game state, session history, long-term patterns
- Vanilla JS frontend — no build step, mobile-first, PWA installable
- SQLite for game persistence
- gVisor (`runsc`) container runtime for sandboxed deployment

---

## The process

This was built as a demonstration of the full production pipeline compressed into a single session:

1. **Build** — FastAPI server, chess engine wrapper, agent loop, tools, DB layer, frontend
2. **Deploy** — Docker container, gVisor runtime, health checks, volume mounts for live reload
3. **Security audit** — Drone agent dispatched to review all 9 source files; found 19 issues (3 Critical, 5 High, 7 Medium, 4 Low)
4. **Remediation** — Critical issues addressed, audit findings documented

The security audit is included in the repo (`security-audit.md`) — not sanitised. It shows the real findings from a fresh build: broken rate limiter, unauthenticated endpoints, missing input validation. These are the expected outputs of an MVP pass, not a finished product.

The intent is to show the loop working: build → ship → audit → fix, in a single compressed run. The chess app is incidental.

---

## Features

| Feature | Detail |
|---------|--------|
| Live move commentary | GPT-4o-mini explains each move after you play it |
| Engine evaluation | Stockfish eval bar, material count, position assessment |
| Opening detection | Identifies openings from move sequence |
| Game history | SQLite-persisted games, query via natural language |
| 3-layer memory | Current game + session context + long-term pattern tracking |
| Tool use | Agent has `analyse_position`, `get_opening_name`, `query_game_history` tools |
| Rate limiting | slowapi on `/api/chat`, Stockfish endpoint protection |
| gVisor runtime | Non-root container, kernel syscall sandboxing |
| PWA | Installable, works offline for board interaction |

---

## Project structure

```
chess-tutor/
├── server.py          # FastAPI — routes, game state, SSE streaming
├── engine.py          # Stockfish wrapper — eval, legal moves, position analysis
├── agent.py           # GPT-4o-mini agent loop — coaching commentary
├── tools.py           # Agent tools — position analysis, game history, opening lookup
├── db.py              # SQLite — game persistence, move batch writes
├── memory.py          # 3-layer memory — current game / session / long-term
├── dispatch_review.py # Dispatch security review task to Drone agent
├── Dockerfile
├── docker-compose.yml          # Standard deployment
├── docker-compose.gvisor.yml   # gVisor sandboxed deployment
├── security-audit.md           # Full audit report — 19 findings
├── static/
│   ├── index.html     # PWA shell
│   ├── app.js         # ~600 line SPA — board, SSE, eval bar, move history
│   ├── style.css      # Mobile-first responsive layout
│   └── sw.js          # Service worker
└── training/
    ├── openings.json          # Opening name lookup
    ├── principles.md          # Chess principles injected into system prompt
    ├── tactics_patterns.md    # Tactical pattern reference
    └── endgame_basics.md      # Endgame reference
```

---

## Run

```bash
cp .env.example .env
# Add OPENAI_API_KEY to .env

# Standard
docker compose up -d

# gVisor (requires runsc installed)
docker compose -f docker-compose.gvisor.yml up -d
```

App runs on `http://localhost:8101`.

---

## Security audit

The full audit report is in [`security-audit.md`](security-audit.md). Top findings from a fresh build:

| Severity | Finding |
|----------|---------|
| Critical | Rate limit handler returns string not Response — limiter silently non-functional |
| Critical | `/api/game/move` triggers 2–3 Stockfish evals with no rate limit — DoS surface |
| Critical | `APP_SECRET` optional by default — all endpoints unauthenticated |
| High | Stockfish process not restarted on crash — engine silently dead until container restart |
| High | Global game singleton not thread-safe under concurrent requests |

The audit was dispatched via `dispatch_review.py` — a script that sends all 9 source files to a Drone agent for analysis. The agent reads the code, identifies issues, and writes a structured report. That's the same peer review loop used in the [GIS mapping demo](https://github.com/mrodger/Container-GIS-mapping).

---

## What's not here

This is an MVP, not a finished product:

- No multi-game support (one game at a time per server instance)
- No user authentication beyond the optional `APP_SECRET` header
- No pawn promotion dialog (auto-promotes to queen)
- No WebSocket — SSE only
- Stockfish depth fixed, not adaptive to player skill
- The rate limiter is broken (C1 in the audit) and needs the fix in the audit report applied

---

## Environment

```env
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini   # or gpt-4o
DEFAULT_SKILL=10            # Stockfish skill level 0-20
APP_SECRET=                 # Optional bearer token; empty = no auth
ALLOWED_ORIGINS=            # Comma-separated; defaults to localhost
```

---

## License

MIT

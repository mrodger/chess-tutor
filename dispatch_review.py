#!/usr/bin/env python3
"""Dispatch a code review task to the drone."""
import json
import urllib.request
import urllib.error

FILES = [
    "./server.py",
    "./engine.py",
    "./agent.py",
    "./tools.py",
    "./db.py",
    "./memory.py",
    "./static/app.js",
    "./static/index.html",
    "./static/style.css",
]

code_sections = []
for path in FILES:
    name = path.split("/")[-1] if "/" in path else path
    if "static/" in path:
        name = "static/" + name
    lang = "js" if name.endswith(".js") else "css" if name.endswith(".css") else "html" if name.endswith(".html") else "python"
    with open(path) as f:
        content = f.read()
    code_sections.append(f"### {name}\n```{lang}\n{content}\n```")

code_block = "\n\n".join(code_sections)

instructions = f"""You are conducting a thorough code review of a chess tutor application built with FastAPI (Python), OpenAI agent loop, Stockfish chess engine, and a mobile-first vanilla JS frontend.

## Codebase

{code_block}

## Review Objectives

1. **Correctness bugs** — logic errors, edge cases, race conditions
2. **Security issues** — injection risks, data exposure, unvalidated inputs
3. **Performance** — inefficient patterns, blocking calls in async context, memory leaks
4. **Code quality** — duplication, unclear naming, missing error handling, anti-patterns
5. **Architecture** — coupling, separation of concerns, scalability concerns
6. **Refactor suggestions** — concrete, actionable improvements with example code

## Specific focus areas

- `server.py`: Global `game` singleton — is one-game-at-a-time correct for single-user local app? Move eval loss calculation for Black. Finalize_game PGN construction. Missing concurrency protections.
- `engine.py`: Async engine lifecycle, single engine instance robustness, what happens if engine crashes mid-game?
- `agent.py`: System prompt injection of game state, MAX_TURNS safety, tool error propagation
- `tools.py`: Whitelist URL check robustness (subdomain edge cases, URL encoding), SQL injection surface in query_games despite the SELECT-only check
- `db.py`: save_moves_batch pattern, async connection management (new connection per call vs pool)
- `memory.py`: update_current_game overwrites vs append-only tension, thread safety, no locking
- `static/app.js`: chess.js ESM CDN dependency (fails offline), eval bar % calculation, SSE stream parsing robustness, no pawn promotion dialog, move history tracking from server FEN diff

## Output format

Write a structured Markdown report and save it to `/workspace/chess-tutor-code-review.md`.

Structure:
# Chess Tutor — Code Review Report
Date: 2026-04-07

## Executive Summary

## Critical Issues

## High Priority

## Medium Priority

## Low Priority / Suggestions

## Refactor Recommendations
(with example code snippets where helpful)

## Positive Observations

Be specific — reference file names and line concepts. Include example refactor snippets for the most important recommendations.
"""

body = {
    "description": "Chess Tutor — full code review (backend + frontend, 9 files)",
    "instructions": instructions,
    "model": "sonnet",
    "maxTurns": 40,
}

data = json.dumps(body).encode()
req = urllib.request.Request(
    "http://127.0.0.1:3010/task",
    data=data,
    headers={"Content-Type": "application/json"},
    method="POST",
)
try:
    with urllib.request.urlopen(req, timeout=15) as resp:
        result = json.loads(resp.read())
        print("task_id:", result.get("taskId") or result.get("id"))
        print("status:", result.get("status"))
except urllib.error.HTTPError as e:
    print("HTTP error:", e.code, e.read())
except Exception as e:
    print("Error:", e)

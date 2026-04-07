"""Agent tool definitions and execution."""
import ipaddress
import json
import socket
from urllib.parse import urlparse

import httpx

import memory
from db import query_games_sql

WHITELISTED_DOMAINS = frozenset([
    "lichess.org",
    "chess.com",
    "chessgames.com",
    "chesstempo.com",
])

# Shared game state reference (set by server.py each turn)
_game_state: dict = {}


def _is_safe_host(hostname: str) -> bool:
    try:
        ip = ipaddress.ip_address(socket.gethostbyname(hostname))
        return not (ip.is_private or ip.is_loopback or ip.is_link_local)
    except Exception:
        return False


def set_game_state(state: dict):
    global _game_state
    _game_state = state


def get_tool_definitions() -> list[dict]:
    return [
        {
            "type": "function",
            "function": {
                "name": "read_memory",
                "description": (
                    "Read one of the three memory layers:\n"
                    "- 'current': the game in progress (FEN, moves, notes)\n"
                    "- 'recent': summaries of the last ~10 games\n"
                    "- 'long_term': the player's long-term profile and training focus"
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "layer": {
                            "type": "string",
                            "enum": ["current", "recent", "long_term"],
                        }
                    },
                    "required": ["layer"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "append_memory",
                "description": (
                    "Append a note to a memory layer. APPEND ONLY — never removes or overwrites data. "
                    "Use 'recent' after each game. Use 'long_term' to update the player profile."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "layer": {
                            "type": "string",
                            "enum": ["current", "recent", "long_term"],
                        },
                        "content": {
                            "type": "string",
                            "description": "Markdown content to append",
                        },
                    },
                    "required": ["layer", "content"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "query_games",
                "description": (
                    "Run a read-only SELECT query on the games database.\n"
                    "Tables:\n"
                    "  games(id, pgn, result, player_color, difficulty, opening_name, "
                    "opening_eco, blunders, mistakes, inaccuracies, moves_count, "
                    "duration_seconds, created_at)\n"
                    "  moves(game_id, move_num, half_move, move_san, move_uci, "
                    "fen_before, eval_cp, classification, played_by)"
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "sql": {
                            "type": "string",
                            "description": "A SELECT query",
                        }
                    },
                    "required": ["sql"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_current_position",
                "description": "Get the current board FEN, move history, and game status.",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "fetch_web",
                "description": (
                    "Fetch content from an approved chess website. "
                    "APPROVED DOMAINS (no permission needed): "
                    "lichess.org, chess.com, chessgames.com, chesstempo.com. "
                    "ANY other domain is blocked. Do not attempt to access blocked URLs."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "url": {
                            "type": "string",
                            "description": "Full URL to fetch (must be on the approved list)",
                        },
                        "reason": {
                            "type": "string",
                            "description": "Brief explanation of why this resource is needed",
                        },
                    },
                    "required": ["url", "reason"],
                },
            },
        },
    ]


async def execute_tool(name: str, args: dict) -> str:
    if name == "read_memory":
        try:
            return memory.read_memory(args["layer"])
        except ValueError as e:
            return f"Error: {e}"

    if name == "append_memory":
        try:
            return await memory.append_memory(args["layer"], args["content"])
        except ValueError as e:
            return f"Error: {e}"

    if name == "query_games":
        try:
            rows = await query_games_sql(args["sql"])
            if not rows:
                return "No results."
            return json.dumps(rows[:20], indent=2, default=str)
        except ValueError as e:
            return f"Error: {e}"
        except Exception as e:
            return f"Query error: {e}"

    if name == "get_current_position":
        if not _game_state:
            return "No game in progress."
        return json.dumps(
            {
                "fen": _game_state.get("fen"),
                "pgn": _game_state.get("pgn"),
                "turn": _game_state.get("turn"),
                "player_color": _game_state.get("player_color"),
                "is_check": _game_state.get("is_check"),
                "is_game_over": _game_state.get("is_game_over"),
                "result": _game_state.get("result"),
            },
            indent=2,
        )

    if name == "fetch_web":
        url = args.get("url", "")
        parsed = urlparse(url)
        domain = parsed.netloc.lower().removeprefix("www.")

        allowed = any(
            domain == d or domain.endswith("." + d) for d in WHITELISTED_DOMAINS
        )
        if not allowed:
            return (
                f"ACCESS DENIED: '{domain}' is not on the approved whitelist.\n"
                f"Approved domains: {', '.join(sorted(WHITELISTED_DOMAINS))}\n"
                f"Tell the user if you need access to a different source."
            )

        if not _is_safe_host(parsed.hostname or ""):
            return "ACCESS DENIED: Host resolves to a private/internal address."

        MAX_BYTES = 65_536
        try:
            async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:
                async with client.stream(
                    "GET", url, headers={"User-Agent": "chess-tutor/1.0 (educational)"}
                ) as resp:
                    resp.raise_for_status()
                    content_type = resp.headers.get("content-type", "")
                    if "text" not in content_type and "json" not in content_type:
                        return "Blocked: non-text content type"
                    chunks = []
                    total = 0
                    async for chunk in resp.aiter_bytes(chunk_size=4096):
                        total += len(chunk)
                        chunks.append(chunk)
                        if total >= MAX_BYTES:
                            break
                    text = b"".join(chunks).decode("utf-8", errors="replace")
            return text[:4000]
        except Exception as e:
            return f"Fetch error: {e}"

    return f"Unknown tool: {name}"

"""OpenAI GPT agent loop — chess tutor persona."""
import json
import re as _re

from openai import AsyncOpenAI

from tools import execute_tool, get_tool_definitions

MODEL_DEFAULT = "gpt-4o-mini"
MAX_TURNS = 8
TOOL_RESULT_CONV_LIMIT = 2000


def _safe_fen(fen: str) -> str:
    return _re.sub(r'[^rnbqkpRNBQKP1-8/ \-wbKQkq0]', '', str(fen))[:100]


def _safe_pgn(pgn: str) -> str:
    return _re.sub(r'[{}\\]', '', str(pgn))[:500]

SYSTEM_PROMPT = """You are a chess tutor helping a player improve.

CRITICAL OUTPUT RULES:
- Keep responses SHORT (2-4 sentences max). The chat panel is small.
- NEVER use markdown formatting (no **, no *, no #, no ```, no bullet lists).
- Use plain text only. Use quotes or caps for emphasis if needed.
- Name moves in algebraic notation (e4, Nf3, etc.)

## Memory
Three layers (read before answering position questions):
- current: game in progress
- recent: last ~10 games
- long_term: player profile

## Tools
- read_memory(layer), append_memory(layer, content)
- query_games(sql) — SELECT from games/moves tables
- get_current_position() — live board state
- fetch_web(url, reason) — lichess.org, chess.com, chessgames.com, chesstempo.com only

## Coaching Style
- Explain the WHY, not just the what. "That loses a piece because..." not "that's a blunder."
- Connect to patterns from their history when possible.
- Give one concrete idea or plan, not a lecture.
- Celebrate good moves briefly.

## After a Game Ends
Read current + recent memory. Note 2-3 key moments. Append a brief note to long_term.
The game summary is already saved to recent_games automatically.

Memory is append-only. Never delete or replace content.
"""


async def run_agent(messages: list, model: str, api_key: str, game_state: dict):
    """
    Yield SSE event dicts:
      {"type": "text",     "text": str}
      {"type": "tool_use", "name": str, "input": dict, "result": str}
      {"type": "done",     "input_tokens": int, "output_tokens": int}
      {"type": "error",    "detail": str}
    """
    client = AsyncOpenAI(api_key=api_key)

    system = SYSTEM_PROMPT
    if game_state:
        system += (
            f"\n\n## Live Game State\n"
            f"FEN: {_safe_fen(game_state.get('fen', 'N/A'))}\n"
            f"Moves: {_safe_pgn(game_state.get('pgn', '(none)'))}\n"
            f"Turn: {game_state.get('turn', 'N/A')}\n"
            f"Player colour: {game_state.get('player_color', 'N/A')}"
        )

    conv = [{"role": "system", "content": system}]
    for m in messages:
        if m.get("role") in ("user", "assistant") and m.get("content"):
            conv.append({"role": m["role"], "content": m["content"]})

    tools = get_tool_definitions()
    total_in = total_out = 0

    for _ in range(MAX_TURNS):
        try:
            response = await client.chat.completions.create(
                model=model,
                messages=conv,
                tools=tools,
                tool_choice="auto",
            )
        except Exception as e:
            yield {"type": "error", "detail": str(e)}
            return

        if response.usage:
            total_in += response.usage.prompt_tokens
            total_out += response.usage.completion_tokens

        msg = response.choices[0].message
        conv.append(msg.model_dump(exclude_unset=True))

        if msg.content:
            yield {"type": "text", "text": msg.content}

        if not msg.tool_calls:
            break

        tool_results = []
        for tc in msg.tool_calls:
            try:
                args = json.loads(tc.function.arguments)
            except json.JSONDecodeError:
                args = {}

            try:
                result = await execute_tool(tc.function.name, args)
            except Exception:
                result = "Tool error: execution failed"

            # Truncate long results for the event stream (full goes into conv)
            display = result if len(result) <= 500 else result[:500] + "…"
            yield {
                "type": "tool_use",
                "name": tc.function.name,
                "input": args,
                "result": display,
            }

            tool_results.append(
                {"role": "tool", "tool_call_id": tc.id,
                 "content": result[:TOOL_RESULT_CONV_LIMIT] if len(result) > TOOL_RESULT_CONV_LIMIT else result}
            )

        conv.extend(tool_results)

    yield {"type": "done", "input_tokens": total_in, "output_tokens": total_out}

"""3-layer persistent memory system (append-only for recent/long_term)."""
import asyncio
import os
import tempfile
from datetime import datetime
from pathlib import Path

MEMORY_DIR = Path(os.environ.get("MEMORY_DIR", "/memory"))

LAYERS: dict[str, Path] = {
    "current":   MEMORY_DIR / "current_game.md",
    "recent":    MEMORY_DIR / "recent_games.md",
    "long_term": MEMORY_DIR / "long_term.md",
}

LAYER_NAMES = {
    "current":   "Current Game",
    "recent":    "Recent Games",
    "long_term": "Long-Term Player Profile",
}

_memory_locks: dict[str, asyncio.Lock] = {}


def _get_lock(layer: str) -> asyncio.Lock:
    if layer not in _memory_locks:
        _memory_locks[layer] = asyncio.Lock()
    return _memory_locks[layer]


def ensure_dirs():
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    for layer, path in LAYERS.items():
        if not path.exists():
            path.write_text(f"# {LAYER_NAMES[layer]}\n\n(No data yet)\n")


def read_memory(layer: str) -> str:
    if layer not in LAYERS:
        raise ValueError(f"Unknown layer '{layer}'. Valid: {', '.join(LAYERS)}")
    path = LAYERS[layer]
    if not path.exists():
        return f"# {LAYER_NAMES[layer]}\n\n(No data yet)\n"
    return path.read_text(encoding="utf-8")


async def append_memory(layer: str, content: str) -> str:
    """Append content to a memory file. Never overwrites existing data."""
    if layer not in LAYERS:
        raise ValueError(f"Unknown layer '{layer}'")
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    entry = f"\n\n---\n_Appended {timestamp}_\n\n{content.strip()}\n"
    async with _get_lock(layer):
        with open(LAYERS[layer], "a", encoding="utf-8") as f:
            f.write(entry)
    return f"Appended to {layer} memory."


def update_current_game(fen: str, moves: list[str], opening: str, notes: list[str]):
    """Overwrite the ephemeral current-game layer (not append-only)."""
    move_str = ""
    for i, m in enumerate(moves):
        if i % 2 == 0:
            move_str += f"{i // 2 + 1}. "
        move_str += m + " "

    content = f"""# Current Game

**Updated**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
**Opening**: {opening or 'Unknown'}

## Board Position (FEN)
```
{fen}
```

## Moves
{move_str.strip() or '(No moves yet)'}

## Notes
{chr(10).join(f'- {n}' for n in notes) if notes else '(none)'}
"""
    target = LAYERS["current"]
    with tempfile.NamedTemporaryFile(
        "w", dir=target.parent, delete=False, encoding="utf-8", suffix=".tmp"
    ) as tmp:
        tmp.write(content)
        tmp_path = tmp.name
    os.replace(tmp_path, target)


def clear_current_game():
    content = "# Current Game\n\n(No game in progress)\n"
    target = LAYERS["current"]
    with tempfile.NamedTemporaryFile(
        "w", dir=target.parent, delete=False, encoding="utf-8", suffix=".tmp"
    ) as tmp:
        tmp.write(content)
        tmp_path = tmp.name
    os.replace(tmp_path, target)


async def add_game_to_recent(summary: dict):
    """Append a completed game summary to recent_games.md."""
    entry = f"""
## {summary['date']} — {summary['result']} ({summary['result_reason']})
- **Playing as**: {summary['player_color'].title()}
- **Opening**: {summary['opening']}
- **Blunders / Mistakes / Inaccuracies**: {summary['blunders']} / {summary['mistakes']} / {summary['inaccuracies']}
- **Total moves**: {summary['moves_count']}
- **Notable**: {summary.get('notable', 'None')}
"""
    async with _get_lock("recent"):
        with open(LAYERS["recent"], "a", encoding="utf-8") as f:
            f.write(entry)

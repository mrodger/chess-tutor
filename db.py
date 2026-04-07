"""SQLite game storage using aiosqlite."""
import json
import os
import re as _re
from pathlib import Path

import aiosqlite

DB_PATH = Path(os.environ.get("DB_PATH", "/data/chess_tutor.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS games (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pgn TEXT NOT NULL,
    result TEXT,
    player_color TEXT,
    difficulty INTEGER,
    opening_name TEXT,
    opening_eco TEXT,
    blunders INTEGER DEFAULT 0,
    mistakes INTEGER DEFAULT 0,
    inaccuracies INTEGER DEFAULT 0,
    moves_count INTEGER DEFAULT 0,
    duration_seconds INTEGER DEFAULT 0,
    notes TEXT DEFAULT '',
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS moves (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER REFERENCES games(id),
    move_num INTEGER,
    half_move INTEGER,
    move_san TEXT,
    move_uci TEXT,
    fen_before TEXT,
    fen_after TEXT,
    eval_cp INTEGER,
    eval_mate INTEGER,
    classification TEXT,
    best_move_uci TEXT,
    played_by TEXT
);

CREATE INDEX IF NOT EXISTS idx_moves_game_id ON moves(game_id);
CREATE INDEX IF NOT EXISTS idx_games_created ON games(created_at DESC);
"""


async def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(SCHEMA)
        await db.commit()


async def save_game(
    pgn: str,
    result: str,
    player_color: str,
    difficulty: int,
    opening_name: str,
    opening_eco: str,
    blunders: int,
    mistakes: int,
    inaccuracies: int,
    moves_count: int,
    duration_seconds: int,
    notes: str = "",
) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            """INSERT INTO games
               (pgn, result, player_color, difficulty, opening_name, opening_eco,
                blunders, mistakes, inaccuracies, moves_count, duration_seconds, notes)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (pgn, result, player_color, difficulty, opening_name, opening_eco,
             blunders, mistakes, inaccuracies, moves_count, duration_seconds, notes),
        )
        await db.commit()
        return cursor.lastrowid


async def save_moves_batch(game_id: int, move_records: list[dict]):
    if not move_records:
        return
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executemany(
            """INSERT INTO moves
               (game_id, move_num, half_move, move_san, move_uci,
                fen_before, fen_after, eval_cp, eval_mate, classification,
                best_move_uci, played_by)
               VALUES (:game_id,:move_num,:half_move,:move_san,:move_uci,
                       :fen_before,:fen_after,:eval_cp,:eval_mate,:classification,
                       :best_move_uci,:played_by)""",
            [{**r, "game_id": game_id} for r in move_records],
        )
        await db.commit()


async def get_games(limit: int = 20) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM games ORDER BY created_at DESC LIMIT ?", (limit,)
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_game(game_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM games WHERE id=?", (game_id,)) as cur:
            row = await cur.fetchone()
            if not row:
                return None
            game = dict(row)
        async with db.execute(
            "SELECT * FROM moves WHERE game_id=? ORDER BY half_move", (game_id,)
        ) as cur:
            game["moves"] = [dict(r) for r in await cur.fetchall()]
        return game


MAX_RESULT_ROWS = 20
_SQL_BLOCKLIST = _re.compile(
    r'\b(load_extension|attach|pragma|sqlite_master|sqlite_temp_master)\b',
    _re.IGNORECASE
)


async def query_games_sql(sql: str) -> list[dict]:
    """Read-only SELECT queries for the agent."""
    sql = sql.strip()
    if not sql.upper().startswith("SELECT"):
        raise ValueError("Only SELECT queries are permitted")
    if _SQL_BLOCKLIST.search(sql):
        raise ValueError("Query contains disallowed keywords")
    if "LIMIT" not in sql.upper():
        sql = sql.rstrip(";") + f" LIMIT {MAX_RESULT_ROWS}"
    ro_uri = f"file:{DB_PATH}?mode=ro"
    async with aiosqlite.connect(ro_uri, uri=True) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(sql) as cur:
            return [dict(r) for r in await cur.fetchall()]

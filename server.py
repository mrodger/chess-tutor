"""Chess Tutor — FastAPI server."""
import asyncio
import json
import os
import random
import secrets
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional

import chess
import chess.pgn
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

import db
import memory
import tools
from agent import run_agent
from engine import ChessEngine, classify_move

# ── Config ────────────────────────────────────────────────────────────────────
OPENAI_API_KEY = os.environ["OPENAI_API_KEY"]
DEFAULT_MODEL   = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
DEFAULT_SKILL   = int(os.environ.get("DEFAULT_SKILL", "10"))
MAX_CHAT_HIST   = 30
APP_SECRET      = os.environ.get("APP_SECRET")

ALLOWED_MODELS = frozenset({"gpt-4o-mini", "gpt-4o"})

# CORS origins
_origins_env = os.environ.get("ALLOWED_ORIGINS", "")
ALLOWED_ORIGINS = [o.strip() for o in _origins_env.split(",") if o.strip()] or [
    "http://localhost:8102",
    "http://localhost:8101",
    "http://localhost:8101",
]

# Opening name map (first white move → basic name)
OPENINGS: dict[str, str] = {
    "e2e4": "King's Pawn",
    "d2d4": "Queen's Pawn",
    "c2c4": "English Opening",
    "g1f3": "Réti Opening",
    "b2b3": "Nimzo-Larsen Attack",
    "f2f4": "Bird's Opening",
}

# ── Game state ────────────────────────────────────────────────────────────────
class GameState:
    def __init__(self):
        self.board        = chess.Board()
        self.engine: Optional[ChessEngine] = None
        self.player_color = chess.WHITE
        self.skill        = DEFAULT_SKILL
        self.start_time: Optional[datetime] = None
        self.game_id: Optional[int] = None
        self.active       = False

        # Per-move records accumulated during the game
        self.records: list[dict] = []
        # Human-readable move list for UI
        self.move_list: list[dict] = []
        # Running coaching notes
        self.notes: list[str] = []

    def reset(self):
        self.board     = chess.Board()
        self.records   = []
        self.move_list = []
        self.notes     = []
        self.game_id   = None
        self.active    = False
        self.start_time = None

    def is_player_turn(self) -> bool:
        return self.board.turn == self.player_color

    def pgn_string(self) -> str:
        game = chess.pgn.Game.from_board(self.board)
        exp  = chess.pgn.StringExporter(headers=False, variations=False, comments=False)
        return game.accept(exp).strip()

    def opening_name(self) -> str:
        moves = list(self.board.move_stack)
        if not moves:
            return "Starting Position"
        first = moves[0].uci()
        base  = OPENINGS.get(first, "Unknown Opening")
        # Basic second-move refinement
        if first == "e2e4" and len(moves) >= 2:
            resp = moves[1].uci()
            if resp == "c7c5": return "Sicilian Defense"
            if resp == "e7e5": return "Open Game"
            if resp == "e7e6": return "French Defense"
            if resp == "c7c6": return "Caro-Kann Defense"
        if first == "d2d4" and len(moves) >= 2:
            resp = moves[1].uci()
            if resp == "d7d5": return "Closed Game"
            if resp == "g8f6": return "Indian Defense"
        return base

    def to_dict(self) -> dict:
        return {
            "fen":          self.board.fen(),
            "pgn":          self.pgn_string(),
            "turn":         "white" if self.board.turn == chess.WHITE else "black",
            "player_color": "white" if self.player_color == chess.WHITE else "black",
            "skill":        self.skill,
            "is_check":     self.board.is_check(),
            "is_checkmate": self.board.is_checkmate(),
            "is_stalemate": self.board.is_stalemate(),
            "is_game_over": self.board.is_game_over(),
            "result":       self.board.result() if self.board.is_game_over() else None,
            "active":       self.active,
            "move_list":    self.move_list,
            "opening":      self.opening_name(),
        }


game = GameState()
chat_history: list[dict] = []
_game_lock = asyncio.Lock()


# ── Lifespan ──────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.init_db()
    memory.ensure_dirs()
    yield
    if game.engine:
        await game.engine.stop()


app = FastAPI(title="Chess Tutor", lifespan=lifespan)

# Rate limiter
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter


@app.exception_handler(RateLimitExceeded)
async def _rate_limit_handler(request: Request, exc: RateLimitExceeded):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded"})


app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "X-Api-Key"],
)


# ── Security headers middleware ───────────────────────────────────────────
@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "font-src 'self' https://fonts.gstatic.com; "
        "style-src 'self' https://fonts.googleapis.com; "
        "script-src 'self'; "
        "connect-src 'self'; "
        "img-src 'self' data:"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


# ── API key auth middleware ──────────────────────────────────────────────────
@app.middleware("http")
async def api_key_middleware(request: Request, call_next):
    if APP_SECRET and request.url.path.startswith("/api/"):
        provided = request.headers.get("X-Api-Key", "")
        if not secrets.compare_digest(provided, APP_SECRET):
            from fastapi.responses import JSONResponse
            return JSONResponse(status_code=401, content={"detail": "Invalid API key"})
    return await call_next(request)


# ── Helpers ───────────────────────────────────────────────────────────────────
async def _engine_move() -> dict | None:
    """Let the engine play. Returns move info dict or None."""
    if not game.active or game.board.is_game_over():
        return None

    move, eval_cp, eval_mate = await game.engine.get_engine_move(game.board, time_limit=0.8)
    if move is None:
        return None

    san        = game.board.san(move)
    fen_before = game.board.fen()
    half_move  = game.board.fullmove_number * 2 - (1 if game.board.turn == chess.WHITE else 0)
    game.board.push(move)
    fen_after  = game.board.fen()

    record = {
        "move_num":     game.board.fullmove_number,
        "half_move":    half_move,
        "move_san":     san,
        "move_uci":     move.uci(),
        "fen_before":   fen_before,
        "fen_after":    fen_after,
        "eval_cp":      eval_cp,
        "eval_mate":    eval_mate,
        "classification": "engine",
        "best_move_uci": None,
        "played_by":    "engine",
    }
    game.records.append(record)
    game.move_list.append({"san": san, "by": "engine", "eval_cp": eval_cp})

    return {"san": san, "uci": move.uci(), "eval_cp": eval_cp, "eval_mate": eval_mate}


async def _finalize_game(result: str, result_reason: str):
    """Save game to DB, update memory, stop engine."""
    if not game.active:
        return
    game.active = False

    blunders     = sum(1 for r in game.records if r["classification"] == "blunder" and r["played_by"] == "player")
    mistakes     = sum(1 for r in game.records if r["classification"] == "mistake"  and r["played_by"] == "player")
    inaccuracies = sum(1 for r in game.records if r["classification"] == "inaccuracy" and r["played_by"] == "player")

    duration = (
        int((datetime.now() - game.start_time).total_seconds())
        if game.start_time else 0
    )

    game_id = await db.save_game(
        pgn          = game.pgn_string(),
        result       = result,
        player_color = "white" if game.player_color == chess.WHITE else "black",
        difficulty   = game.skill,
        opening_name = game.opening_name(),
        opening_eco  = "",
        blunders     = blunders,
        mistakes     = mistakes,
        inaccuracies = inaccuracies,
        moves_count  = len(game.records),
        duration_seconds = duration,
        notes        = "; ".join(game.notes[-5:]),
    )
    game.game_id = game_id

    await db.save_moves_batch(game_id, game.records)

    await memory.add_game_to_recent({
        "date":          datetime.now().strftime("%Y-%m-%d %H:%M"),
        "result":        result,
        "result_reason": result_reason,
        "player_color":  "white" if game.player_color == chess.WHITE else "black",
        "opening":       game.opening_name(),
        "eco":           "",
        "blunders":      blunders,
        "mistakes":      mistakes,
        "inaccuracies":  inaccuracies,
        "moves_count":   len(game.records),
        "notable":       "; ".join(game.notes[-3:]) or "None",
    })
    memory.clear_current_game()

    if game.engine:
        await game.engine.stop()
        game.engine = None


# ── API routes ────────────────────────────────────────────────────────────────

class NewGameReq(BaseModel):
    color: str  = "white"          # "white" | "black" | "random"
    skill: int  = DEFAULT_SKILL    # 1–20


class MoveReq(BaseModel):
    move: str = Field(..., min_length=4, max_length=5)


class ChatReq(BaseModel):
    message: str = Field(..., min_length=1, max_length=255)
    model: str = DEFAULT_MODEL

    @field_validator("model")
    @classmethod
    def validate_model(cls, v: str) -> str:
        if v not in ALLOWED_MODELS:
            raise ValueError(f"Model '{v}' is not permitted")
        return v


@app.get("/")
async def root():
    return FileResponse("static/index.html")


@app.get("/sw.js")
async def service_worker():
    return FileResponse("static/sw.js", media_type="application/javascript")


@app.post("/api/game/new")
@limiter.limit("10/minute")
async def new_game(request: Request, req: NewGameReq):
    async with _game_lock:
        # Stop previous engine
        if game.engine:
            await game.engine.stop()
            game.engine = None

        game.reset()
        game.skill = max(1, min(20, req.skill))

        color = req.color
        if color == "random":
            color = random.choice(["white", "black"])
        game.player_color = chess.WHITE if color == "white" else chess.BLACK
        game.start_time   = datetime.now()
        game.active       = True

        game.engine = await ChessEngine(skill_level=game.skill).start()

        memory.update_current_game(
            fen     = game.board.fen(),
            moves   = [],
            opening = "Starting Position",
            notes   = ["Game started"],
        )
        tools.set_game_state(game.to_dict())

        state = game.to_dict()

        # Engine plays first if player is Black
        if game.player_color == chess.BLACK:
            engine_first = await _engine_move()
            state = game.to_dict()
            if engine_first:
                state["engine_first_move"] = engine_first

        return state


@app.post("/api/game/move")
@limiter.limit("60/minute")
async def player_move(request: Request, req: MoveReq):
    async with _game_lock:
        if not game.active:
            raise HTTPException(400, "No active game")
        if game.board.is_game_over():
            raise HTTPException(400, "Game is already over")
        if not game.is_player_turn():
            raise HTTPException(400, "Not your turn")

        # Parse move
        try:
            move = (
                chess.Move.from_uci(req.move)
                if len(req.move) in (4, 5) and req.move[0] in "abcdefgh"
                else game.board.parse_san(req.move)
            )
        except Exception:
            raise HTTPException(400, "Cannot parse move")

        if move not in game.board.legal_moves:
            raise HTTPException(400, "Illegal move")

        # Evaluate position BEFORE the move (best move + eval)
        eval_before, _, best_move = await game.engine.evaluate(game.board, time_limit=0.3)

        san        = game.board.san(move)
        fen_before = game.board.fen()
        is_white   = game.board.turn == chess.WHITE
        half_move  = game.board.fullmove_number * 2 - (1 if is_white else 0)

        game.board.push(move)
        fen_after = game.board.fen()

        # Evaluate AFTER the move
        eval_after, _, _ = (
            await game.engine.evaluate(game.board, time_limit=0.3)
            if not game.board.is_game_over()
            else (None, None, None)
        )

        # Compute loss (from player's perspective)
        if eval_before is not None and eval_after is not None:
            if is_white:
                loss = eval_before - eval_after      # white wants high eval
            else:
                loss = eval_after - eval_before      # black wants low eval; good black move decreases eval_after
            classification = classify_move(int(loss))
        else:
            loss           = 0
            classification = "unknown"

        record = {
            "move_num":      game.board.fullmove_number,
            "half_move":     half_move,
            "move_san":      san,
            "move_uci":      move.uci(),
            "fen_before":    fen_before,
            "fen_after":     fen_after,
            "eval_cp":       eval_before,
            "eval_mate":     None,
            "classification": classification,
            "best_move_uci": best_move.uci() if best_move else None,
            "played_by":     "player",
        }
        game.records.append(record)
        game.move_list.append(
            {"san": san, "by": "player", "eval_cp": eval_before, "class": classification}
        )

        if classification in ("blunder", "mistake"):
            game.notes.append(f"{san}: {classification}")

        # Update current-game memory every 5 moves
        if len(game.records) % 5 == 0:
            moves_sans = [r["move_san"] for r in game.records]
            memory.update_current_game(
                fen     = game.board.fen(),
                moves   = moves_sans,
                opening = game.opening_name(),
                notes   = game.notes[-5:],
            )

        tools.set_game_state(game.to_dict())

        # Engine responds
        engine_move = None
        if game.active and not game.board.is_game_over():
            engine_move = await _engine_move()

        # Check game over
        if game.board.is_game_over():
            result = game.board.result()
            reason = (
                "checkmate" if game.board.is_checkmate()
                else "stalemate" if game.board.is_stalemate()
                else "draw"
            )
            await _finalize_game(result, reason)

        tools.set_game_state(game.to_dict())

        return {
            **game.to_dict(),
            "player_move": {"san": san, "classification": classification, "eval_cp": eval_before},
            "engine_move": engine_move,
        }


@app.post("/api/game/resign")
async def resign():
    async with _game_lock:
        if not game.active:
            raise HTTPException(400, "No active game")
        result = "0-1" if game.player_color == chess.WHITE else "1-0"
        await _finalize_game(result, "resignation")
        tools.set_game_state(game.to_dict())
        return game.to_dict()


@app.get("/api/game/state")
async def get_state():
    return game.to_dict()


@app.get("/api/game/legal-moves")
async def legal_moves():
    moves = {}
    for m in game.board.legal_moves:
        sq = chess.square_name(m.from_square)
        moves.setdefault(sq, []).append(chess.square_name(m.to_square))
    return {"legal_moves": moves}


@app.get("/api/games")
async def list_games():
    return await db.get_games(25)


@app.get("/api/games/{game_id}")
async def get_game(game_id: int):
    g = await db.get_game(game_id)
    if not g:
        raise HTTPException(404, "Game not found")
    return g


@app.get("/api/memory/{layer}")
async def get_memory(layer: str):
    try:
        return {"layer": layer, "content": memory.read_memory(layer)}
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/chat")
@limiter.limit("20/minute")
async def chat(request: Request, req: ChatReq):
    global chat_history
    chat_history.append({"role": "user", "content": req.message})
    if len(chat_history) > MAX_CHAT_HIST:
        chat_history = chat_history[-MAX_CHAT_HIST:]

    tools.set_game_state(game.to_dict())

    async def event_stream():
        full_text = ""
        async for event in run_agent(
            messages   = chat_history,
            model      = req.model,
            api_key    = OPENAI_API_KEY,
            game_state = game.to_dict(),
        ):
            yield f"data: {json.dumps(event)}\n\n"
            if event["type"] == "text":
                full_text += event["text"]
        chat_history.append({"role": "assistant", "content": full_text})

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.get("/api/chat/history")
async def get_chat_history():
    return chat_history


@app.delete("/api/chat/history")
async def clear_chat():
    global chat_history
    chat_history = []
    return {"status": "cleared"}


@app.get("/health")
async def health():
    return {"status": "ok", "engine_ready": game.engine is not None}


app.mount("/static", StaticFiles(directory="static"), name="static")

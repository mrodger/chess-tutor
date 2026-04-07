"""Stockfish wrapper via python-chess UCI interface."""
import chess
import chess.engine

import os
import shutil
STOCKFISH_BIN = os.environ.get("STOCKFISH_PATH") or shutil.which("stockfish") or "/usr/games/stockfish"

# Eval loss thresholds (centipawns) for move classification
THRESHOLDS = {
    "best":        0,
    "excellent":  10,
    "good":       25,
    "inaccuracy": 50,
    "mistake":   100,
    # > 100 → blunder
}


def classify_move(loss_cp: int) -> str:
    """loss_cp: how many centipawns the player lost relative to best move."""
    if loss_cp <= 0:
        return "best"
    if loss_cp <= 10:
        return "excellent"
    if loss_cp <= 25:
        return "good"
    if loss_cp <= 50:
        return "inaccuracy"
    if loss_cp <= 100:
        return "mistake"
    return "blunder"


def _score_to_cp(score: chess.engine.PovScore) -> int | None:
    """Convert PovScore to centipawns from White's perspective. None if forced mate."""
    if score.is_mate():
        return None
    return score.white().score()


class ChessEngine:
    def __init__(self, skill_level: int = 10):
        self.skill_level = max(1, min(20, skill_level))
        self._engine: chess.engine.SimpleEngine | None = None

    async def start(self) -> "ChessEngine":
        transport, engine = await chess.engine.popen_uci([STOCKFISH_BIN])
        self._engine = engine
        await self._engine.configure({"Skill Level": self.skill_level})
        return self

    async def stop(self):
        if self._engine:
            try:
                await self._engine.quit()
            except Exception:
                pass
            self._engine = None

    async def get_engine_move(
        self, board: chess.Board, time_limit: float = 1.0
    ) -> tuple[chess.Move | None, int | None, int | None]:
        """
        Returns (move, eval_cp_white, eval_mate_white).
        eval values are from White's perspective.
        """
        if not self._engine or board.is_game_over():
            return None, None, None

        result = await self._engine.play(
            board,
            chess.engine.Limit(time=time_limit),
            info=chess.engine.INFO_SCORE,
        )
        move = result.move
        eval_cp = eval_mate = None
        if result.info and "score" in result.info:
            score = result.info["score"]
            if score.is_mate():
                eval_mate = score.white().mate()
            else:
                eval_cp = _score_to_cp(score)
        return move, eval_cp, eval_mate

    async def evaluate(
        self, board: chess.Board, time_limit: float = 0.3
    ) -> tuple[int | None, int | None, chess.Move | None]:
        """
        Returns (eval_cp_white, eval_mate_white, best_move).
        """
        if not self._engine or board.is_game_over():
            return None, None, None

        result = await self._engine.play(
            board,
            chess.engine.Limit(time=time_limit),
            info=chess.engine.INFO_SCORE | chess.engine.INFO_PV,
        )
        eval_cp = eval_mate = None
        if result.info and "score" in result.info:
            score = result.info["score"]
            if score.is_mate():
                eval_mate = score.white().mate()
            else:
                eval_cp = _score_to_cp(score)
        return eval_cp, eval_mate, result.move

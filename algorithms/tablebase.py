"""Syzygy endgame play. Only a real root position can trigger network I/O."""
from functools import lru_cache
from http.client import HTTPException
import json
import os
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from pathlib import Path
from typing import Optional

import chess
import chess.syzygy


def _load_tables():
    root = Path(__file__).resolve().parents[1] / "data" / "syzygy"
    tables = chess.syzygy.Tablebase()
    for folder in (root / "3-4-5", root, root / "regular", root / "3-4", root / "5", root / "6"):
        if folder.is_dir():
            tables.add_directory(str(folder))
    return tables if tables.wdl else None


_tablebase = _load_tables()
MAX_PIECES = 6
# Syzygy material keys include one separator, e.g. KRPvKRP.
_keys = _tablebase.wdl if _tablebase else ()
LOCAL_PIECES = min(MAX_PIECES, max((len(key) - 1 for key in _keys), default=0))
ONLINE = os.getenv("EVERGREEN_ONLINE_TABLEBASE", "1") != "0"
_retry_after = 0.0
_WDL = {"loss": -2, "blessed-loss": -1, "draw": 0, "cursed-win": 1, "win": 2}


@lru_cache(maxsize=256)
def _fetch(fen):
    request = Request("https://tablebase.lichess.ovh/standard?fen=" + fen.replace(" ", "_"),
                      headers={"User-Agent": "EvergreenChess/1.0"})
    with urlopen(request, timeout=2.5) as response:
        payload = json.loads(response.read(65536))
    return {row["uci"]: (_WDL[row["category"]], row["dtz"]) for row in payload["moves"]}


def _online_moves(board):
    global _retry_after
    if not ONLINE or time.monotonic() < _retry_after:
        return None
    try:
        # Fullmove number is irrelevant. Keep the halfmove clock for DTZ.
        moves = _fetch(board.fen().rsplit(" ", 1)[0] + " 1")
        if moves.keys() != {m.uci() for m in board.legal_moves}:
            return None
        return moves
    except HTTPError as exc:
        _retry_after = time.monotonic() + (60 if exc.code == 429 else 10)
    except (OSError, HTTPException, ValueError, TypeError, KeyError):
        _retry_after = time.monotonic() + 10
    return None


def is_tablebase_loaded() -> bool:
    return _tablebase is not None


def probe_wdl(board: chess.Board) -> Optional[int]:
    if _tablebase is None or board.castling_rights or chess.popcount(board.occupied) > LOCAL_PIECES:
        return None
    try:
        return _tablebase.get_wdl(board)
    except (OSError, ValueError):
        return None


def tablebase_move_for_root(board: chess.Board) -> Optional[chess.Move]:
    pieces = chess.popcount(board.occupied)
    if pieces > MAX_PIECES or board.castling_rights:
        return None
    if probe_wdl(board) is not None:
        move = _best_move(board)
        if move is not None:
            return move
    if pieces in (5, 6):
        moves = _online_moves(board)
        if moves:
            return _best_move(board, moves)
    return None


def _best_move(board, moves=None):
    """Preserve the outcome, then force progress in wins or delay losses.

    DTZ is signed for the player to move *after* our move. A winning side
    wants a child at -2 ahead of one at -18. Captures and pawn moves reset
    the 50-move clock immediately, regardless of the child's next reset.
    """

    best_move = None
    best_key = None
    incomplete = False
    for move in board.generate_legal_moves():
        zeroing = board.is_zeroing(move)
        board.push(move)
        try:
            if board.is_checkmate():
                return move
            if board.is_game_over() or board.is_repetition(3) or board.halfmove_clock >= 100:
                key = (0, 0)
            else:
                if moves is None:
                    child = probe_wdl(board)
                    dtz = None
                else:
                    # Lichess gives the outcome for the opponent after each move.
                    child, dtz = moves[move.uci()]
                if child is None:
                    incomplete = True
                    continue
                outcome = -child
                distance = 1
                if outcome and not zeroing:
                    if moves is None:
                        try:
                            dtz = _tablebase.get_dtz(board)
                        except (OSError, ValueError):
                            dtz = None
                    if type(dtz) is not int:
                        incomplete = True
                        continue
                    distance += abs(dtz)
                    if board.halfmove_clock + abs(dtz) > 100:
                        # The defender can claim a draw before the next reset.
                        outcome = 1 if outcome > 0 else -1
                key = (outcome, -distance if outcome > 0 else distance)
            if best_key is None or key > best_key:
                best_key, best_move = key, move
        finally:
            board.pop()

    # Partial data must never force a loss by excluding an unknown move.
    return None if incomplete else best_move

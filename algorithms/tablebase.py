"""Syzygy endgame play for the bundled three- and four-piece tables."""
from pathlib import Path
from typing import Optional

import chess
import chess.syzygy


def _load_tables():
    root = Path(__file__).resolve().parents[1] / "data" / "syzygy"
    tables = chess.syzygy.Tablebase()
    for folder in (root / "3-4-5", root, root / "regular", root / "3-4"):
        if folder.is_dir():
            tables.add_directory(str(folder))
    return tables if tables.wdl else None


_tablebase = _load_tables()


def is_tablebase_loaded() -> bool:
    return _tablebase is not None


def probe_wdl(board: chess.Board) -> Optional[int]:
    if _tablebase is None or board.castling_rights or chess.popcount(board.occupied) > 4:
        return None
    return _tablebase.get_wdl(board)


def tablebase_move_for_root(board: chess.Board) -> Optional[chess.Move]:
    """Preserve the outcome, then force progress in wins or delay losses.

    DTZ is signed for the player to move *after* our move. A winning side
    wants a child at -2 ahead of one at -18. Captures and pawn moves reset
    the 50-move clock immediately, regardless of the child's next reset.
    """
    if probe_wdl(board) is None:
        return None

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
                child = probe_wdl(board)
                if child is None:
                    incomplete = True
                    continue
                outcome = -child
                distance = 1
                if outcome and not zeroing:
                    dtz = _tablebase.get_dtz(board)
                    if dtz is None:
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

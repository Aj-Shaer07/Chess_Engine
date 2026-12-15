"""Adapter for the C++ search. The Python engine remains the reference."""
import os

import chess

from algorithms import evaluation, search, tablebase

try:
    import _evergreen
except ModuleNotFoundError as exc:
    if exc.name != "_evergreen":
        raise
    _evergreen = None


def new_engine(*, reference=False):
    """Reference mode retains the original Python-compatible search for comparison."""
    if not _evergreen:
        return None
    return _evergreen.Engine(evaluation, improved=False) if reference else _evergreen.Engine(evaluation)


engine = None if os.environ.get("EVERGREEN_ENGINE") == "python" else new_engine()


def probe(pieces, white, turn, ep):
    """Reuse the same Syzygy reader for local probes during search."""
    board = chess.Board(None)
    board.turn = turn
    board.ep_square = None if ep < 0 else ep
    for piece, mask in enumerate(pieces):
        for sq in chess.scan_forward(mask):
            board.set_piece_at(sq, chess.Piece(piece, bool(white & chess.BB_SQUARES[sq])))
    return tablebase.probe_wdl(board)


def run(board, depth, cancelled=None, *, instance=None):
    def poll():
        if cancelled():
            raise search.SearchStopped

    backend = instance if instance is not None else engine
    # Saved four-piece builds used in paired matches take only four arguments.
    limits = (tablebase.LOCAL_PIECES,) if tablebase.LOCAL_PIECES > 4 else ()
    info = backend.search(board, depth, poll if cancelled else None, probe, *limits)
    uci = info.pop("uci")
    move = None if uci == "0000" else chess.Move.from_uci(uci)
    if move and not board.is_legal(move):
        raise RuntimeError("C++ returned an illegal move")
    info["move"] = move
    return move, info

"""Adapter for the C++ search. The Python engine remains the reference."""
import os
from pathlib import Path
import struct
import zlib

import chess

from algorithms import evaluation, search, tablebase

try:
    import _evergreen
except ModuleNotFoundError as exc:
    if exc.name != "_evergreen":
        raise
    _evergreen = None


MODEL_DIR = Path(__file__).resolve().parents[1] / "nnue"
MODELS = {"1": MODEL_DIR / "evergreen-v1.nnue", "2": MODEL_DIR / "evergreen-v2.nnue"}
MODEL = MODELS.get(os.getenv("EVERGREEN_NNUE"), MODELS["1"])


def load_network(path):
    data = Path(path).read_bytes()
    size = 12 + 2 * (771 * 64 + 1)
    sizes = {b"EGNNUE01": size, b"EGNNUE03": size + 2,
             b"EGNNUE04": size + 2 + 2 * (16 * 98 + 1)}
    if len(data) != sizes.get(data[:8]):
        raise ValueError("Unexpected Evergreen NNUE format or size")
    body = data[12:]
    if zlib.crc32(body) != struct.unpack_from("<I", data, 8)[0]:
        raise ValueError("Corrupt Evergreen NNUE weights")
    return body


def new_engine(*, reference=False, network=None, verify=False):
    """Reference mode retains the original Python-compatible search for comparison."""
    if network is not None:
        if reference or not _evergreen:
            raise ValueError("NNUE requires the default native search")
        return _evergreen.Engine(evaluation, network=load_network(network), verify=verify)
    if not _evergreen:
        return None
    return _evergreen.Engine(evaluation, improved=False) if reference else _evergreen.Engine(evaluation)


nnue_enabled = os.getenv("EVERGREEN_NNUE") in MODELS and os.getenv("EVERGREEN_ENGINE") != "python"
engine = None if os.getenv("EVERGREEN_ENGINE") == "python" else new_engine(
    network=MODEL if nnue_enabled else None)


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

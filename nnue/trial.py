"""Freeze fresh starting boards and run both depth-8 matches with resume checks."""
import argparse
import hashlib
import json
from pathlib import Path
import random

import chess

from algorithms import openingbook
from match_native import OPENINGS, EXTRA
from nnue import match_v3 as trial


def freeze(folder, seed, samples, previous):
    random.seed(seed)
    used = {trial.opening(s).board_fen() for s in OPENINGS + EXTRA + trial.OPENINGS}
    for path in previous:
        used.update(trial.opening(s).board_fen() for s in json.loads(path.read_text()))
    used.update(chess.Board(line.split(" ", 1)[1]).board_fen()
                for line in samples.read_text().splitlines())
    lines = []
    for first, n in [("e4", 10), ("d4", 8), ("Nf3", 3), ("c4", 3)]:
        for _ in range(n):
            for attempt in range(500):
                line = [first]
                board = trial.opening(first)
                for i in range(11):
                    m = openingbook.book_move(board)
                    if m is None:
                        break
                    line.append(board.san(m))
                    board.push(m)
                if len(line) == 12 and not board.is_check() and board.board_fen() not in used:
                    lines.append(" ".join(line))
                    used.add(board.board_fen())
                    break
            else:
                raise RuntimeError("Opening book exhausted")
    with (folder / "openings.json").open("x") as f:
        json.dump(lines, f, indent=2)


def run(args):
    folder = args.folder
    folder.mkdir(exist_ok=True)
    suite = folder / "openings.json"
    if not suite.exists():
        freeze(folder, args.seed, args.samples, args.previous)
    trial.OPENINGS = json.loads(suite.read_text())
    trial.V3 = args.model.resolve()
    files = [suite, Path(__file__), Path(trial.__file__), args.model,
             trial.native.MODELS["2"], Path(trial.native._evergreen.__file__)]
    manifest = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    stamp = folder / "suite.json"
    if stamp.exists() and json.loads(stamp.read_text()) != manifest:
        raise ValueError("Different opening suite, build, runner or weights")
    stamp.write_text(json.dumps(manifest, indent=2))
    trial.run(folder, args.workers)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("samples", type=Path)
    parser.add_argument("previous", type=Path, nargs="+")
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    run(args)

"""Report regression positions separately from the paired strength test."""
import argparse
from pathlib import Path

import chess

from algorithms import native

# Several of these are positional preferences. Only the forced defenses
# have a unique known solution. They are never used to score a tournament.
CASES = [
    ("rook ending, only draw", "8/R1K3p1/8/P6k/5P2/8/r7/8 b - - 2 55", "g6"),
    ("outside passer", "8/3kb3/1B3p1p/2PNpPp1/4P1P1/2K3P1/4b3/8 w - - 16 58", "avoid c6+"),
    ("knight trap", "8/8/2N2k1p/4pPp1/2b1P1P1/6P1/5K2/8 w - - 69 96", "avoid Nb8"),
    ("king rescue", "1N6/8/5k1p/1b2pPp1/4P1P1/6P1/5K2/8 w - - 71 97", "Ke3 or Ke1"),
    ("last chance", "1N1k4/8/7p/1b2pPp1/4P1P1/5KP1/8/8 w - - 75 99", "Ke3"),
    ("stop pawn chain", "6k1/3R2p1/5p2/1p3PP1/1P6/7r/5B2/5K1b b - - 0 45", "fxg5"),
    ("active defense", "6k1/3R2p1/5pP1/1p3P2/1P2b3/7r/5B2/5K2 b - - 0 46", "Bd3+"),
    ("bishop interference", "6k1/3R2p1/5pP1/1p3P2/1P2b3/3r4/5B2/5K2 w - - 1 47", "Bd4"),
    ("prevent mate", "6k1/3R2p1/3B1pP1/1p3P2/1P2b3/3r4/8/5K2 b - - 6 49", "Rxd6"),
]


def run(candidate):
    engines = [native.new_engine(network=path) for path in (None, native.MODELS["2"], candidate)]
    print("Position | Classical | v2 | candidate | reference")
    for name, fen, target in CASES:
        board = chess.Board(fen)
        assert board.is_valid()
        outputs = []
        for engine in engines:
            move, info = native.run(board, 8, instance=engine)
            outputs.append(f'{board.san(move)} ({info["eval_cp"]:+d})')
        print(name, *outputs, target, sep=" | ", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    run(parser.parse_args().model)

"""Sample old paired match PGNs for training, grouping BOTH colors by opening."""
from pathlib import Path
import argparse
import random

import chess
import chess.pgn
import numpy as np

from nnue.check_large import canonical


def excluded(folder, external):
    seen = set()
    for name in ("train.bin", "valid.bin"):
        rows = np.fromfile(folder / name, dtype="<i2").reshape(-1, 34)
        seen.update(rows[:, :32].copy().view("V64").ravel().tolist())
    for line in external.read_text().splitlines():
        seen.add(canonical(chess.Board(line.split(" ", 2)[2])))
    return seen


def samples(folders, seen):
    rng = random.Random(20261221)
    samples = []
    for folder in folders:
        held = set(rng.sample(range(1, 25), 4))
        games = sorted(folder.glob("*-??[wb].pgn"))
        if len(games) != 96:
            raise ValueError(f"Incomplete suite: {folder}")
        for path in games:
            with path.open() as f:
                g = chess.pgn.read_game(f)
            split = "valid" if int(g.headers["Round"]) in held else "train"
            b = g.board()
            for m in g.mainline_moves():
                b.push(m)
                n = chess.popcount(b.occupied)
                if b.ply() < 14 or n <= 6 or b.is_check() or b.halfmove_clock > 45:
                    continue
                if b.is_game_over() or (n > 18 and rng.random() < 0.55):
                    continue
                key = canonical(b)
                if key not in seen:
                    seen.add(key)
                    samples.append((split, b.fen()))
    rng.shuffle(samples)
    return samples


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("holdout", type=Path)
    parser.add_argument("folders", nargs="+", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = samples(args.folders, excluded(args.dataset, args.holdout))
    args.output.write_text("".join(f"{s} {fen}\n" for s,fen in rows), newline="\n")
    print("Positions:", len(rows))

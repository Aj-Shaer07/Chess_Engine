"""Sample self-play and quiet continuations, keeping source games together."""
import argparse
from pathlib import Path
import random

import chess
import chess.pgn


def sample(paths, seed, variations):
    rng = random.Random(seed)
    games = []
    for path in sorted(paths):
        with path.open(encoding="utf8") as f:
            while game := chess.pgn.read_game(f):
                if game.errors:
                    raise ValueError(path)
                games.append(game)
    rng.shuffle(games)
    seen = set()
    for index, game in enumerate(games):
        split = "valid" if index % 10 == 0 else "train"
        board = game.board()
        for move in game.mainline_moves():
            board.push(move)
            if board.ply() < 12 or board.is_check() or board.is_game_over():
                continue
            for n in range(variations + 1):
                pos = board.copy(stack=False)
                for _ in range(rng.randint(1, 3) if n else 0):
                    choices = [m for m in pos.legal_moves
                               if not pos.is_capture(m) and not pos.gives_check(m)]
                    if not choices:
                        break
                    pos.push(rng.choice(choices))
                if pos.is_game_over() or pos.halfmove_clock >= 50 or pos.occupied.bit_count() <= 6:
                    continue
                # Canonicalize both colors. Castling, move counters and en
                # passant are not network inputs and must not split duplicates.
                key = (pos if pos.turn else pos.mirror()).board_fen()
                if key not in seen:
                    seen.add(key)
                    yield split, pos.fen()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pgn", type=Path, nargs="+")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--variations", type=int, default=3)
    args = parser.parse_args()
    for split, fen in sample(args.pgn, args.seed, args.variations):
        print(split, fen)

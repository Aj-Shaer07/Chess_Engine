"""Audit splits and measure exported weights using the actual native evaluator."""
import argparse
from pathlib import Path

import chess
import numpy as np

from algorithms import native


def canonical(board):
    codes = sorted((piece.piece_type - 1 + 6 * (piece.color != board.turn)) * 64
                   + (sq if board.turn else sq ^ 56) for sq, piece in board.piece_map().items())
    return np.array(codes + [768] * (32 - len(codes)), dtype="<i2").tobytes()


def check(args):
    classical = native.new_engine()
    nnue = native.new_engine(network=args.model)
    train = np.fromfile(args.data / "train.bin", dtype="<i2").reshape(-1, 34)
    valid = np.fromfile(args.data / "valid.bin", dtype="<i2").reshape(-1, 34)
    seen = set()
    for rows in (train, valid):
        keys = set(rows[:, :32].copy().view("V64").ravel().tolist())
        if len(keys) != len(rows) or not keys.isdisjoint(seen):
            raise ValueError("Duplicate NNUE inputs")
        seen.update(keys)
    print(len(train), "unique training positions,", len(valid), "unique validation positions")

    def measure(pairs, split=False):
        errors = []
        close, sparse = [], []
        for board, target in pairs:
            scores = [e.evaluate(board) for e in (classical, nnue)]
            errors.append([abs(target - v) for v in scores])
            if split and abs(target) <= 200:
                close.append(errors[-1])
            if split and chess.popcount(board.occupied) <= 14:
                sparse.append(errors[-1])
        for name, group in (("overall", errors), ("close", close), ("sparse", sparse)):
            if group:
                print(name, len(group), "classical and NNUE MAE", np.mean(group, axis=0))

    def validation():
        for row in valid.tolist():
            b = chess.Board(None)
            for code in row[:32]:
                if code == 768:
                    break
                b.set_piece_at(code % 64, chess.Piece(code // 64 % 6 + 1, code < 384))
            if row[33] != classical.evaluate(b):
                raise ValueError("Baseline mismatch")
            yield b, row[32]

    measure(validation(), split=True)
    if args.holdout:
        def independent():
            for line in args.holdout.read_text().splitlines():
                _, cp, fen = line.split(" ", 2)
                b = chess.Board(fen)
                if canonical(b) not in seen and abs(classical.evaluate(b)) <= 800:
                    yield b, int(cp)
        measure(independent())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("--holdout", type=Path)
    check(parser.parse_args())

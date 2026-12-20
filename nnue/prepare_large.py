"""Stream Lichess evaluation JSONL into compact Evergreen training records."""
import argparse
import io
import json
import multiprocessing as mp
from itertools import islice
from pathlib import Path
import random
import struct

import chess
import zstandard

from algorithms import native

# Side-to-move perspective. A record holds 32 feature IDs, teacher, baseline.
RECORD = struct.Struct("<32Hhh")
PAD = 768


def encode(board):
    flip = 0 if board.turn else 56
    codes = sorted((piece.piece_type - 1 + 6 * (piece.color != board.turn)) * 64
                   + (sq ^ flip) for sq, piece in board.piece_map().items())
    return codes + [PAD] * (32 - len(codes))


def convert(lines):
    result = []
    for line in lines:
        row = json.loads(line)
        best = max(row["evals"], key=lambda v: (v["depth"], v["knodes"]))
        pv = best["pvs"][0]
        cp = pv.get("cp")
        if cp is None or abs(cp) > 800 or best["depth"] < 12:
            continue
        board = chess.Board(row["fen"])
        if board.occupied.bit_count() <= 6 or board.is_check() or not board.is_valid():
            continue
        move = chess.Move.from_uci(pv["line"].split()[0])
        if move.promotion or board.is_capture(move) or not board.is_legal(move):
            continue
        base = native.engine.evaluate(board)
        if abs(base) > 800:
            continue
        sign = 1 if board.turn else -1
        result.append(RECORD.pack(*encode(board), cp * sign, base * sign))
    return result


def batches(reader):
    while batch := list(islice(reader, 1024)):
        if not batch[-1].endswith(b"\n"):
            batch.pop()
        yield batch


def prepare(args):
    if native.nnue_enabled or native.engine is None:
        raise RuntimeError("Prepare with the classical C++ evaluator")
    total = args.count + args.valid
    rng = random.Random(42)
    valid = set(rng.sample(range(total), args.valid))
    seen = set()
    args.out.mkdir(exist_ok=True, parents=True)
    with (args.out / "train.bin").open("wb") as train, (args.out / "valid.bin").open("wb") as val, \
            args.source.open("rb") as src, mp.Pool(args.workers) as workers:
        reader = io.BufferedReader(zstandard.ZstdDecompressor().stream_reader(src))
        for rows in workers.imap(convert, batches(reader)):
            for record in rows:
                # Compare the actual input bytes, ignoring counters, castling
                # and en passant which are not features of this network.
                key = record[:-4]
                if key in seen:
                    continue
                i = len(seen)
                seen.add(key)
                (val if i in valid else train).write(record)
                if len(seen) % 100000 == 0:
                    print(len(seen), "unique positions", flush=True)
                if len(seen) == total:
                    print(args.count, "training,", args.valid, "validation", flush=True)
                    return
        raise ValueError(f"Need a longer source prefix. Found {len(seen)} usable positions")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--count", type=int, default=1_000_000)
    parser.add_argument("--valid", type=int, default=32000)
    parser.add_argument("--workers", type=int, default=7)
    prepare(parser.parse_args())

"""Label quiet positions with a local UCI teacher. One thread per worker."""
import argparse
from multiprocessing.util import Finalize
from concurrent.futures import ProcessPoolExecutor
import sys

import chess
import chess.engine


def start(path, budget):
    global engine, nodes
    engine = chess.engine.SimpleEngine.popen_uci(path)
    Finalize(None, engine.quit, exitpriority=10)
    nodes = budget


def label(line):
    split, fen = line.strip().split(" ", 1)
    board = chess.Board(fen)
    # Each sample gets a clean hash, independent of worker scheduling.
    result = engine.analyse(board, chess.engine.Limit(nodes=nodes), game=object())
    move = result["pv"][0]
    cp = result["score"].white().score()
    if cp is None or abs(cp) > 800 or board.is_capture(move) or move.promotion:
        return None
    return f"{split} {cp} {fen}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine")
    parser.add_argument("--nodes", type=int, default=4000)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    with ProcessPoolExecutor(args.workers, initializer=start,
                             initargs=(args.engine, args.nodes)) as pool:
        for row in pool.map(label, sys.stdin, chunksize=64):
            if row:
                print(row)

"""Reproduce the migration checks. Run from the repository root."""
import argparse
from functools import partial
from time import perf_counter

import chess

from algorithms import native, search, transposition
from test_native import compare_search, positions

GAME = """e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 f3 e5 Nb3 Be6 Be3 h5 Be2 Be7
Qd2 O-O h3 d5 exd5 Nxd5 Nxd5 Bh4+ Bf2 Bxd5 Bxh4 Qxh4+ Kf1 Rd8 Qe1 Qf4 g3 Qf5
Qd1 Nc6 g4 Qf6 Qd3 e4 Qc3 exf3 Bd1 Ne5 gxh5 Bc4+ Kf2 Qh4+ Ke3 Qg5+ Kf2 Qg2+
Ke3 Re8 Kf4 g5+ Kf5"""


reference = native.new_engine(reference=True)
reference_run = partial(native.run, instance=reference)


def reset():
    reference.clear()
    transposition.clear()


def compare(board, depth):
    outputs = []
    times = []
    for backend in (None, reference_run):
        reset()
        start = perf_counter()
        move, info = search.search_with_info(board, depth, backend=backend)
        times.append(perf_counter() - start)
        info.pop("time_ms")
        outputs.append(info)
    if outputs[0] != outputs[1]:
        raise AssertionError(outputs)
    print(f"Depth {depth}  {board.san(move)}  {info['eval_cp']} cp  "
          f"Python {times[0]:.4f}s  C++ {times[1]:.4f}s  {times[0]/times[1]:.1f}x")


def play(board, native_side):
    reset()
    b = board.copy()
    line = []
    for _ in range(80):
        if b.is_game_over(claim_draw=True):
            break
        engine = reference_run if b.turn == native_side else None
        move, _ = search.search_with_info(b, 3, backend=engine)
        line.append(b.san(move))
        b.push(move)
    print("C++ as", chess.COLOR_NAMES[native_side], b.result(claim_draw=True), *line)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=int, default=0, help="additional shallow search comparisons")
    args = parser.parse_args()
    if reference is None:
        parser.error("Build the native extension and enable it first")
    b = chess.Board()
    for san in GAME.split():
        b.push_san(san)
    for depth in (4, 5, 6):
        compare(b, depth)
    for color in chess.COLORS:
        play(b, color)
    if args.samples:
        reset()
        done = 0
        for b in positions(args.samples * 5, seed=69):
            if len(b.piece_map()) <= 16 or b.is_repetition(3):
                continue
            compare_search(b, 1 if done % 20 else 2, reference)
            done += 1
            if done == args.samples:
                break
        print(f"Matched {done} additional searches")

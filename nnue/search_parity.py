"""Pair two native builds at depth 8, checking every search in both builds.

Load the candidate via PYTHONPATH. Supply the original extension file as
the first argument. Disable online tablebases for reproducible play.
"""
import argparse
import importlib.util
import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import chess.pgn

from algorithms import evaluation, native, search, tablebase
from nnue.match_v3 import OPENINGS, opening


def engines(original):
    if original.samefile(native._evergreen.__file__):
        raise ValueError("Select two distinct builds")
    spec = importlib.util.spec_from_file_location("original._evergreen", original)
    old = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    paths = {2: native.MODELS["2"], 3: native.MODEL_DIR / "evergreen-v3d.nnue"}
    return {(v, new): module.Engine(evaluation, network=native.load_network(path))
            for new, module in enumerate((old, native._evergreen))
            for v, path in paths.items()}


def play(job):
    original, folder, index, white, black = job
    bots = engines(original)
    board = opening(OPENINGS[index])
    name = f"{index:02}-v{white}-v{black}"
    # Two games in lockstep. Reverse builds for the second game. Since
    # both search both colors, even a single divergent search fails.
    with (folder / (name + ".jsonl")).open("x") as log:
        while not (end := search.game_outcome(board)):
            move = tablebase.tablebase_move_for_root(board)
            if not move:
                version = white if board.turn else black
                replies, timings = {}, {}
                first = (board.ply() // 2 + index) % 2
                for new in (first, 1 - first):
                    start = time.perf_counter_ns()
                    reply = bots[version, new].search(board, 8, None, native.probe)
                    timings[new] = time.perf_counter_ns() - start
                    del reply["time_ms"]
                    replies[new] = reply
                if replies[0] != replies[1]:
                    raise AssertionError((name, board.fen(), replies))
                if reply["depth"] < 8 and abs(reply["eval_cp"]) < 99000:
                    raise AssertionError(reply)
                move = chess.Move.from_uci(reply["uci"])
                print(json.dumps([version, timings[0], timings[1], reply]), file=log, flush=True)
            if move not in board.legal_moves:
                raise AssertionError((board.fen(), move))
            board.push(move)
    with (folder / (name + ".pgn")).open("x") as out:
        for a, b in [("optimized", "original"), ("original", "optimized")]:
            game = chess.pgn.Game.from_board(board)
            game.headers.update(Event="Depth 8 parity", White=f"v{white} {a}",
                                Black=f"v{black} {b}", Result=end.result(),
                                Termination=end.termination.name)
            print(game, file=out, end="\n\n")
    return name, board.ply(), end.result()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--lines", type=int, nargs="+", default=[1, 2])
    args = parser.parse_args()
    if tablebase.ONLINE or tablebase.LOCAL_PIECES != 4:
        raise RuntimeError("Use only the bundled four-piece tables")
    args.folder.mkdir()
    jobs = [(args.original, args.folder, i, w, b)
            for i in args.lines for w in (2, 3) for b in (2, 3)]
    with ProcessPoolExecutor(args.workers) as pool:
        for result in pool.map(play, jobs):
            print(result, flush=True)
    rows = [json.loads(s) for p in args.folder.glob("*.jsonl") for s in p.read_text().splitlines()]
    for v in (2, 3):
        times = [(a, b) for version, a, b, _ in rows if version == v]
        old, new = (sum(t) / 1e9 for t in zip(*times))
        print(f"v{v}: {len(times)} searches, {old:.3f}s -> {new:.3f}s, {1-new/old:.1%} less time")

"""Paired depth-6 games against a saved native build. No book or time limit."""
import argparse
import importlib.util
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import chess
import chess.pgn

from algorithms import evaluation, native, tablebase
from match import OPENINGS

EXTRA = [
    "e4 c5 Nf3 Nc6 d4 cxd4 Nxd4 g6",
    "e4 e5 Nf3 Nf6 Nxe5 d6 Nf3 Nxe4",
    "d4 d5 c4 dxc4 Nf3 Nf6 e3 e6",
    "e4 e6 d4 d5 e5 c5 c3 Nc6",
    "d4 Nf6 c4 e6 Nf3 b6 g3 Bb7",
    "e4 c5 c3 Nf6 e5 Nd5 d4 cxd4",
    "e4 d6 d4 Nf6 Nc3 g6 Be3 Bg7",
    "c4 c5 Nc3 Nc6 g3 g6 Bg2 Bg7",
    "d4 Nf6 c4 g6 Nc3 d5 cxd5 Nxd5",
    "e4 e5 Nf3 Nc6 Bb5 Nf6 O-O Nxe4",
    "e4 c6 d4 d5 e5 Bf5 Nf3 e6",
    "d4 d5 Nf3 Nf6 Bf4 e6 e3 Bd6",
]


def load(path, name):
    spec = importlib.util.spec_from_file_location(name + "._evergreen", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.Engine(evaluation)


def play(index, opening, candidate_color, base_path, trial_path, network=None):
    if network:
        base = native.new_engine()
        candidate = native.new_engine(network=network)
    else:
        base = native.engine if base_path is None else load(base_path, "baseline")
        candidate = native.engine if trial_path is None else load(trial_path, "trial")
    assert base and candidate and base is not candidate
    base.clear()
    candidate.clear()
    board = chess.Board()
    for move in opening.split():
        board.push_san(move)
    start = board.ply()
    elapsed = [0, 0]
    searches = [0, 0]
    while not board.is_game_over(claim_draw=True) and board.ply() - start < 240:
        new = board.turn == candidate_color
        move = tablebase.tablebase_move_for_root(board)
        if not move:
            move, info = native.run(board, 6, instance=candidate if new else base)
            assert info["depth"] >= 6 or abs(info["eval_cp"]) >= 99000
            elapsed[new] += info["time_ms"]
            searches[new] += 1
        assert move in board.legal_moves
        board.push(move)
    outcome = board.outcome(claim_draw=True)
    score = None
    if outcome:
        score = 0 if outcome.winner is None else (1 if outcome.winner == candidate_color else -1)
    game = chess.pgn.Game.from_board(board)
    old, new = ("Classical", "NNUE") if network else ("3b28359", "Candidate")
    game.headers.update(Event="Evergreen depth 6", Round=str(index + 1),
                        White=new if candidate_color else old,
                        Black=old if candidate_color else new,
                        Result=board.result(claim_draw=True),
                        Termination=outcome.termination.name if outcome else "PLY_LIMIT")
    return index, candidate_color, score, elapsed, searches, str(game)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    paths = parser.add_mutually_exclusive_group(required=True)
    paths.add_argument("--candidate", type=Path, help="use installed baseline against this build")
    paths.add_argument("--baseline", type=Path, help="use installed candidate against this saved build")
    paths.add_argument("--nnue", type=Path, help="compare this model to classical with the same binary")
    openings = parser.add_mutually_exclusive_group()
    openings.add_argument("--extra", action="store_true")
    openings.add_argument("--all-openings", action="store_true",
                          help="play both sets of 12 openings, reversing colors")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    starts = OPENINGS + EXTRA if args.all_openings else (EXTRA if args.extra else OPENINGS)
    scores = [0, 0, 0, 0]
    total = [0, 0]
    calls = [0, 0]
    with args.output.open("x", encoding="utf8") as out, ProcessPoolExecutor(args.workers) as pool:
        games = [pool.submit(play, i, op, color, args.baseline, args.candidate, args.nnue)
                 for i, op in enumerate(starts) for color in chess.COLORS]
        for task in as_completed(games):
            i, color, score, ms, n, pgn = task.result()
            scores[3 if score is None else 1-score] += 1
            for j in range(2):
                total[j] += ms[j]
                calls[j] += n[j]
            print(pgn, file=out, end="\n\n", flush=True)
            print(i+1, chess.COLOR_NAMES[color], score, "W/D/L/unfinished", scores, flush=True)
    print("Mean ms per search, baseline and candidate:", [round(t/n, 1) for t, n in zip(total, calls)])

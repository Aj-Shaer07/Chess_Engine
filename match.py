"""Run paired, equal-time games against the original Git revision."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import subprocess
import sys
import tempfile
from time import perf_counter

import chess
import chess.pgn

from algorithms import search, transposition

BASE = "f44ab09115b9ee00f5ab7b9a2d1f6f8fc3f6247e"
OPENINGS = [
    "e4 e5 Nf3 Nc6 Bb5 a6",
    "d4 d5 c4 e6 Nc3 Nf6",
    "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6",
    "d4 Nf6 c4 g6 Nc3 Bg7",
    "e4 e6 d4 d5 Nc3 Nf6",
    "c4 e5 Nc3 Nf6 g3 d5",
    "e4 c6 d4 d5 Nc3 dxe4 Nxe4 Bf5",
    "d4 Nf6 c4 e6 Nc3 Bb4",
    "e4 e5 Nf3 Nc6 Bc4 Bc5",
    "d4 d5 c4 c6 Nf3 Nf6",
    "e4 d5 exd5 Qxd5 Nc3 Qa5",
    "Nf3 d5 g3 Nf6 Bg2 g6",
]


def snapshot(folder):
    # Give the old code a private package so its TT and evaluation stay isolated.
    package = Path(folder) / "original"
    package.mkdir()
    for name in ("__init__", "evaluation", "move_generation", "move_ordering",
                 "search", "transposition"):
        source = subprocess.check_output(
            ["git", "show", f"{BASE}:algorithms/{name}.py"], cwd=Path(__file__).parent)
        (package / f"{name}.py").write_bytes(source.replace(b"from algorithms.", b"from original."))


def timed_move(engine, board, seconds):
    # Wrap both engines identically. Keep the last completed, in-window
    # iteration and discard the private board if interrupted mid-search.
    normal, quiet = engine.negamax, engine.quiescence
    best = None
    completed = 0
    deadline = perf_counter() + seconds

    def visit(position, depth, alpha, beta, ply, *args, **kwargs):
        nonlocal best, completed
        if perf_counter() >= deadline:
            raise TimeoutError
        score, move = normal(position, depth, alpha, beta, ply, *args, **kwargs)
        if not ply and move and alpha < score < beta:
            best, completed = move, depth
        return score, move

    def captures(*args):
        if perf_counter() >= deadline:
            raise TimeoutError
        return quiet(*args)

    engine.negamax, engine.quiescence = visit, captures
    try:
        engine.iterative_deepening(board.copy(), 12, not board.turn)
    except TimeoutError:
        pass
    finally:
        engine.negamax, engine.quiescence = normal, quiet
    if best is None:
        probe = engine.probe_move(board)
        best = probe if probe in board.legal_moves else next(iter(board.legal_moves))
    return best, completed


def play(job):
    index, ms = job
    from original import search as baseline, transposition as old_tt
    transposition.clear()
    old_tt.clear()
    board = chess.Board()
    for san in OPENINGS[index // 2].split():
        board.push_san(san)
    new_white = index % 2 == 0
    names = ("Original", "New")
    depths = [[], []]
    for _ in range(200):
        if board.is_game_over() or board.is_repetition(3) or board.halfmove_clock >= 100:
            break
        new = board.turn == new_white
        move, depth = timed_move(search if new else baseline, board, ms / 1000)
        assert move in board.legal_moves
        depths[new].append(depth)
        board.push(move)
    outcome = board.outcome()
    result = outcome.result() if outcome else "1/2-1/2"
    reason = (outcome.termination.name if outcome else "threefold" if board.is_repetition(3)
              else "50 moves" if board.halfmove_clock >= 100 else "200 ply limit")
    game = chess.pgn.Game.from_board(board)
    game.headers.update(Event="Engine comparison", Round=str(index + 1),
                        White=names[new_white], Black=names[not new_white],
                        Result=result, Termination=reason, MoveTimeMs=str(ms), Baseline=BASE)
    points = 0.5 if not outcome or outcome.winner is None else int(outcome.winner == new_white)
    return points, str(game), depths, reason


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ms", type=int, default=150)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--output", default="match.pgn")
    args = parser.parse_args()
    if args.ms < 1:
        parser.error("--ms must be positive")
    results = []
    depths = [[], []]
    with tempfile.TemporaryDirectory() as folder:
        snapshot(folder)
        sys.path.insert(0, folder)
        jobs = [(i, args.ms) for i in range(2 * len(OPENINGS))]
        with ProcessPoolExecutor(args.workers) as pool, open(args.output, "x", encoding="utf8") as out:
            for score, game, samples, reason in pool.map(play, jobs):
                print(game, file=out, end="\n\n", flush=True)
                results.append(score)
                for side in (0, 1):
                    depths[side].extend(samples[side])
                print(len(results), score, reason, "total", sum(results), flush=True)
    print("New W/D/L", [results.count(n) for n in (1, 0.5, 0)])
    for name, samples in zip(("Original", "New"), depths):
        print(name, "mean depth", sum(samples) / len(samples), "fallbacks", samples.count(0))


if __name__ == "__main__":
    main()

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

from algorithms import search, transposition, tablebase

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


# Before the pawn and minor-piece endgame changes. The first position
# is the missed breakthrough. The remaining positions are separate tests.
ENDGAME_BASE = "b32fc16134ad0e142dc75e1b552651e777dc0665"
DEFENSE_BASE = "aaf98bd767114b890725516e5ce395edaaf13f73"
ENDGAMES = [
    "3B4/6pp/1pk2p2/3n1P2/p2K2P1/P7/7P/8 b - - 3 46",
    "8/ppp5/8/PPP5/8/7k/8/6K1 w - - 0 1",
    "8/8/4k3/1p4pp/1P2K3/6PP/8/8 w - - 0 1",
    "8/5pk1/p5p1/1p1n3p/7P/P2B2P1/1P3P2/4K3 w - - 0 1",
    "8/6p1/3k1p1p/p3n3/2B1P3/1P3P2/P5PP/4K3 b - - 0 1",
    "8/5k2/2p2pp1/1p5p/1P1N3P/2P2KP1/5P2/3b4 w - - 0 1",
    "8/5pk1/2p2np1/7p/1P5P/P2B1P2/4K1P1/8 w - - 0 1",
    "8/2k5/1p3p2/2p1p2p/P1P1P2P/2K2P2/8/8 b - - 0 1",
    "8/6k1/5pp1/7p/2P4P/1P3KP1/8/8 w - - 0 1",
    "8/3k4/1p3pp1/p7/P2P4/4K1P1/1P6/8 b - - 0 1",
    "8/pp3k2/4np2/4p3/4P3/5K2/PP3B2/8 w - - 0 1",
    "8/2p2pk1/1p1b2p1/7p/3N3P/1P2K1P1/P4P2/8 w - - 0 1",
    "8/3k2p1/1p1n1p2/p2P4/4B3/3K2P1/1P5P/8 b - - 0 1",
    "8/1p4p1/p1k5/4P2p/3K3P/6P1/P7/8 w - - 0 1",
    "8/3k4/3P2p1/5p1p/7P/4K1P1/1P6/8 b - - 0 1",
    "8/pp5p/3k2p1/4n3/2BK3P/6P1/PP6/8 w - - 0 1",
]


def snapshot(folder, revision=BASE):
    # Give the old code a private package so its TT and evaluation stay isolated.
    package = Path(folder) / "original"
    package.mkdir()
    # Reuse the shared root table data when testing a revision that
    # probes it during search. Both revisions have the same Syzygy code.
    (package / "tablebase.py").write_text("from algorithms.tablebase import probe_wdl")
    for name in ("__init__", "evaluation", "move_generation", "move_ordering",
                 "search", "transposition"):
        source = subprocess.check_output(
            ["git", "show", f"{revision}:algorithms/{name}.py"], cwd=Path(__file__).parent)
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
    index, ms, endings, revision = job
    from original import search as baseline, transposition as old_tt
    transposition.clear()
    old_tt.clear()
    if endings:
        board = chess.Board(ENDGAMES[index // 2])
    else:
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
        # Both revisions use identical root tables. Play those moves to
        # completion instead of timing searches the app would bypass.
        move = tablebase.tablebase_move_for_root(board) if endings else None
        if move is None:
            move, depth = timed_move(search if new else baseline, board, ms / 1000)
            depths[new].append(depth)
        assert move in board.legal_moves
        board.push(move)
    outcome = board.outcome()
    result = outcome.result() if outcome else "1/2-1/2"
    reason = (outcome.termination.name if outcome else "threefold" if board.is_repetition(3)
              else "50 moves" if board.halfmove_clock >= 100 else "200 ply limit")
    game = chess.pgn.Game.from_board(board)
    game.headers.update(Event="Engine comparison", Round=str(index + 1),
                        White=names[new_white], Black=names[not new_white],
                        Result=result, Termination=reason, MoveTimeMs=str(ms), Baseline=revision)
    points = 0.5 if not outcome or outcome.winner is None else int(outcome.winner == new_white)
    return points, str(game), depths, reason


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endgames", action="store_true",
                        help="Compare paired endings with the pre-endgame revision")
    parser.add_argument("--defense", action="store_true",
                        help="Run paired endings against the previous endgame update")
    parser.add_argument("--ms", type=int, default=150)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--output", default="match.pgn")
    args = parser.parse_args()
    if args.ms < 1:
        parser.error("--ms must be positive")
    results = []
    depths = [[], []]
    with tempfile.TemporaryDirectory() as folder:
        endings = args.endgames or args.defense
        revision = DEFENSE_BASE if args.defense else ENDGAME_BASE if endings else BASE
        snapshot(folder, revision)
        sys.path.insert(0, folder)
        starts = ENDGAMES if endings else OPENINGS
        jobs = [(i, args.ms, endings, revision) for i in range(2 * len(starts))]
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

"""Finish capped Evergreen NNUE matches with identical local rules and search depth."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

import chess.pgn
from algorithms import native, tablebase


def finish(args):
    if tablebase.ONLINE:
        raise RuntimeError("Use EVERGREEN_ONLINE_TABLEBASE=0 for local-only matches")
    engines = {"NNUE": native.new_engine(network=args.model), "Classical": native.new_engine()}
    games = {}
    with args.input.open() as file:
        while game := chess.pgn.read_game(file):
            h = game.headers
            if game.errors or {h["White"], h["Black"]} != set(engines):
                raise ValueError("Unexpected players or invalid moves")
            key = int(h["Round"]), h["White"]
            if key in games:
                raise ValueError("Duplicate round")
            games[key] = game
    rounds = sorted({i for i, _ in games})
    if rounds != list(range(1, args.pairs + 1)):
        raise ValueError("Unexpected number of openings")
    for i in rounds:
        a, b = [games[i, side] for side in engines]
        if list(a.mainline_moves())[:6] != list(b.mainline_moves())[:6]:
            raise ValueError(f"Round {i} openings differ")
    score = Counter()
    with args.output.open("x") as file:
        for key, game in sorted(games.items()):
            h = game.headers
            node = game.end()
            board = node.board()
            if h["Result"] == "*":
                for _ in range(600):
                    if board.outcome(claim_draw=True):
                        break
                    move = tablebase.tablebase_move_for_root(board)
                    if move is None:
                        engine = engines[h["White" if board.turn else "Black"]]
                        move, info = native.run(board, 6, instance=engine)
                        assert info["depth"] >= 6 or abs(info["eval_cp"]) >= 99000
                    assert move in board.legal_moves
                    node = node.add_variation(move)
                    board.push(move)
                outcome = board.outcome(claim_draw=True)
                if outcome:
                    h.update(Result=outcome.result(), Termination=outcome.termination.name)
                print("Continued", key, h["Result"], flush=True)
            if board.result(claim_draw=True) != h["Result"]:
                raise ValueError(f"Invalid result in {key}")
            result = h["Result"]
            if result in ("1-0", "0-1"):
                result = "W" if (result == "1-0") == (h["White"] == "NNUE") else "L"
            score[result] += 1
            print(game, file=file, end="\n\n", flush=True)
    print(score)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("--pairs", type=int, default=24)
    finish(parser.parse_args())

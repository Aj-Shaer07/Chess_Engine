"""Fixed, paired depth-8 promotion test. Run with python -m nnue.match_v3 OUT."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
import hashlib
import json
import time

import chess
import chess.pgn

from algorithms import native, search, tablebase

OPENINGS = [
    "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7",
    "d4 Nf6 c4 e6 Nf3 d5 g3 Be7 Bg2 O-O",
    "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 Be3 e5",
    "Nf3 Nf6 c4 c5 Nc3 Nc6 g3 g6",
    "e4 e6 d4 d5 Nd2 c5 exd5 exd5",
    "d4 d5 c4 c6 Nc3 Nf6 Nf3 e6 Bg5 h6",
    "e4 c6 d4 d5 exd5 cxd5 Bd3 Nc6 c3 Nf6",
    "d4 Nf6 c4 g6 Nc3 Bg7 e4 d6 Nf3 O-O",
    "c4 e5 Nc3 Nf6 Nf3 Nc6 g3 Bb4",
    "e4 e5 Nf3 Nc6 d4 exd4 Nxd4 Bc5 Be3 Qf6",
    "d4 d5 c4 e6 Nc3 Nf6 cxd5 exd5 Bg5 Be7",
    "e4 c5 Nc3 Nc6 g3 g6 Bg2 Bg7 d3 d6",
    "Nf3 d5 g3 c5 Bg2 Nc6 O-O e5 d3 Nf6",
    "e4 e5 Nf3 Nc6 Bc4 Nf6 d3 Bc5 c3 d6",
    "d4 Nf6 c4 e6 Nc3 Bb4 e3 O-O Bd3 d5",
    "e4 c5 Nf3 e6 d4 cxd4 Nxd4 Nc6 Nc3 Qc7",
    "d4 Nf6 c4 c5 d5 e6 Nc3 exd5 cxd5 d6",
    "e4 e5 Nf3 Nf6 Nxe5 d6 Nf3 Nxe4 d4 d5 Bd3 Nc6",
    "c4 Nf6 Nc3 e6 Nf3 Bb4 g3 O-O Bg2 d5",
    "d4 d5 Nf3 Nf6 c4 c6 e3 Bf5 Nc3 e6",
    "e4 d5 exd5 Nf6 d4 Nxd5 c4 Nb6 Nf3 g6",
    "d4 f5 g3 Nf6 Bg2 g6 Nf3 Bg7 O-O O-O",
    "e4 c5 Nf3 Nc6 d4 cxd4 Nxd4 Nf6 Nc3 e5 Ndb5 d6",
    "e4 e6 d4 d5 Nc3 Bb4 e5 c5 a3 Bxc3+ bxc3 Ne7",
]
V3 = native.MODEL_DIR / "evergreen-v3.nnue"
RIVALS = {"Classical": None, "V2": native.MODELS["2"]}


def opening(line):
    b = chess.Board()
    for san in line.split():
        b.push_san(san)
    return b


def play(folder, rival, i, white, model, line):
    name = f"{rival}-{i+1:02}{'w' if white else 'b'}"
    dest = folder / (name + ".pgn")
    if dest.exists():
        return name
    b = opening(line)
    models = {white: model, not white: RIVALS[rival]}
    engines = {side: native.new_engine(network=model) for side, model in models.items()}
    log = folder / (name + ".jsonl")
    if log.exists():
        for row in log.read_text().splitlines():
            uci, depth, cp, ms = json.loads(row)
            b.push_uci(uci)
    with log.open("a") as f:
        while not (outcome := search.game_outcome(b)):
            move = tablebase.tablebase_move_for_root(b)
            depth = cp = ms = 0
            if not move:
                move, info = native.run(b, 8, instance=engines[b.turn])
                depth, cp, ms = (info[k] for k in ("depth", "eval_cp", "time_ms"))
                if depth < 8 and abs(cp) < 99000:
                    raise RuntimeError("Incomplete search")
            if move not in b.legal_moves:
                raise RuntimeError("Invalid move")
            b.push(move)
            print(json.dumps([move.uci(), depth, cp, ms]), file=f, flush=True)
    game = chess.pgn.Game.from_board(b)
    game.headers.update(Event="Evergreen depth 8", Round=str(i+1),
                        White="V3" if white else rival, Black=rival if white else "V3",
                        Result=outcome.result(), Termination=outcome.termination.name)
    tmp = dest.with_suffix(".tmp")
    tmp.write_text(str(game) + "\n\n")
    tmp.replace(dest)
    return name


def paired_p(deltas):
    # Swap candidate and opponent within each opening pair under the null.
    dist = Counter({0: 1})
    for x in deltas:
        new = Counter()
        for value, n in dist.items():
            new[value+x] += n
            new[value-x] += n
        dist = new
    return sum(n for v,n in dist.items() if v >= sum(deltas)) / 2**len(deltas)


def report(folder, rival):
    results = {}
    for path in folder.glob(rival + "-*.pgn"):
        with path.open() as f:
            g = chess.pgn.read_game(f)
        h = g.headers
        end = search.game_outcome(g.end().board())
        i, white = int(h["Round"])-1, h["White"] == "V3"
        line = opening(OPENINGS[i]).move_stack
        if (g.errors or not end or end.result() != h["Result"] or
                list(g.mainline_moves())[:len(line)] != line or
                {h["White"],h["Black"]} != {"V3",rival} or (i,white) in results):
            raise ValueError(path)
        results[i,white] = 0 if end.winner is None else (1 if end.winner == white else -1)
    counts = Counter(results.values())
    deltas = [results[i,True]+results[i,False] for i in range(len(OPENINGS))
              if (i,True) in results and (i,False) in results]
    score = (counts[1]+0.5*counts[0])/max(1,len(results))
    p = paired_p(deltas)
    passed = len(deltas)==len(OPENINGS) and score >= 0.60 and p <= 0.025
    print(rival, "W/D/L", [counts[k] for k in (1,0,-1)], "score", score,
          "pairs", len(deltas), "one-sided p", p, "pass", passed, flush=True)
    return passed


def run(folder, workers):
    if tablebase.ONLINE or tablebase.LOCAL_PIECES != 4:
        raise RuntimeError("Use EVERGREEN_ONLINE_TABLEBASE=0 and four-piece local tables")
    assert len({opening(s).fen() for s in OPENINGS}) == 24
    files = [Path(native._evergreen.__file__), V3, RIVALS["V2"], Path(__file__)]
    manifest = json.dumps({p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files})
    folder.mkdir(exist_ok=True)
    fingerprint = folder / "manifest.json"
    if fingerprint.exists() and fingerprint.read_text() != manifest:
        raise RuntimeError("Changed engine, weights or rules; use a fresh folder")
    fingerprint.write_text(manifest)
    start = time.monotonic()
    with ProcessPoolExecutor(workers) as pool:
        jobs = [pool.submit(play, folder, rival, i, side, V3, OPENINGS[i]) for i in range(len(OPENINGS))
                for rival in RIVALS for side in chess.COLORS]
        for n, task in enumerate(as_completed(jobs),1):
            print(n, task.result(), round(time.monotonic()-start), flush=True)
    print("Eligible:", all([report(folder,r) for r in RIVALS]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    run(args.folder, args.workers)

"""Fresh 24-pair suite for the second candidate, with unchanged release criteria."""
import argparse
from pathlib import Path
from nnue import match_v3 as trial

trial.V3 = trial.native.MODEL_DIR / "evergreen-v3b.nnue"
trial.OPENINGS = [
    "e4 e5 Nf3 Nc6 Bb5 Nf6 d3 Bc5 c3 O-O",
    "d4 d5 c4 e6 Nf3 Nf6 Nc3 Be7 Bf4 O-O",
    "e4 c5 Nf3 Nc6 d4 cxd4 Nxd4 Nf6 Nc3 d6 Bg5 e6",
    "d4 Nf6 c4 e6 Nf3 b6 a3 Bb7 Nc3 d5",
    "e4 e6 d4 d5 Nc3 Nf6 e5 Nfd7 f4 c5 Nf3 Nc6",
    "e4 c6 d4 d5 Nc3 dxe4 Nxe4 Bf5 Ng3 Bg6 h4 h6",
    "c4 e6 Nc3 d5 d4 Nf6 Nf3 Bb4 Bg5 h6",
    "e4 e5 Nc3 Nf6 Bc4 Nc6 d3 Bc5",
    "d4 Nf6 c4 g6 Nc3 d5 Nf3 Bg7 Qb3 dxc4 Qxc4 O-O",
    "e4 c5 Nf3 e6 d4 cxd4 Nxd4 a6 Bd3 Bc5 Nb3 Be7",
    "d4 d5 Nf3 Nf6 c4 e6 g3 dxc4 Bg2 a6 O-O Nc6",
    "Nf3 Nf6 g3 g6 Bg2 Bg7 O-O O-O d3 d6",
    "e4 e5 Nf3 Nc6 Bb5 a6 Bxc6 dxc6 O-O f6",
    "d4 Nf6 c4 e6 Nc3 Bb4 Qc2 O-O a3 Bxc3+ Qxc3 b6",
    "e4 c5 c3 d5 exd5 Qxd5 d4 Nf6 Nf3 Bg4",
    "c4 c5 Nf3 Nf6 Nc3 Nc6 d4 cxd4 Nxd4 e6",
    "d4 Nf6 Nf3 g6 g3 Bg7 Bg2 O-O O-O d5",
    "e4 e5 Nf3 Nc6 d4 exd4 Nxd4 Nf6 Nxc6 bxc6 e5 Qe7",
    "e4 d6 d4 Nf6 Nc3 g6 Nf3 Bg7 Be2 O-O O-O c6",
    "d4 d5 c4 dxc4 Nf3 Nf6 e3 e6 Bxc4 c5 O-O a6",
    "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 g6 Be3 Bg7 f3 O-O",
    "d4 d5 c4 c6 Nf3 Nf6 Nc3 dxc4 a4 Bf5 e3 e6",
    "e4 e5 Nf3 Nc6 Bc4 Bc5 c3 Nf6 d4 exd4 e5 d5",
    "d4 Nf6 c4 g6 Nc3 Bg7 e4 d6 f3 O-O Be3 c5",
]

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    trial.run(args.folder, args.workers)

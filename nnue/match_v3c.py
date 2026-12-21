"""Run candidate C only against the frozen opening manifest."""
import argparse
import hashlib
import json
from pathlib import Path

from nnue import match_v3 as trial


OPENING_FILE = Path(__file__).with_name("v3c_openings.json")
trial.V3 = trial.native.MODEL_DIR / "evergreen-v3c.nnue"
trial.OPENINGS = json.loads(OPENING_FILE.read_text())


def run(folder, workers):
    folder.mkdir(exist_ok=True)
    stamp = folder / "openings.sha256"
    digest = hashlib.sha256(OPENING_FILE.read_bytes()).hexdigest()
    if stamp.exists() and stamp.read_text() != digest:
        raise ValueError("Opening suite changed")
    stamp.write_text(digest)
    trial.run(folder, workers)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    run(args.folder, args.workers)

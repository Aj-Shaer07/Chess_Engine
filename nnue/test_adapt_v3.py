"""Checks for the private self-play candidate and its tournament."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import chess

from algorithms import native
from nnue.match_v3 import opening, OPENINGS


class AdaptationTests(unittest.TestCase):
    def test_new_openings(self):
        paths = Path(__file__).parent
        lines = json.loads((paths / "v3c_openings.json").read_text())
        positions = [opening(line) for line in lines]
        self.assertTrue(all(b.is_valid() and b.ply() == 12 for b in positions))
        self.assertEqual(len({b.board_fen() for b in positions}), 24)
        old = {opening(line).board_fen() for line in OPENINGS}
        self.assertFalse(old.intersection(b.board_fen() for b in positions))

    def test_roundtrip_and_symmetry(self):
        model = native.MODEL_DIR / "evergreen-v3c.nnue"
        engine = native.new_engine(network=model, verify=True)
        for fen in (
            "8/3kb3/1B3p1p/2PNpPp1/4P1P1/2K3P1/4b3/8 w - - 16 58",
            "1N6/8/5k1p/1b2pPp1/4P1P1/6P1/5K2/8 w - - 71 97",
            "r3k2r/8/8/8/8/8/3P4/R3K2R w KQkq - 0 1",
            "8/P3k3/8/2R5/1P2B3/3K2b1/8/8 w - - 0 1",
        ):
            b = chess.Board(fen)
            self.assertEqual(engine.evaluate(b), -engine.evaluate(b.mirror()))
            move, _ = native.run(b, 3, instance=engine)
            self.assertIn(move, b.legal_moves)
        with TemporaryDirectory() as folder:
            bad = Path(folder) / "truncated.nnue"
            bad.write_bytes(model.read_bytes()[:-1])
            with self.assertRaises(ValueError):
                native.load_network(bad)

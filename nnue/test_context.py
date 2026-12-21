"""Cross-check native features, integer head and incremental changes."""
import struct
import unittest

import chess
import numpy as np
from algorithms import native
from nnue.check_large import canonical


class ContextTests(unittest.TestCase):
    def setUp(self):
        self.net = native.MODEL_DIR / "evergreen-v3d.nnue"
        self.previous = native.MODEL_DIR / "evergreen-v3c.nnue"
        self.body = native.load_network(self.previous)
        self.engine = native.new_engine(network=self.net, verify=True)
        self.base = native.new_engine(network=self.previous)

    def test_validation(self):
        for invalid in [bytes(1), bytes(64), struct.pack("<32H", *([769]*32))]:
            with self.assertRaises(ValueError):
                native._evergreen.context_batch(invalid, self.body)

    def test_integer_head(self):
        weights = np.frombuffer(native.load_network(self.net)[len(self.body):], dtype="<i2").astype("int64")
        matrix = weights[:1536].reshape(16, 96)
        offsets, gains = weights[1536:1552], weights[1552:1568]
        for fen in [chess.STARTING_FEN, "8/3kb3/1B3p1p/2PNpPp1/4P1P1/2K3P1/4b3/8 w - - 16 58",
                    "1N6/8/5k1p/1b2pPp1/4P1P1/6P1/5K2/8 w - - 0 97",
                    "r3k2r/8/8/8/8/8/3P4/R3K2R w KQkq - 0 1"]:
            b = chess.Board(fen)
            packed = native._evergreen.context_batch(canonical(b), self.body)
            x = np.frombuffer(packed, dtype="<i2")[:96]
            active = np.clip(matrix @ x + offsets, 0, 4096)
            y = (weights[-1]*4096 + gains @ active)*100
            correction = max(-120, min(120, int(y/4096**2)))
            value = self.engine.evaluate(b)
            self.assertEqual(value, self.base.evaluate(b)+correction)
            self.assertEqual(value, -self.engine.evaluate(b.mirror()))
            move, _ = native.run(b, 3, instance=self.engine)
            self.assertIn(move, b.legal_moves)

    def test_small_endings(self):
        b = chess.Board("7Q/5P2/4r3/6K1/2k5/7R/8/8 b - - 2 101")
        self.assertEqual(self.engine.evaluate(b), native.new_engine().evaluate(b))

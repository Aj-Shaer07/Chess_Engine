"""Run against the experimental native build with python -m unittest nnue.test_v3."""
import struct
import unittest

import chess

from algorithms import native
from nnue.match_v3 import V3, OPENINGS, opening, paired_p


class MatchTests(unittest.TestCase):
    def test_pairing(self):
        self.assertEqual(paired_p([0] * 24), 1)
        self.assertEqual(paired_p([2, 1, 1, 0, 1, 1, 1]), 1 / 64)
        self.assertEqual(paired_p([2, -2]), 0.75)
        boards = [opening(line) for line in OPENINGS]
        self.assertEqual(len({b.fen() for b in boards}), 24)
        for board in boards:
            self.assertFalse(board.is_game_over())


class V3Tests(unittest.TestCase):
    def setUp(self):
        self.engine = native.new_engine(network=V3, verify=True)

    def test_format(self):
        self.assertEqual(struct.unpack("<H", native.load_network(V3)[-2:]), (200,))
        with self.assertRaises(ValueError):
            native._evergreen.Engine(native.evaluation, network=native.load_network(V3)[:-2]+bytes(2))

    def test_color_and_incremental_updates(self):
        for fen in (
            "r3k2r/8/8/8/8/8/3P4/R3K2R w KQkq - 0 1",
            "4k3/1p3p2/8/3pP3/8/8/1P3P2/4K3 w - d6 0 2",
            "1r2k3/P3p3/8/8/8/8/2P3P1/4K3 w - - 0 1",
            "8/3kb3/1B3p1p/2PNpPp1/4P1P1/2K3P1/4b3/8 w - - 16 58",
        ):
            b = chess.Board(fen)
            self.assertEqual(self.engine.evaluate(b), -self.engine.evaluate(b.mirror()))
            move, _ = native.run(b, 3, instance=self.engine)
            self.assertIn(move, b.legal_moves)

    def test_trapped_knight(self):
        # Isolate the geometry term with a zeroed residual network.
        zero = bytes(len(native.load_network(V3)) - 2) + struct.pack("<H", 200)
        geometry = native._evergreen.Engine(native.evaluation, network=zero)
        base = native.new_engine()
        b = chess.Board("1N6/8/5k1p/1b2pPp1/4P1P1/6P1/5K2/8 w - - 0 97")
        trapped = geometry.evaluate(b) - base.evaluate(b)
        b.set_piece_at(chess.C6, b.remove_piece_at(chess.B8))
        self.assertLess(trapped, geometry.evaluate(b) - base.evaluate(b) - 30)

    def test_supported_outside_passer(self):
        zero = bytes(len(native.load_network(V3)) - 2) + struct.pack("<H", 200)
        geometry = native._evergreen.Engine(native.evaluation, network=zero)
        base = native.new_engine()
        b = chess.Board("8/3kb3/1B3p1p/2PNpPp1/4P1P1/2K3P1/4b3/8 w - - 16 58")
        b.remove_piece_at(chess.H6)  # enter the 14-piece feature range
        supported = geometry.evaluate(b) - base.evaluate(b)
        b.set_piece_at(chess.A5, b.remove_piece_at(chess.B6))
        self.assertGreater(supported, geometry.evaluate(b) - base.evaluate(b))

    def test_small_endings(self):
        b = chess.Board("8/8/8/4k2p/8/4K2P/4R3/6r1 w - - 0 1")
        self.assertEqual(self.engine.evaluate(b), native.new_engine().evaluate(b))

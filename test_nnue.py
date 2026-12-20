"""The shipped network must run without any training dependencies."""
import struct
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

import chess

from algorithms import native


def correction(board, body):
    """Independent full recomputation from the exported little-endian file."""
    weights = struct.unpack("<49345h", body)
    total = weights[-1] * 4096
    for j, side in enumerate((board.turn, not board.turn)):
        values = list(weights[:64])
        for sq, piece in board.piece_map().items():
            group = piece.piece_type - 1 + 6 * (piece.color != side)
            square = sq if side else chess.square_mirror(sq)
            start = (1 + group * 64 + square) * 64
            for i in range(64):
                values[i] += weights[start + i]
        for i, value in enumerate(values):
            total += max(0, min(4096, value)) * weights[(769 + j) * 64 + i]
    cp = max(-120, min(120, int(total * 100 / 4096**2)))
    return cp if board.turn else -cp


class WeightsTests(unittest.TestCase):
    def test_bad_weights(self):
        data = native.MODEL.read_bytes()
        with TemporaryDirectory() as folder:
            path = Path(folder) / "bad.nnue"
            for invalid in (data[:-1], b"!" + data[1:], data[:-1] + bytes([data[-1] ^ 1])):
                path.write_bytes(invalid)
                with self.assertRaises(ValueError):
                    native.load_network(path)


@unittest.skipUnless(native._evergreen, "build the native engine first")
class NetworkTests(unittest.TestCase):
    model = native.MODELS["1"]

    def setUp(self):
        self.engine = native.new_engine(network=self.model, verify=True)
        self.classical = native.new_engine()

    def test_integer_inference(self):
        body = native.load_network(self.model)
        board = chess.Board()
        delta = []
        for move in "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 Nc6".split():
            board.push_san(move)
            value = self.engine.evaluate(board)
            delta.append(value - self.classical.evaluate(board))
            self.assertEqual(delta[-1], correction(board, body))
            self.assertEqual(value, -self.engine.evaluate(board.mirror()))
        self.assertTrue(any(delta))

    def test_search_updates_and_special_moves(self):
        # verify=True compares every incremental accumulator with a refresh.
        for fen in (chess.STARTING_FEN,
                    "r3k2r/8/8/8/3P4/8/8/R3K2R w KQkq - 0 1",
                    "4k3/1p3p2/8/3pP3/8/8/1P4P1/4K3 w - d6 0 2",
                    "1r2k3/P3p3/8/8/8/8/2P3P1/4K3 w - - 0 1"):
            board = chess.Board(fen)
            move, _ = native.run(board, 3, instance=self.engine)
            self.assertIn(move, board.legal_moves)

    def test_small_endings_use_classical(self):
        board = chess.Board("8/8/8/4k2p/8/4K2P/4R3/6r1 w - - 0 1")
        self.assertEqual(self.engine.evaluate(board), self.classical.evaluate(board))


class MillionPositionNetworkTests(NetworkTests):
    model = native.MODELS["2"]

"""Run with python -m unittest nnue.test_large in the training environment."""
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
import json

import chess
from nnue.prepare_large import encode, convert, RECORD
from nnue.train import features
from nnue.train_large import dataset


class PackingTests(unittest.TestCase):
    def test_relative_features(self):
        board = chess.Board()
        for move in "e4 c5 Nf3 d6 d4 cxd4 Nxd4".split():
            board.push_san(move)
            self.assertEqual(encode(board), encode(board.mirror()))
            with TemporaryDirectory() as folder:
                path = Path(folder) / "train.bin"
                path.write_bytes(RECORD.pack(*encode(board), 35, -80))
                x, teacher, baseline = dataset(path, 1)
                for j, side in enumerate([board.turn, not board.turn]):
                    self.assertEqual(sorted(x[0, j].tolist()), sorted(features(board, side)))
                self.assertEqual(teacher.item() - baseline.item(), 115)

    def test_white_labels_to_side_to_move(self):
        board = chess.Board()
        board.push_san("e4")
        def row(depth, cp):
            return dict(depth=depth, knodes=100, pvs=[dict(cp=cp, line="c7c5")])
        sample = dict(fen=board.fen(), evals=[row(13, 50), row(20, 32)])
        packed, = convert([json.dumps(sample)])
        self.assertEqual(RECORD.unpack(packed)[-2], -32)
        sample["evals"] = [row(9, 32)]
        self.assertFalse(convert([json.dumps(sample)]))

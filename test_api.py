import unittest

from fastapi import HTTPException

from api import EngineMoveRequest, position


class PositionTests(unittest.TestCase):
    def test_start_and_response(self):
        self.assertEqual(len(position(EngineMoveRequest())["legal"]), 20)
        after = position(EngineMoveRequest(moves=["e2e4"]))
        self.assertEqual(after["san"], "e4")
        self.assertIn("e7e5", after["legal"])

    def test_illegal_move(self):
        with self.assertRaises(HTTPException) as error:
            position(EngineMoveRequest(moves=["e2e5"]))
        self.assertEqual(error.exception.status_code, 400)

    def test_checkmate(self):
        after = position(EngineMoveRequest(moves=["f2f3", "e7e5", "g2g4", "d8h4"]))
        self.assertEqual(after["result"], "0-1")
        self.assertEqual(after["san"], "Qh4#")
        self.assertEqual(after["legal"], [])

    def test_promotions(self):
        after = position(EngineMoveRequest(fen="8/P7/8/8/8/8/5k2/7K w - - 0 1"))
        self.assertTrue({"a7a8" + piece for piece in "qrbn"} <= set(after["legal"]))

    def test_custom_black_to_move(self):
        fen = "8/2k4q/8/3K4/8/8/8/8 b - - 1 90"
        after = position(EngineMoveRequest(fen=fen, moves=["h7h4", "d5e5"]))
        self.assertEqual(after["san"], "Ke5")
        self.assertEqual(after["fen"], "8/2k5/8/4K3/7q/8/8/8 b - - 3 91")

    def test_custom_invalid_position(self):
        with self.assertRaises(HTTPException) as error:
            position(EngineMoveRequest(fen="8/8/8/8/8/8/8/8 w - - 0 1"))
        self.assertEqual(error.exception.status_code, 400)

    def test_custom_castling_rights(self):
        placement = "4k3/8/8/8/8/8/8/R3K2R w "
        for rights in ("KQ", "-"):
            response = position(EngineMoveRequest(fen=placement + rights + " - 0 1"))
            for move in ("e1g1", "e1c1"):
                self.assertEqual(move in response["legal"], rights == "KQ")

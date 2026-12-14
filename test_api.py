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

import asyncio
import unittest

from fastapi import HTTPException

from pydantic import ValidationError

from api import EngineMoveRequest, PositionRequest, engine_move, position


class PositionTests(unittest.TestCase):
    def test_engine_reply_includes_next_position(self):
        moves = ["e2e4"]
        reply = asyncio.run(engine_move(EngineMoveRequest(moves=moves, depth=1)))
        after = position(PositionRequest(moves=moves + [reply.uci]))
        for field in ("fen", "san", "legal", "result", "reason", "draw_on_timeout"):
            self.assertEqual(getattr(reply, field), after[field])
        self.assertEqual(reply.is_check, after["check"])

    def test_timeout_material_depends_on_opponent(self):
        for side in ("w", "b"):
            fen = f"7k/8/8/8/8/8/8/KR6 {side} - - 0 1"
            self.assertEqual(position(PositionRequest(fen=fen))["draw_on_timeout"], side == "w")

    def test_depth_range(self):
        self.assertEqual(EngineMoveRequest().depth, 4)
        self.assertEqual(EngineMoveRequest(depth=8).depth, 8)
        for depth in (0, 9):
            with self.assertRaises(ValidationError):
                EngineMoveRequest(depth=depth)

    def test_conditional_premoves(self):
        before = position(PositionRequest(moves=["e2e4"], include_premoves=True))
        self.assertIn("g1f3", before["premoves"])
        self.assertIn("e4d5", before["premoves"])
        self.assertNotIn("g8f6", before["premoves"])
        for reply in ("d7d5", "e7e5"):
            after = position(PositionRequest(moves=["e2e4", reply]))
            self.assertNotIn("premoves", after)
            self.assertEqual("e4d5" in after["legal"], reply == "d7d5")

    def test_special_premoves(self):
        for fen, moves in [
            ("8/P7/8/8/8/8/5k2/7K b - - 0 1", {"a7a8" + p for p in "qrbn"}),
            ("4k3/8/8/8/8/8/8/R3K2R b KQ - 0 1", {"e1g1", "e1c1"}),
            ("4k3/3p4/8/4P3/8/8/8/4K3 b - - 0 1", {"e5d6"}),
        ]:
            response = position(PositionRequest(fen=fen, include_premoves=True))
            self.assertTrue(moves <= set(response["premoves"]))
            self.assertEqual(response["fen"], fen)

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
        after = position(PositionRequest(include_premoves=True, moves=["f2f3", "e7e5", "g2g4", "d8h4"]))
        self.assertEqual(after["result"], "0-1")
        self.assertEqual(after["san"], "Qh4#")
        self.assertEqual(after["legal"], [])
        self.assertEqual(after["premoves"], [])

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

import asyncio
import unittest

import chess
from fastapi import HTTPException

from pydantic import ValidationError

from algorithms import native
from api import EngineMoveRequest, PositionRequest, engine_move, position


class OpponentTests(unittest.TestCase):
    @unittest.skipUnless(native.engine and hasattr(native._evergreen, "context_batch"), "Requires v3")
    def test_v3_opponent(self):
        from api import homepage
        self.assertIn('data-bots="nnue-v2 nnue-v3 classical"', homepage())
        fen = "8/R1K3p1/8/P6k/5P2/8/r7/8 b - - 2 55"
        reply = asyncio.run(engine_move(EngineMoveRequest(bot="nnue-v3", fen=fen, depth=8)))
        self.assertEqual(reply.bot, "nnue-v3")
        self.assertIn(chess.Board(fen).parse_san(reply.san), chess.Board(fen).legal_moves)

    def test_unknown_bot(self):
        with self.assertRaises(ValidationError):
            EngineMoveRequest(bot="random")

    @unittest.skipUnless(native.engine, "Requires the C++ extension")
    def test_concurrent_opponents(self):
        fen = "8/8/1p6/p5k1/P2p1bpp/1P1B4/2P3P1/4rR1K b - - 4 60"

        async def play():
            return await asyncio.gather(*(
                engine_move(EngineMoveRequest(fen=fen, depth=8, **options))
                for options in ({}, {"bot": "classical"}, {"bot": "nnue-v2"})
            ))

        replies = asyncio.run(play())
        self.assertEqual([(r.bot, r.san) for r in replies], [
            ("nnue-v2", "Re5"), ("classical", "Re6"), ("nnue-v2", "Re5")
        ])


class PositionTests(unittest.TestCase):
    def test_queen_chase_draw(self):
        board = chess.Board()
        line = ("e4 c5 Nf3 e6 d4 cxd4 Nxd4 Nf6 Nc3 Nc6 f3 Bb4 Nxc6 bxc6 Bd2 O-O "
                "a3 Bc5 Bd3 Qb6 b3 Bf2+ Kf1 d5 Na4 Qd4 Bc3 Qe3 Bd2 Qd4 Bc3 Qe3 Bd2 Qd4 Bc3")
        for san in line.split():
            board.push_san(san)
        moves = [m.uci() for m in board.move_stack]
        before = position(PositionRequest(moves=moves[:-2]))
        self.assertEqual(before["result"], "*")
        self.assertIn("e3d4", before["legal"])
        reply = asyncio.run(engine_move(EngineMoveRequest(moves=moves[:-2], depth=6)))
        self.assertEqual(reply.san, "Qd4")
        self.assertTrue(reply.is_game_over)
        self.assertEqual(reply.reason, "threefold repetition")
        self.assertEqual(reply.legal, [])

        # Include the extra Bc3 sent by older clients.
        for history in (moves[:-1], moves):
            state = position(PositionRequest(moves=history, include_premoves=True))
            self.assertEqual(state["result"], "1/2-1/2")
            self.assertEqual(state["reason"], "threefold repetition")
            self.assertEqual(state["legal"], [])
            self.assertEqual(state["premoves"], [])
            stopped = asyncio.run(engine_move(EngineMoveRequest(moves=history, depth=6)))
            self.assertIsNone(stopped.uci)
            self.assertEqual(stopped.fen, state["fen"])
            self.assertEqual(stopped.result, state["result"])
            self.assertEqual(stopped.reason, state["reason"])

    def test_fifty_move_boundary_and_mate_precedence(self):
        fen = "7k/8/8/8/8/8/8/KR6 w - - {} 51"
        self.assertEqual(position(PositionRequest(fen=fen.format(99)))["result"], "*")
        self.assertEqual(position(PositionRequest(fen=fen.format(100)))["reason"], "fifty moves")
        mate = position(PositionRequest(fen="7k/6Q1/5K2/8/8/8/8/8 b - - 100 51"))
        self.assertEqual(mate["result"], "1-0")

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

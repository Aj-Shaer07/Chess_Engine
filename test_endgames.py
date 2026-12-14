"""Exercise the same root move selection used by the website and desktop UI."""
import unittest

import chess

from algorithms import search, tablebase


class EndgameTests(unittest.TestCase):
    def test_black_mate_in_one_after_65_kxh5(self):
        board = chess.Board("8/8/8/4qk1K/7P/8/8/8 b - - 0 65")
        for depth in (1, 4, 6):
            move, _ = search.search_with_info(board, depth)
            self.assertEqual(board.san(move), "Qh8#")

    def test_converts_against_resistance(self):
        # For each winning start, play both sides to completion. The
        # defender must delay mate, not cooperate with the attacker.
        cases = [
            ("8/2k4q/8/3K4/8/8/8/8 b - - 1 90", 13),
            ("5q1k/8/6K1/8/8/8/8/8 b - - 57 118", 9),
            ("7k/8/8/8/8/8/8/KQ6 w - - 0 1", 13),
            ("7k/8/8/8/8/8/8/KR6 w - - 0 1", 19),
            ("7k/8/8/8/8/8/8/KBB5 w - - 0 1", 21),
            ("7k/8/8/8/8/8/8/K1BN4 w - - 0 1", 51),
        ]
        for fen, plies in cases:
            with self.subTest(fen=fen):
                board = chess.Board(fen)
                winner = board.turn
                for _ in range(plies):
                    self.assertFalse(board.is_game_over(claim_draw=True), board.fen())
                    before = board.copy()
                    move, _ = search.search_with_info(board, 4)
                    self.assertEqual(board, before)
                    self.assertEqual(board.move_stack, before.move_stack)
                    self.assertIn(move, board.legal_moves)
                    board.push(move)
                self.assertTrue(board.is_checkmate(), board.fen())
                self.assertEqual(board.outcome().winner, winner)

    def test_capture_resets_clock(self):
        board = chess.Board("7k/8/8/8/8/8/1r6/KQ6 w - - 99 1")
        move = tablebase.tablebase_move_for_root(board)
        self.assertTrue(board.is_capture(move))
        board.push(move)
        self.assertEqual(board.halfmove_clock, 0)
        self.assertEqual(tablebase.probe_wdl(board), -2)

    def test_drawing_capture_over_loss(self):
        board = chess.Board("7k/6Q1/8/8/8/8/8/K7 b - - 0 1")
        self.assertEqual(tablebase.tablebase_move_for_root(board).uci(), "h8g7")

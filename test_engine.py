"""Regression tests for the evaluation and search. Run with python -m unittest."""
import random
import unittest
from unittest.mock import patch

import chess

from algorithms import search, transposition
from algorithms.evaluation import evaluate, MATE_SCORE, static_score


class EngineTests(unittest.TestCase):
    def setUp(self):
        transposition.clear()

    def test_cancel_preserves_board_and_history(self):
        board = chess.Board()
        board.push_san("e4")
        before = board.copy()
        with self.assertRaises(search.SearchStopped):
            search.iterative_deepening(board, 6, cancelled=lambda: True)
        self.assertEqual(board, before)
        self.assertEqual(board.move_stack, before.move_stack)

    def test_stalemate_with_pinned_pawn(self):
        # b7 cannot move off the a8-d5 diagonal.
        board = chess.Board("k7/1pK5/8/1N1B4/8/8/8/8 b - - 0 1")
        self.assertTrue(board.is_stalemate())
        self.assertFalse(search._has_move_outside_check(board))
        board.set_piece_at(chess.H7, chess.Piece(chess.PAWN, chess.BLACK))
        self.assertTrue(search._has_move_outside_check(board))
        self.assertTrue(search._has_move_outside_check(board.mirror()))

    def test_color_symmetry(self):
        board = chess.Board()
        self.assertEqual(static_score(board), 10)  # tempo only
        rng = random.Random(42)
        for _ in range(100):
            self.assertEqual(static_score(board), -static_score(board.mirror()), board.fen())
            if board.is_game_over():
                break
            board.push(rng.choice(list(board.legal_moves)))

    def test_mate_in_one_and_board_restoration(self):
        board = chess.Board()
        for move in ("f3", "e5", "g4"):
            board.push_san(move)
        before = board.copy()
        move, score, *_ = search.iterative_deepening(board, 2)
        self.assertEqual(board, before)
        self.assertEqual(board.move_stack, before.move_stack)
        self.assertEqual(move.uci(), "d8h4")
        self.assertEqual(score, -MATE_SCORE + 1)
        board.push(move)
        self.assertEqual(evaluate(board, 1), score)

    def test_hash_move_cutoff_skips_sibling_generation(self):
        board = chess.Board()
        first = chess.Move.from_uci("e2e4")
        moves = search._ordered_search_moves(board, first, [], {})
        with patch.object(search, "generate_legal_moves", side_effect=AssertionError):
            self.assertEqual(next(moves), first)
        self.assertCountEqual([first, *moves], list(board.legal_moves))

    def test_tactical_cache_checks_bounds_and_ply(self):
        board = chess.Board("7k/6Q1/6K1/8/8/8/8/8 b - - 0 1")
        stats = search.SearchStats()
        for ply in (3, 4):
            score = search.quiescence(board, -MATE_SCORE, MATE_SCORE, ply, stats)
            self.assertEqual(score, -MATE_SCORE + ply)
        board = chess.Board()
        # A narrow-window fail low is only an upper bound.
        search.quiescence(board, 500, 501, 2, stats)
        score = search.quiescence(board, -1000, 1000, 2, stats)
        self.assertEqual(score, static_score(board))
        with patch.object(search, "_tactical_score", side_effect=AssertionError):
            self.assertEqual(search.quiescence(board, -1000, 1000, 2, stats), score)

    def test_quiet_promotion(self):
        board = chess.Board("8/P7/8/8/8/8/5k2/7K w - - 0 1")
        score = search.quiescence(board, -MATE_SCORE, MATE_SCORE, 0, search.SearchStats())
        self.assertGreater(score, 900)

    def test_mandatory_evasion(self):
        board = chess.Board("4r1k1/8/8/8/8/8/8/4K3 w - - 0 1")
        self.assertTrue(board.is_check())
        stats = search.SearchStats()
        with patch.object(search, "static_score", return_value=1000):
            search.quiescence(board, -100, 100, 0, stats)
        self.assertGreater(stats.qnodes, 1)

    def test_second_visit_still_searches(self):
        board = chess.Board()
        for san in ("Nf3", "Nf6", "Ng1", "Ng8"):
            board.push_san(san)
        self.assertTrue(board.is_repetition(2))
        move, *_ = search.iterative_deepening(board, 2)
        self.assertIn(move, board.legal_moves)

    def test_draws_and_mate_precedence(self):
        for fen, expected in [
            ("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1", 0),
            ("7k/6Q1/6K1/8/8/8/8/8 b - - 100 1", -MATE_SCORE),
            ("7k/8/6K1/8/8/8/8/R7 w - - 100 1", 0),
            ("7k/8/6K1/8/8/8/8/B7 w - - 0 1", 0),
        ]:
            board = chess.Board(fen)
            self.assertEqual(search.quiescence(board, -MATE_SCORE, MATE_SCORE, 0,
                                               search.SearchStats()), expected)

    def test_mate_distance_across_roots(self):
        board = chess.Board()
        for sign in (1, -1):
            transposition.store(board, 3, sign * (MATE_SCORE - 7), None,
                                -MATE_SCORE, MATE_SCORE, ply=5)
            score, _ = transposition.lookup(board, 3, -MATE_SCORE, MATE_SCORE, ply=1)
            self.assertEqual(score, sign * (MATE_SCORE - 3))
        board.halfmove_clock = 99
        self.assertIsNone(transposition.lookup(board, 3, -MATE_SCORE, MATE_SCORE))

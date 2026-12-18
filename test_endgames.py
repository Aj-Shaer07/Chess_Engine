"""Exercise the same root move selection used by the website and desktop UI."""
import json
import unittest
from unittest.mock import patch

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

class BishopEndingTests(unittest.TestCase):
    def test_blockade_and_counterexamples(self):
        from algorithms.evaluation import static_score

        # The bishop on c6 can defend both a4 and g2.
        fortress = chess.Board("8/8/2B5/p7/P6p/1k4p1/5bP1/7K b - - 1 73")
        self.assertLess(abs(static_score(fortress)), 50)
        self.assertEqual(static_score(fortress), -static_score(fortress.mirror()))

        # A same-colored bishop can challenge the defender.
        same = chess.Board("8/8/2B5/p7/P6p/1k4p1/4b1P1/7K b - - 1 73")
        self.assertLess(static_score(same), -200)
        # Opposite colors alone must never cancel an imminent promotion.
        promotion = chess.Board("7k/P7/6b1/8/8/8/5B2/7K w - - 0 1")
        self.assertGreater(static_score(promotion), 300)
        self.assertEqual(static_score(promotion), -static_score(promotion.mirror()))


class PasserTests(unittest.TestCase):
    def bonus(self, fen, weight="_CONNECTED"):
        from algorithms import evaluation
        board = chess.Board(fen)
        self.assertTrue(board.is_valid())
        score = evaluation.static_score(board)
        self.assertEqual(score, -evaluation.static_score(board.mirror()))
        with patch.object(evaluation, weight, (0,) * 8):
            return score - evaluation.static_score(board)

    def test_connected_danger(self):
        advanced = self.bonus("7k/8/PP6/8/8/8/8/7K w - - 0 1")
        chain = self.bonus("7k/8/P7/1P6/8/8/8/7K w - - 0 1")
        blocked = self.bonus("7k/nn6/PP6/8/8/8/8/7K w - - 0 1")
        nearby = self.bonus("8/2k5/PP6/8/8/8/8/7K b - - 0 1")
        self.assertGreater(advanced, chain)
        self.assertGreater(chain, blocked)
        self.assertGreater(advanced, nearby)
        self.assertGreater(blocked, 0)
        self.assertEqual(self.bonus("7k/8/P7/8/1P6/8/8/7K w - - 0 1"), 0)
        self.assertEqual(self.bonus("7k/1p6/PP6/8/8/8/8/7K w - - 0 1"), 0)

    def test_clear_rook_support(self):
        self.assertGreater(self.bonus("7k/8/P7/8/8/8/8/R6K w - - 0 1", "_ROOK_ESCORT"), 0)
        self.assertEqual(self.bonus("7k/8/P7/8/N7/8/8/R6K w - - 0 1", "_ROOK_ESCORT"), 0)


class ConversionTests(unittest.TestCase):
    def setUp(self):
        from algorithms.transposition import clear
        clear()

    def test_majority_breakthrough(self):
        # Preserve recent moves. Returning to d6 repeats the earlier position.
        board = chess.Board("3B4/6pp/1p1k1p2/p2n1P2/3K2P1/P7/7P/8 b - - 2 44")
        for san in ("a4", "Kc4", "Kc6", "Kd4"):
            board.push_san(san)
        for depth in (4, 5, 6):
            move, _ = search.search_with_info(board, depth)
            self.assertEqual(board.san(move), "b5")
        board.push(move)
        board.push_san("Kd3")
        follow, _ = search.search_with_info(board, 4)
        self.assertEqual(board.san(follow), "b4")

    def test_three_against_three(self):
        board = chess.Board("8/ppp5/8/PPP5/8/7k/8/6K1 w - - 0 1")
        for side in (board, board.mirror()):
            move, _ = search.search_with_info(side, 4)
            self.assertEqual(side.san(move), "b6" if side.turn else "b3")

    def test_tempo_in_pawn_race(self):
        from algorithms.evaluation import static_score
        board = chess.Board("8/8/P2k4/8/8/8/8/7K w - - 0 1")
        ahead = static_score(board)
        board.turn = chess.BLACK
        self.assertGreater(ahead - static_score(board), 300)
        self.assertEqual(static_score(board), -static_score(board.mirror()))

    def test_search_sees_draw_after_simplification(self):
        # Black can take the pawn, but two knights cannot force mate here.
        board = chess.Board("7k/8/8/8/2P5/8/3n1n1K/8 b - - 0 1")
        self.assertTrue(board.is_valid())
        board.push_san("Nxc4")
        self.assertEqual(search.quiescence(board, -100000, 100000, 1, search.SearchStats()), 0)

class DefensiveEndgameTests(unittest.TestCase):
    # From the game that ended 51.Qaa8#. Start each search cold so that
    # deeper transposition entries cannot mask a shallow regression.
    def check_choices(self, fen, choices, depths=(4, 6)):
        from algorithms.transposition import clear
        board = chess.Board(fen)
        for depth in depths:
            with self.subTest(fen=fen, depth=depth):
                clear()
                move, _ = search.search_with_info(board, depth, not board.turn)
                self.assertIn(board.san(move), choices)

    def test_keep_queenside_intact(self):
        self.check_choices("2kR4/pp2bp2/2n1p1p1/2p1P2p/5P2/2P1BB2/PPK2P1P/8 b - - 0 19",
                           {"Nxd8"})

    def test_defend_before_pushing(self):
        self.check_choices("8/p3bp2/1kp1p1p1/2p1P2p/1PK2P2/2P1B3/P4P1P/8 b - - 0 23",
                           {"Bf8", "a6"})

    def test_avoid_losing_liquidation(self):
        self.check_choices("8/p3bp2/1kp1p1p1/2p1P3/PPK2P1p/2P1B3/5P1P/8 b - - 0 24",
                           {"Kb7", "Ka6", "Bd8"})

    def test_exploit_intermediate_check(self):
        self.check_choices("8/4bp2/1kp1p1p1/p1p1P3/PPK2P1p/2P1B3/5P1P/8 w - - 0 25",
                           {"Bxc5+"}, depths=(4,))

    def test_infiltration_beats_pawn_grab(self):
        from algorithms.evaluation import static_score
        board = chess.Board("8/5p2/2p1p1p1/2K1P3/k4P1p/2P5/5P1P/8 w - - 0 28")
        self.assertEqual(static_score(board), -static_score(board.mirror()))
        self.check_choices(board.fen(), {"Kxc6", "Kd6"}, depths=(4,))


class ExtendedTableTests(unittest.TestCase):
    def setUp(self):
        self.board = chess.Board("8/8/8/4k2p/8/4K2P/4R3/6r1 w - - 0 1")
        tablebase._fetch.cache_clear()
        self.addCleanup(tablebase._fetch.cache_clear)
        for name, value in (("ONLINE", True), ("_retry_after", 0), ("LOCAL_PIECES", 4)):
            self._patch(name, value)
        self.http = self._patch("urlopen")

    def _patch(self, name, *args):
        change = patch.object(tablebase, name, *args)
        self.addCleanup(change.stop)
        return change.start()

    def test_exact_move_and_cache(self):
        for pieces in (6, 5):
            if pieces == 5:
                self.board.remove_piece_at(chess.H5)
            rows = [dict(uci=m.uci(), category="loss" if m.uci() == "e3f2" else "draw", dtz=-2)
                    for m in self.board.legal_moves]
            self.http.return_value.__enter__.return_value.read.return_value = json.dumps(dict(moves=rows))
            for _ in range(2):
                before = self.board.fen()
                move, info = search.search_with_info(self.board, 6)
                self.assertEqual(move.uci(), "e3f2")
                self.assertEqual(info["depth"], 0)
                self.assertEqual(self.board.fen(), before)
        self.assertEqual(self.http.call_count, 2)

    def test_probe_boundaries(self):
        self.assertIsNone(tablebase.probe_wdl(self.board))
        self.board.set_piece_at(chess.A2, chess.Piece.from_symbol("P"))
        self.assertIsNone(tablebase.tablebase_move_for_root(self.board))
        castle = chess.Board("4k3/8/8/8/8/8/p6P/4K2R w K - 0 1")
        self.assertIsNone(tablebase.tablebase_move_for_root(castle))
        self.assertIsNotNone(tablebase.tablebase_move_for_root(chess.Board("7k/8/8/8/8/8/8/KQ6 w - - 0 1")))
        self.http.assert_not_called()

    def test_incomplete_data_and_timeout(self):
        self.http.return_value.__enter__.return_value.read.return_value = '{"moves":[]}'
        self.assertIsNone(tablebase.tablebase_move_for_root(self.board))
        tablebase._fetch.cache_clear()
        self.http.side_effect = TimeoutError()
        with patch("algorithms.native.run") as backend:
            backend.return_value = (None, {})
            search.search_with_info(self.board, 6, backend=backend)
            backend.assert_called_once_with(self.board, 6, None)
        self.assertIsNone(tablebase.tablebase_move_for_root(self.board))
        self.assertEqual(self.http.call_count, 2)

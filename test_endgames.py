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

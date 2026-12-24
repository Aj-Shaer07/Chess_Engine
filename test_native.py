"""Compare C++ against the original engine, including traversal and pruning."""
import random
import unittest

import chess

from algorithms import evaluation, native, search, transposition


def positions(count, seed=123):
    rng = random.Random(seed)
    board = chess.Board()
    for i in range(count):
        if i % 200 == 0 or board.is_game_over():
            board = chess.Board()
        yield board
        board.push(rng.choice(list(board.legal_moves)))


def compare_search(board, depth, engine):
    move, score, reached, stats, _ = search.iterative_deepening(board, depth)
    result = engine.search(board, depth, None, native.probe)
    expected = dict(uci=move.uci() if move else "0000", eval_cp=score, depth=reached)
    for field in ("nodes", "qnodes", "tt_hits", "tt_probes", "cutoffs", "max_ply", "max_qply"):
        expected[field] = getattr(stats, field)
    result.pop("time_ms")
    if expected != result:
        raise AssertionError((board.fen(), expected, result))


@unittest.skipUnless(native._evergreen, "build the native extension to run parity tests")
class NativeTests(unittest.TestCase):
    def setUp(self):
        transposition.clear()
        self.engine = native.new_engine(reference=True)

    def compare(self, board):
        self.assertEqual(self.engine.legal(board), [m.uci() for m in board.legal_moves], board.fen())
        self.assertEqual(self.engine.evaluate(board), evaluation.static_score(board), board.fen())

    def test_random_positions(self):
        for board in positions(2000):
            self.compare(board)

    def test_king_safety_shortcuts(self):
        # Check the exceptional paths as well as legal pawn pushes along
        # the king's file. Depth two exercises stalemate checks in quiet().
        for fen in [
            "7k/8/8/8/8/8/3N4/2K5 w - - 0 1",
            "4r2k/8/8/8/8/8/4P3/4K3 w - - 0 1",
            "7k/8/8/8/8/2b5/3P4/4K3 w - - 0 1",
            "4r2k/8/8/8/8/8/4N3/4K3 w - - 0 1",
            "4k3/8/8/r4pPK/8/8/8/8 w - f6 0 2",
            "7k/5K2/8/6Q1/8/8/8/8 w - - 0 1",
        ]:
            board = chess.Board(fen)
            for position in (board, board.mirror()):
                self.assertTrue(position.is_valid())
                self.compare(position)
                transposition.clear()
                self.engine.clear()
                compare_search(position, 2, self.engine)

    def test_special_moves_and_endings(self):
        for fen in [
            "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
            "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2",
            "4k3/8/8/r4pPK/8/8/8/8 w - f6 0 2",
            "1r2k3/P7/8/8/8/8/8/4K3 w - - 0 1",
            "8/8/5kPp/4b2P/4p3/P7/2K5/8 w - - 2 78",
            "7k/8/8/8/8/8/8/K1BN4 w - - 63 32",
            "8/ppp5/8/PPP5/8/7k/8/6K1 w - - 0 1",
            "8/8/1p6/p5k1/P2p1bpp/1P1B4/2P3P1/4rR1K b - - 4 60",
            "8/8/2B5/p7/P6p/1k4p1/5bP1/7K b - - 1 73",
            "7k/P7/6b1/8/8/8/5B2/7K w - - 0 1",
            "7k/R5p1/8/8/8/8/6P1/4r2K w - - 0 1",
            "2r5/R4pk1/5bp1/P1B1p2p/1P2p3/3qQ1PP/5PK1/8 b - - 1 35",
            "3r4/R4pk1/5bp1/P1B1p2p/1P6/3p2PP/5PK1/8 w - - 0 37",
        ]:
            board = chess.Board(fen)
            self.compare(board)
            self.compare(board.mirror())

    def test_search_and_history(self):
        b = chess.Board()
        for san in ("Nf3", "Nf6", "Ng1", "Ng8"):
            b.push_san(san)
        compare_search(b, 3, self.engine)
        for fen in [
            "8/p3bp2/1kp1p1p1/2p1P2p/1PK2P2/2P1B3/P4P1P/8 b - - 0 23",
            "8/8/8/8/1k6/1p6/1P3P2/6K1 b - - 0 1",
            "r3r1k1/1p3p2/p7/4nKpP/2b5/1NQ2p1P/PPP3q1/R2B3R b - - 1 30",
        ]:
            b = chess.Board(fen)
            compare_search(b, 3, self.engine)
            compare_search(b, 3, self.engine)

    def test_cancel(self):
        board = chess.Board()
        with self.assertRaises(search.SearchStopped):
            native.run(board, 6, lambda: True, instance=self.engine)
        self.assertEqual(board.fen(), chess.STARTING_FEN)


@unittest.skipUnless(native._evergreen, "build the native extension to run strength tests")
class ImprovedEngineTests(unittest.TestCase):
    def test_v2_heavy_ending_depth_eight(self):
        # Reproduce the offline tournament from the last irreversible move.
        board = chess.Board("7Q/8/5P1K/8/2k5/7R/4r3/8 w - - 1 100")
        for san in ("f7", "Re6+", "Kg5"):
            board.push_san(san)
        self.assertEqual(board.fen(), "7Q/5P2/4r3/6K1/2k5/7R/8/8 b - - 2 101")
        engine = native.new_engine(network=native.MODELS["2"])
        # A stale binary used to search 11 plies and take over 20 minutes.
        # Bound the test by search work rather than by the speed of this CPU.
        polls = 0

        def guard():
            nonlocal polls
            polls += 1
            self.assertLess(polls, 12000, "Exceeded the regression search budget")

        reply = engine.search(board, 8, guard, native.probe, 4)
        self.assertEqual(reply["depth"], 8)
        self.assertEqual(reply["uci"], "e6e2")
        self.assertGreaterEqual(reply["eval_cp"], 20000)

    def test_v2_keeps_pawn_depth_and_mate_distance(self):
        engine = native.new_engine(network=native.MODELS["2"])
        pawn = chess.Board("8/7p/1p4p1/2k5/8/2K3P1/P6P/8 w - - 0 1")
        _, info = native.run(pawn, 6, instance=engine)
        self.assertEqual(info["depth"], 8)
        # The defending side is already in check. Mate distance must count
        # the evasion as well as the mating move.
        board = chess.Board("5Q2/8/4Q1K1/8/4k3/7R/8/8 b - - 2 106")
        for b in (board, board.mirror()):
            move, info = native.run(b, 8, instance=engine)
            self.assertIn(move, b.legal_moves)
            self.assertEqual(abs(info["eval_cp"]), 99998)
            self.assertEqual(info["depth"], 2)
        # Without the rook the defender can escape via d3 and last six plies.
        board.remove_piece_at(chess.H3)
        move, info = native.run(board, 8, instance=engine)
        self.assertEqual(board.san(move), "Kd3")
        self.assertEqual(info["eval_cp"], 99994)

    def test_verified_promotion_mate_skips_only_bonus_depth(self):
        board = chess.Board("8/P3k3/8/2R5/1P2B3/3K2b1/8/8 w - - 0 1")
        engine = native.new_engine(network=native.MODELS["2"])
        # The promotion alone is not enough to skip any bonus iterations.
        move, info = native.run(board, 4, instance=engine)
        self.assertEqual(board.san(move), "a8=Q")
        self.assertEqual(info["depth"], 6)
        self.assertLess(info["eval_cp"], 99000)

        move, info = native.run(board, 8, instance=engine)
        self.assertEqual(board.san(move), "a8=Q")
        self.assertEqual(info["depth"], 8)
        self.assertEqual(info["eval_cp"], 100000 - 11)

    def test_keep_rook_against_opposite_bishop_fortress(self):
        board = chess.Board("8/8/1p6/p5k1/P2p1bpp/1P1B4/2P3P1/4rR1K b - - 4 60")
        engine = native.new_engine()
        for depth in (6, 8):
            for position in (board, board.mirror()):
                move, info = native.run(position, depth, instance=engine)
                # The existing 11-16 piece extension adds one ply.
                self.assertEqual(info["depth"], depth + 1)
                self.assertEqual(position.piece_type_at(move.from_square), chess.ROOK)
                self.assertFalse(position.is_capture(move))
                self.assertGreater(abs(info["eval_cp"]), 100)
        board.push_san("Rxf1+")
        board.push_san("Bxf1")
        _, info = native.run(board, 8, instance=engine)
        self.assertLess(abs(info["eval_cp"]), 50)

    def test_rook_support_before_queen_trade(self):
        # After 35.Qe3 the pawn recapturing on d3 needs the rook behind it
        # to compete with the connected a- and b-pawns.
        board = chess.Board("2r5/R4pk1/5bp1/P1B1p2p/1P2p3/3qQ1PP/5PK1/8 b - - 1 35")
        engine = native.new_engine()
        for position, expected in ((board, "Rd8"), (board.mirror(), "Rd1")):
            move, info = native.run(position, 8, instance=engine)
            self.assertEqual(info["depth"], 8)
            self.assertEqual(position.san(move), expected)

    def test_local_six_piece_search_probe(self):
        board = chess.Board("8/8/8/4k2p/8/4K2P/4R3/6r1 w - - 0 1")
        seen = set()

        def record(pieces, white, turn, ep):
            seen.add(sum(mask.bit_count() for mask in pieces))

        native.new_engine().search(board, 2, None, record, 6)
        self.assertIn(6, seen)

    def test_no_fallback_on_repetition(self):
        board = chess.Board()
        for san in "Nf3 Nf6 Ng1 Ng8".split() * 2:
            board.push_san(san)
        self.assertIsNone(native.run(board, 6, instance=native.new_engine())[0])
        self.assertIsNone(search.search_with_info(board, 6)[0])

    def test_sicilian_with_and_without_prior_searches(self):
        board = chess.Board()
        engine = native.new_engine()
        for move in ("e4 c5 Nf3 e6 d4 cxd4 Nxd4 Nc6 Nc3 Qc7 Be3 a6 Be2 Nf6 "
                     "O-O Bb4 Na4 Be7 Nxc6 bxc6 Bb6 Qf4 Bd3 Nxe4 Be3 Qe5 "
                     "Nb6 Rb8 Nc4 Qd5 Qg4").split():
            board.push_san(move)
            if not board.turn and 11 <= board.fullmove_number < 16:
                native.run(board, 6, instance=engine)
        warm, info = native.run(board, 6, instance=engine)
        cold, other = native.run(board, 6, instance=native.new_engine())
        self.assertEqual(info["depth"], 6)
        self.assertEqual(warm, cold)
        self.assertEqual(info["eval_cp"], other["eval_cp"])
        self.assertEqual(board.san(warm), "f5")

    def test_depth_six_winning_attack(self):
        board = chess.Board("r3r1k1/1p3p2/p7/4nKpP/2b5/1NQ2p1P/PPP3q1/R2B3R b - - 1 30")
        move, info = native.run(board, 6, instance=native.new_engine())
        self.assertEqual(info["depth"], 6)
        self.assertEqual(board.san(move), "Be6+")
        self.assertLess(info["eval_cp"], -800)

    def test_evaluation_symmetry(self):
        engine = native.new_engine()
        for board in positions(300):
            self.assertEqual(engine.evaluate(board), -engine.evaluate(board.mirror()))

import chess
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from algorithms.tablebase import probe_wdl
from algorithms.evaluation import static_score, MATE_SCORE
from algorithms.move_generation import generate_legal_moves
from algorithms.move_ordering import order_moves
from algorithms.transposition import lookup, probe_move, store

MAX_CHECK_EXTENSIONS = 3

# LMR: moves searched before reductions kick in
LMR_FULL_DEPTH_MOVES = 3
LMR_REDUCTION_LIMIT = 3  # minimum depth to start reducing


# -------------------------------------------------
# STATS OBJECT
# -------------------------------------------------
class SearchStopped(Exception):
    """Interrupt a partial iteration without publishing its root score."""


@dataclass
class SearchStats:
    nodes: int = 0
    qnodes: int = 0
    cutoffs: int = 0

    tt_hits: int = 0
    tt_probes: int = 0

    max_ply: int = 0        # normal search ply reached
    max_qply: int = 0       # quiescence ply reached

    # Search-local cache. Evaluation depends on piece placement, tempo
    # and clock decay, but not on castling rights or en passant.
    _scores: dict = field(default_factory=dict, repr=False)

    _tactics: dict = field(default_factory=dict, repr=False)
    stop: Optional[Callable[[], bool]] = field(default=None, repr=False)

    def stand_pat(self, board):
        key = (board.pawns, board.knights, board.bishops, board.rooks,
               board.queens, board.kings, board.occupied_co[1], board.turn,
               board.halfmove_clock if board.halfmove_clock > 60 else 0)
        value = self._scores.get(key)
        if value is None:
            value = static_score(board) * (1 if board.turn else -1)
            if len(self._scores) >= 32768:
                self._scores.clear()
            self._scores[key] = value
        return value


# -------------------------------------------------
# QUIESCENCE SEARCH (NEGAMAX)
# -------------------------------------------------
# A pawn off every rank, file and diagonal through its king cannot be
# pinned. If it can step forward, this non-check position is not stalemate.
_OFF_KING_LINES = tuple(
    ~(chess.BB_RANKS[sq >> 3] | chess.BB_FILES[sq & 7] |
      chess.BB_DIAG_ATTACKS[sq][0]) for sq in chess.SQUARES
)


def _has_move_outside_check(board):
    side = board.turn
    pawns = board.pawns & board.occupied_co[side]
    if pawns:
        free = pawns & _OFF_KING_LINES[board.king(side)]
        if (free << 8 if side else free >> 8) & ~board.occupied:
            return True
    return any(board.generate_legal_moves())


def quiescence(board, alpha, beta, ply, stats: SearchStats):
    """
    Negamax quiescence search — considers captures, promotions and all moves
    when in check to resolve tactical sequences before returning a
    static evaluation.
    """
    stats.qnodes += 1
    if stats.stop and (stats.nodes + stats.qnodes) % 32 == 0 and stats.stop():
        raise SearchStopped
    if ply > stats.max_qply:
        stats.max_qply = ply

    # After a capture or pawn move no earlier board can repeat. Include
    # ply for mate distances. Keep bounds local to this one root search.
    if not board.halfmove_clock and ply:
        key = (board.pawns, board.knights, board.bishops, board.rooks,
               board.queens, board.kings, board.occupied_co[1], board.turn,
               board.castling_rights, board.ep_square, ply)
        cached = stats._tactics.get(key)
        if cached:
            score, bound = cached
            if not bound or (bound > 0 and score >= beta) or (bound < 0 and score <= alpha):
                return score
        score = _tactical_score(board, alpha, beta, ply, stats)
        if len(stats._tactics) >= 32768 and not cached:
            stats._tactics.clear()
        stats._tactics[key] = (score, 1 if score >= beta else -1 if score <= alpha else 0)
        return score
    return _tactical_score(board, alpha, beta, ply, stats)


def _tactical_score(board, alpha, beta, ply, stats):
    if ply and not board.halfmove_clock and chess.popcount(board.occupied) <= 4:
        exact = _table_score(board, ply)
        if exact is not None:
            return exact

    in_check = board.is_check()
    if in_check:
        moves = list(board.generate_legal_moves())
        if not moves:
            return -MATE_SCORE + ply
    if _draw(board, ply):
        return 0
    if not in_check:
        # A side in check cannot stand pat. Outside check, include non-capture
        # promotions as well as captures, including en passant.
        if not _has_move_outside_check(board):
            return 0
        stand_pat = stats.stand_pat(board)
        if stand_pat >= beta:
            return stand_pat
        alpha = max(alpha, stand_pat)
        moves = list(board.generate_legal_captures())
        seventh = chess.BB_RANK_7 if board.turn else chess.BB_RANK_2
        candidates = board.pawns & board.occupied_co[board.turn] & seventh
        if candidates:
            moves.extend(board.generate_legal_moves(candidates, ~board.occupied))

    if len(moves) > 1:
        moves = order_moves(board, moves)
    for move in moves:
        board.push(move)
        score = -quiescence(board, -beta, -alpha, ply + 1, stats)
        board.pop()

        if score >= beta:
            return score
        if score > alpha:
            alpha = score

    return alpha


# -------------------------------------------------
# NEGAMAX SEARCH WITH ALPHA-BETA + PRUNING
# -------------------------------------------------
def _ordered_search_moves(board, tt_move, killers, history):
    # Try a known legal hash move before generating and sorting siblings.
    # A beta cutoff on this move skips all remaining work at this node.
    if tt_move is not None and board.is_legal(tt_move):
        yield tt_move
        moves = generate_legal_moves(board)
        moves.remove(tt_move)
    else:
        moves = generate_legal_moves(board)
    yield from order_moves(board, moves, killers=killers, history=history)


def negamax(board, depth, alpha, beta, ply, check_ext_used, stats,
            killers, history):
    """
    Negamax alpha-beta search with:
      - Transposition table probing
      - Null-move pruning
      - Late-move reductions (LMR)
      - Principal variation search (PVS)
      - Check extensions
      - Killer / history heuristics
    """
    stats.nodes += 1
    if stats.stop and (stats.nodes + stats.qnodes) % 32 == 0 and stats.stop():
        raise SearchStopped
    if ply > stats.max_ply:
        stats.max_ply = ply

    if depth <= 0:
        return quiescence(board, alpha, beta, ply, stats), None

    in_check = board.is_check()
    if _draw(board, ply):
        if in_check and not any(board.generate_legal_moves()):
            return -MATE_SCORE + ply, None
        return 0, None

    if ply and not board.halfmove_clock and chess.popcount(board.occupied) <= 4:
        exact = _table_score(board, ply)
        if exact is not None:
            return exact, None

    cached = lookup(board, depth, alpha, beta, stats=stats, ply=ply)
    if cached is not None:
        return cached

    original_alpha = alpha
    tt_move = probe_move(board)

    # A pass can be an advantage in a sparse ending (zugzwang).
    minors = board.knights | board.bishops
    sparse = not (board.rooks | board.queens) and chess.popcount(minors) <= 2

    # ── Null Move Pruning ──
    # Skip when: in check, at root, low depth, or very few pieces (zugzwang risk)
    if (not sparse and not in_check and depth >= 3 and ply > 0 and beta == alpha + 1
            and board.peek() and abs(beta) < MATE_SCORE - 1000
            and _has_non_pawn_material(board)):
        board.push(chess.Move.null())
        # Reduced-depth search
        null_score, _ = negamax(board, depth - 3, -beta, -beta + 1, ply + 1,
                                check_ext_used, stats, killers, history)
        null_score = -null_score
        board.pop()

        if null_score >= beta:
            stats.cutoffs += 1
            return beta, None

    moves = _ordered_search_moves(board, tt_move, killers.get(ply), history)

    best_move = None
    best_value = -float("inf")
    moves_searched = 0

    for move in moves:
        is_capture = board.is_capture(move)
        pawn_push = sparse and bool(board.pawns & chess.BB_SQUARES[move.from_square])
        pawn_rank = (move.to_square ^ (0 if board.turn else 56)) >> 3 if pawn_push else 0

        board.push(move)

        new_depth = depth - 1
        new_ext = check_ext_used

        # Share the extension budget with advanced pawn threats. Searching
        # the reply matters even when the promotion square is still empty.
        gives_check = board.is_check()
        advanced = pawn_rank >= 5 and not is_capture
        lever = (pawn_rank == 4 and not is_capture and check_ext_used == 0
                 and chess.BB_PAWN_ATTACKS[not board.turn][move.to_square]
                 & board.pawns & board.occupied_co[board.turn])
        # Search past the last minor piece trade before judging the pawn race.
        liquidation = sparse and is_capture and minors and not (board.knights | board.bishops)
        if (((liquidation or gives_check) and check_ext_used < MAX_CHECK_EXTENSIONS)
                or lever or (advanced and not move.promotion and check_ext_used < 2)):
            new_depth = depth  # don't reduce depth if extending
            new_ext += 1

        # ── PVS + LMR ──
        if moves_searched == 0:
            # First move: full window search
            value, _ = negamax(board, new_depth, -beta, -alpha, ply + 1,
                               new_ext, stats, killers, history)
            value = -value
        else:
            # ── Late Move Reductions ──
            reduction = 0
            if (moves_searched >= LMR_FULL_DEPTH_MOVES
                    and depth >= LMR_REDUCTION_LIMIT
                    and not in_check and not gives_check
                    and (not sparse or (ply and pawn_rank < 3)) and not is_capture
                    and not move.promotion):
                reduction = 1
                if not sparse and moves_searched >= 10 and depth >= 5:
                    reduction = 2

            # Zero-window search (PVS) with possible LMR
            value, _ = negamax(board, new_depth - reduction, -alpha - 1, -alpha,
                               ply + 1, new_ext, stats, killers, history)
            value = -value

            # Re-search at full depth if LMR search improved alpha
            if reduction > 0 and value > alpha:
                value, _ = negamax(board, new_depth, -alpha - 1, -alpha,
                                   ply + 1, new_ext, stats, killers, history)
                value = -value

            # Re-search with full window if zero-window failed high
            if value > alpha and value < beta:
                value, _ = negamax(board, new_depth, -beta, -alpha,
                                   ply + 1, new_ext, stats, killers, history)
                value = -value

        board.pop()
        moves_searched += 1

        if value > best_value:
            best_value = value
            best_move = move

        if value > alpha:
            alpha = value
            # Update history heuristic for quiet moves that improve alpha
            if not is_capture and not move.promotion:
                h_key = (board.turn, move.from_square, move.to_square)
                history[h_key] = history.get(h_key, 0) + depth * depth

        if alpha >= beta:
            stats.cutoffs += 1
            # Store killer move
            if not is_capture and not move.promotion:
                if ply not in killers:
                    killers[ply] = []
                if move not in killers[ply]:
                    killers[ply].insert(0, move)
                    if len(killers[ply]) > 2:
                        killers[ply].pop()
            break

    if not moves_searched:
        return (-MATE_SCORE + ply if in_check else 0), None

    store(board, depth, best_value, best_move, original_alpha, beta, ply=ply)
    return best_value, best_move


def _table_score(board, ply):
    # A capture into a solved ending resets the clock. Keep mate scores
    # above table wins and never treat a cursed win as a forced win.
    if board.is_checkmate():
        return -MATE_SCORE + ply
    wdl = probe_wdl(board)
    if wdl is None:
        return None
    if abs(wdl) < 2:
        return 0
    return 20000 if wdl > 0 else -20000


def _draw(board, ply):
    # Avoid cycles in search, but still choose a move on a second root visit.
    return (board.is_insufficient_material() or board.halfmove_clock >= 100
            or (board.halfmove_clock >= 4 and board.is_repetition(2 if ply else 3)))


def _has_non_pawn_material(board):
    return bool(board.occupied_co[board.turn] & ~(board.pawns | board.kings))


# -------------------------------------------------
# ITERATIVE DEEPENING WITH ASPIRATION WINDOWS
# -------------------------------------------------
def iterative_deepening(board, max_depth, engine_is_black=True, *, cancelled=None):
    stats = SearchStats()
    start = time.monotonic()

    best_move = None
    best_depth = 0
    best_value = 0

    killers = {}   # {ply: [move, move]}
    history = {}   # {(color, from_sq, to_sq): int}

    # Endgame depth boost: when few pieces remain, search deeper
    # because the branching factor is much lower
    total_pieces = len(board.piece_map())
    if total_pieces <= 6:
        max_depth = max(max_depth, max_depth + 3)  # K+Q vs K, K+R vs K
    elif total_pieces <= 10:
        max_depth = max(max_depth, max_depth + 2)  # simple endgames
    elif total_pieces <= 16:
        max_depth = max(max_depth, max_depth + 1)  # middlegame-to-endgame

    prev_score = 0
    ASPIRATION_WINDOW = 50

    if cancelled:
        # An interrupt unwinds recursive calls before their board.pop().
        # Preserve the caller's board and the full repetition history.
        board = board.copy()
        stats.stop = cancelled

    for depth in range(1, max_depth + 1):
        if depth <= 2:
            # No aspiration window at very low depths
            alpha = -1_000_000
            beta = 1_000_000
        else:
            # Aspiration window around previous score
            alpha = prev_score - ASPIRATION_WINDOW
            beta = prev_score + ASPIRATION_WINDOW

        value, move = negamax(
            board,
            depth,
            alpha,
            beta,
            ply=0,
            check_ext_used=0,
            stats=stats,
            killers=killers,
            history=history,
        )

        # Re-search with full window on fail-low or fail-high
        if value <= alpha or value >= beta:
            value, move = negamax(
                board,
                depth,
                -1_000_000,
                1_000_000,
                ply=0,
                check_ext_used=0,
                stats=stats,
                killers=killers,
                history=history,
            )

        if move is not None:
            best_move = move
            
        # Always update depth and value so terminal scores (mate/stalemate) are preserved
        best_depth = depth
        best_value = value

        prev_score = value
        if abs(value) >= MATE_SCORE - depth:
            break

    stats._scores.clear()
    stats._tactics.clear()
    elapsed = time.monotonic() - start

    # Convert negamax score back to White-positive convention for display
    if not board.turn:
        best_value = -best_value

    return best_move, best_value, best_depth, stats, elapsed


# -------------------------------------------------
# UI HELPER (FOR GUI / TERMINAL)
# -------------------------------------------------
def game_outcome(board):
    """Auto-claim draws already on the board, never a prospective next move."""
    outcome = board.outcome()
    if outcome:
        return outcome
    if board.halfmove_clock >= 100:
        return chess.Outcome(chess.Termination.FIFTY_MOVES, None)
    if board.halfmove_clock >= 8 and board.is_repetition(3):
        return chess.Outcome(chess.Termination.THREEFOLD_REPETITION, None)
    return None


def search_with_info(board, max_depth, engine_is_black=True, *, cancelled=None, backend=None):
    # Even book and tablebase hits must respect an already finished game.
    outcome = game_outcome(board)
    if outcome:
        score = 0 if outcome.winner is None else (MATE_SCORE if outcome.winner else -MATE_SCORE)
        return None, {
            "move": None, "eval_cp": score, "depth": 0, "time_ms": 0,
            "nodes": 0, "qnodes": 0, "cutoffs": 0, "tt_hits": 0,
            "tt_probes": 0, "max_ply": 0, "max_qply": 0,
        }

    # ── Opening book: Polyglot lookup ──
    book_loaded = False
    try:
        from algorithms.openingbook import book_move, is_book_loaded
        book_loaded = is_book_loaded()
        if book_loaded:
            ob_move = book_move(board, weighted_random=True)
            if ob_move is not None:
                info = {
                    "move": ob_move, "eval_cp": 0, "depth": 0,
                    "time_ms": 0, "nodes": 0, "qnodes": 0,
                    "cutoffs": 0, "tt_hits": 0, "tt_probes": 0,
                    "max_ply": 0, "max_qply": 0,
                }
                return ob_move, info
    except Exception:
        book_loaded = False

    # ── Fallback opening replies when no Polyglot book is loaded ──
    if not book_loaded and board.fullmove_number == 1 and board.turn == chess.BLACK:
        last_move = board.peek() if board.move_stack else None
        if last_move:
            forced = None
            if last_move == chess.Move.from_uci("e2e4"):
                forced = chess.Move.from_uci("e7e5")
            elif last_move == chess.Move.from_uci("d2d4"):
                forced = chess.Move.from_uci("d7d5")
            if forced and forced in board.legal_moves:
                info = {
                    "move": forced, "eval_cp": 0, "depth": 0,
                    "time_ms": 0, "nodes": 0, "qnodes": 0,
                    "cutoffs": 0, "tt_hits": 0, "tt_probes": 0,
                    "max_ply": 0, "max_qply": 0,
                }
                return forced, info

    # Check Syzygy tablebase at root for positions with <= 4 pieces
    try:
        from algorithms import tablebase
    except Exception:
        tablebase = None

    if tablebase is not None and tablebase.is_tablebase_loaded():
        try:
            tb_move = tablebase.tablebase_move_for_root(board)
        except Exception:
            tb_move = None
        if tb_move is not None:
            info = {
                "move": tb_move,
                "eval_cp": 0,
                "depth": 0,
                "time_ms": 0,

                "nodes": 0,
                "qnodes": 0,
                "cutoffs": 0,

                "tt_hits": 0,
                "tt_probes": 0,

                "max_ply": 0,
                "max_qply": 0,
            }
            return tb_move, info

    if backend is not None:
        return backend(board, max_depth, cancelled)

    move, value, depth, stats, elapsed = iterative_deepening(
        board, max_depth, engine_is_black=engine_is_black,
        cancelled=cancelled,
    )

    info = {
        "move": move,
        "eval_cp": int(value),
        "depth": int(depth),
        "time_ms": int(elapsed * 1000),

        "nodes": int(stats.nodes),
        "qnodes": int(stats.qnodes),
        "cutoffs": int(stats.cutoffs),

        "tt_hits": int(stats.tt_hits),
        "tt_probes": int(stats.tt_probes),

        "max_ply": int(stats.max_ply),
        "max_qply": int(stats.max_qply),
    }
    return move, info


def format_search_info(info: dict) -> str:
    return (
        f"Depth: {info['depth']} | Eval: {info['eval_cp']} cp | "
        f"Nodes: {info['nodes']} | TT hits: {info['tt_hits']} | "
        f"Cutoffs: {info['cutoffs']} | "
        f"MaxPly: {info['max_ply']} | MaxQPly: {info['max_qply']} | "
        f"Time: {info['time_ms']} ms"
    )



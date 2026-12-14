from algorithms.evaluation import MATE_SCORE

EXACT, LOWER, UPPER = range(3)

# ─────────────────────────────────────────────────────────
# SIZE-BOUNDED TRANSPOSITION TABLE
# ─────────────────────────────────────────────────────────
MAX_SIZE = 1 << 20  # 1,048,576 entries

_table = {}


def _key(board):
    # Endgame evaluation and draw eligibility depend on the halfmove clock.
    return _position(board), max(0, board.halfmove_clock - 50)


def _position(board):
    """Get a hashable key for the current board position."""
    if hasattr(board, "transposition_key"):
        return board.transposition_key()
    if hasattr(board, "_transposition_key"):
        return board._transposition_key()
    # Faster fallback: board_fen + turn (skips move counters)
    return (board.board_fen(), board.turn)


def lookup(board, depth, alpha, beta, stats=None, ply=0):
    """Probe the TT. Returns (score, move) or None."""
    if stats is not None:
        stats.tt_probes += 1

    entry = _table.get(_key(board))
    if not entry:
        return None

    entry_depth, score, flag, move = entry

    if entry_depth < depth:
        return None

    # Mate distances are stored relative to the node, not the old root.
    score = _adjust_mate(score, -ply)
    if flag == EXACT:
        if stats is not None:
            stats.tt_hits += 1
        return score, move

    if flag == LOWER and score >= beta:
        if stats is not None:
            stats.tt_hits += 1
        return score, move

    if flag == UPPER and score <= alpha:
        if stats is not None:
            stats.tt_hits += 1
        return score, move

    return None


def probe_move(board):
    """Return the best move stored for this position, or None."""
    entry = _table.get(_key(board))
    return entry[3] if entry else None


def _adjust_mate(score, offset):
    if abs(score) >= MATE_SCORE - 1000:
        return score + (offset if score > 0 else -offset)
    return score


def store(board, depth, score, move, alpha, beta, ply=0):
    """Store a position in the TT with depth-preferred replacement."""
    key = _key(board)

    flag = EXACT
    if score <= alpha:
        flag = UPPER
    elif score >= beta:
        flag = LOWER

    # Depth-preferred replacement: only replace if new depth >= existing
    existing = _table.get(key)
    if existing and existing[0] > depth:
        return  # keep the deeper entry

    _table[key] = (depth, _adjust_mate(score, ply), flag, move)

    # Evict oldest entries if we exceed the size limit
    if len(_table) > MAX_SIZE:
        # Remove ~25% of entries (the first ones inserted)
        keys_to_remove = list(_table.keys())[: MAX_SIZE // 4]
        for k in keys_to_remove:
            del _table[k]


def clear():
    """Clear the transposition table (call between games)."""
    _table.clear()

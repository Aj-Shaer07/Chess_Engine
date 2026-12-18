from functools import lru_cache

import chess

MATE_SCORE = 100000

# ─────────────────────────────────────────────────────────
# MATERIAL VALUES  (midgame / endgame)
# ─────────────────────────────────────────────────────────
MG_VALUE = {
    chess.PAWN: 82, chess.KNIGHT: 337, chess.BISHOP: 365,
    chess.ROOK: 477, chess.QUEEN: 1025, chess.KING: 0,
}
EG_VALUE = {
    chess.PAWN: 94, chess.KNIGHT: 281, chess.BISHOP: 297,
    chess.ROOK: 512, chess.QUEEN: 936, chess.KING: 0,
}

# Kept for backward compatibility (used by move_ordering etc.)
PIECE_VALUES = {
    chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330,
    chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 20000,
}

# Phase weights for tapering (total = 24 at game start)
PHASE_WEIGHT = {
    chess.PAWN: 0, chess.KNIGHT: 1, chess.BISHOP: 1,
    chess.ROOK: 2, chess.QUEEN: 4, chess.KING: 0,
}
TOTAL_PHASE = 24  # 4*1 + 4*1 + 4*2 + 2*4

# ─────────────────────────────────────────────────────────
# PeSTO PIECE-SQUARE TABLES  (from White's perspective, a1=index 0)
# Indexed [square] where square is chess.A1..chess.H8
# Source: https://www.chessprogramming.org/PeSTO%27s_Evaluation_Function
# ─────────────────────────────────────────────────────────

# Helper: PeSTO tables are written rank-8-first (visual order).
# We reverse them so index 0 = a1, matching python-chess squares.
def _flip(table):
    """Flip a 64-element table from rank-8-first to rank-1-first."""
    result = []
    for rank in range(7, -1, -1):
        result.extend(table[rank * 8 : rank * 8 + 8])
    return result


# ── PAWNS ──
MG_PAWN_TABLE = _flip([
      0,   0,   0,   0,   0,   0,   0,   0,
     98, 134,  61,  95,  68, 126,  34, -11,
     -6,   7,  26,  31,  65,  56,  25, -20,
    -14,  13,   6,  21,  23,  12,  17, -23,
    -27,  -2,  -5,  12,  17,   6,  10, -25,
    -26,  -4,  -4, -10,   3,   3,  33, -12,
    -35,  -1, -20, -23, -15,  24,  38, -22,
      0,   0,   0,   0,   0,   0,   0,   0,
])
EG_PAWN_TABLE = _flip([
      0,   0,   0,   0,   0,   0,   0,   0,
    178, 173, 158, 134, 147, 132, 165, 187,
     94, 100,  85,  67,  56,  53,  82,  84,
     32,  24,  13,   5,  -2,   4,  17,  17,
     13,   9,  -3,  -7,  -7,  -8,   3,  -1,
      4,   7,  -6,   1,   0,  -5,  -1,  -8,
     13,   8,   8,  10,  13,   0,   2,  -7,
      0,   0,   0,   0,   0,   0,   0,   0,
])

# ── KNIGHTS ──
MG_KNIGHT_TABLE = _flip([
   -167, -89, -34, -49,  61, -97, -15,-107,
    -73, -41,  72,  36,  23,  62,   7, -17,
    -47,  60,  37,  65,  84, 129,  73,  44,
     -9,  17,  19,  53,  37,  69,  18,  22,
    -13,   4,  16,  13,  28,  19,  21,  -8,
    -23,  -9,  12,  10,  19,  17,  25, -16,
    -29, -53, -12,  -3,  -1,  18, -14, -19,
   -105, -21, -58, -33, -17, -28, -19, -23,
])
EG_KNIGHT_TABLE = _flip([
    -58, -38, -13, -28, -31, -27, -63, -99,
    -25,  -8, -25,  -2,  -9, -25, -24, -52,
    -24, -20,  10,   9,  -1,  -9, -19, -41,
    -17,   3,  22,  22,  22,  11,   8, -18,
    -18,  -6,  16,  25,  16,  17,   4, -18,
    -23,  -3,  -1,  15,  10,  -3, -20, -22,
    -42, -20, -10,  -5,  -2, -20, -23, -44,
    -29, -51, -23, -15, -22, -18, -50, -64,
])

# ── BISHOPS ──
MG_BISHOP_TABLE = _flip([
    -29,   4, -82, -37, -25, -42,   7,  -8,
    -26,  16, -18, -13,  30,  59,  18, -47,
    -16,  37,  43,  40,  35,  50,  37,  -2,
     -4,   5,  19,  50,  37,  37,   7,  -2,
     -6,  13,  13,  26,  34,  12,  10,   4,
      0,  15,  15,  15,  14,  27,  18,  10,
      4,  15,  16,   0,   7,  21,  33,   1,
    -33,  -3, -14, -21, -13, -12, -39, -21,
])
EG_BISHOP_TABLE = _flip([
    -14, -21, -11,  -8,  -7,  -9, -17, -24,
     -8,  -4,   7, -12,  -3, -13,  -4, -14,
      2,  -8,   0,  -1,  -2,   6,   0,   4,
     -3,   9,  12,   9,  14,  10,   3,   2,
     -6,   3,  13,  19,   7,  10,  -3,  -9,
    -12,  -3,   8,  10,  13,   3,  -7, -15,
    -14, -18,  -7,  -1,   4,  -9, -15, -27,
    -23,  -9, -23,  -5,  -9, -16,  -5, -17,
])

# ── ROOKS ──
MG_ROOK_TABLE = _flip([
     32,  42,  32,  51,  63,   9,  31,  43,
     27,  32,  58,  62,  80,  67,  26,  44,
     -5,  19,  26,  36,  17,  45,  61,  16,
    -24, -11,   7,  26,  24,  35,  -8, -20,
    -36, -26, -12,  -1,   9,  -7,   6, -23,
    -45, -25, -16, -17,   3,   0,  -5, -33,
    -44, -16, -20,  -9,  -1,  11,  -6, -71,
    -19, -13,   1,  17,  16,   7, -37, -26,
])
EG_ROOK_TABLE = _flip([
     13,  10,  18,  15,  12,  12,   8,   5,
     11,  13,  13,  11,  -3,   3,   8,   3,
      7,   7,   7,   5,   4,  -3,  -5,  -3,
      4,   3,  13,   1,   2,   1,  -1,   2,
      3,   5,   8,   4,  -5,  -6,  -8, -11,
     -4,   0,  -5,  -1,  -7, -12,  -8, -16,
     -6,  -6,   0,   2,  -9,  -9, -11,  -3,
     -9,   2,   3,  -1,  -5, -13,   4, -20,
])

# ── QUEENS ──
MG_QUEEN_TABLE = _flip([
    -28,   0,  29,  12,  59,  44,  43,  45,
    -24, -39,  -5,   1, -16,  57,  28,  54,
    -13, -17,   7,   8,  29,  56,  47,  57,
    -27, -27, -16, -16,  -1,  17,  -2,   1,
     -9, -26,  -9, -10,  -2,  -4,   3,  -3,
    -14,   2, -11,  -2,  -5,   2,  14,   5,
    -35,  -8,  11,   2,   8,  15,  -3,   1,
     -1, -18,  -9,  10, -15, -25, -31, -50,
])
EG_QUEEN_TABLE = _flip([
     -9,  22,  22,  27,  27,  19,  10,  20,
    -17,  20,  32,  41,  58,  25,  30,   0,
    -20,   6,   9,  49,  47,  35,  19,   9,
      3,  22,  24,  45,  57,  40,  57,  36,
    -18,  28,  19,  47,  31,  34,  39,  23,
    -16, -27,  15,   6,   9,  17,  10,   5,
    -22, -23, -30, -16, -16, -23, -36, -32,
    -33, -28, -22, -43,  -5, -32, -20, -41,
])

# ── KINGS ──
MG_KING_TABLE = _flip([
    -65,  23,  16, -15, -56, -34,   2,  13,
     29,  -1, -20,  -7,  -8,  -4, -38, -29,
     -9,  24,   2, -16, -20,   6,  22, -22,
    -17, -20, -12, -27, -30, -25, -14, -36,
    -49,  -1, -27, -39, -46, -44, -33, -51,
    -14, -14, -22, -46, -44, -30, -15, -27,
      1,   7,  -8, -64, -43, -16,   9,   8,
    -15,  36,  12, -54,   8, -28,  24,  14,
])
EG_KING_TABLE = _flip([
    -74, -35, -18, -18, -11,  15,   4, -17,
    -12,  17,  14,  17,  17,  38,  23,  11,
     10,  17,  23,  15,  20,  45,  44,  13,
     -8,  22,  24,  27,  26,  33,  26,   3,
    -18,  -4,  21,  24,  27,  23,   9, -11,
    -19,  -3,  11,  21,  23,  16,   7,  -9,
    -27, -11,   4,  13,  14,   4,  -5, -17,
    -53, -34, -21, -11, -28, -14, -24, -43,
])

# Collect into dictionaries for easy access
MG_PST = {
    chess.PAWN: MG_PAWN_TABLE, chess.KNIGHT: MG_KNIGHT_TABLE,
    chess.BISHOP: MG_BISHOP_TABLE, chess.ROOK: MG_ROOK_TABLE,
    chess.QUEEN: MG_QUEEN_TABLE, chess.KING: MG_KING_TABLE,
}
EG_PST = {
    chess.PAWN: EG_PAWN_TABLE, chess.KNIGHT: EG_KNIGHT_TABLE,
    chess.BISHOP: EG_BISHOP_TABLE, chess.ROOK: EG_ROOK_TABLE,
    chess.QUEEN: EG_QUEEN_TABLE, chess.KING: EG_KING_TABLE,
}


# Pawn structure changes much less frequently than the other pieces.
_ADJ = [chess.shift_left(f) | chess.shift_right(f) for f in chess.BB_FILES]
_FRONT = [
    [((1 << (sq & 56)) - 1) if not color
     else (chess.BB_ALL << ((sq & 56) + 8)) & chess.BB_ALL
     for sq in chess.SQUARES]
    for color in (False, True)
]
_CONNECTED = (0, 0, 0, 6, 16, 32, 48, 0)
_ROOK_ESCORT = (0, 0, 0, 0, 12, 32, 60, 0)
_PASS_MG = (0, 0, 3, 9, 18, 34, 55, 0)
_PASS_EG = (0, 4, 8, 17, 36, 65, 105, 0)


@lru_cache(maxsize=32768)
def _pawn_score(color, pawns, enemy):
    mg = eg = attacks = passed = 0
    for sq in chess.scan_forward(pawns):
        attacks |= chess.BB_PAWN_ATTACKS[color][sq]
        rel = sq if color else sq ^ 56
        mg += MG_PAWN_TABLE[rel] + MG_VALUE[chess.PAWN]
        eg += EG_PAWN_TABLE[rel] + EG_VALUE[chess.PAWN]
        file = chess.BB_FILES[sq & 7]
        adjacent = _ADJ[sq & 7]
        front = _FRONT[color][sq]
        rank = rel >> 3
        # A phalanx can trade one pawn to free its neighbour. A pawn
        # facing a single enemy on an adjacent file can do the same
        # when backed by a pawn on that file.
        neighbours = adjacent & pawns
        if neighbours & chess.BB_RANKS[sq >> 3]:
            eg += 3 * rank
        if not neighbours:
            mg -= 11
            eg -= 15
        if pawns & file & front:
            mg -= 12
            eg -= 21
            if not neighbours and ((pawns & chess.BB_SQUARES[sq + (8 if color else -8)])
                                   or enemy & file & front):
                # Isolated doubled pawns cannot protect one another or
                # form a passed pawn by exchanging on a neighbouring file.
                eg -= 50
        elif not enemy & (file | adjacent) & front:
            passed |= chess.BB_SQUARES[sq]
            mg += _PASS_MG[rel >> 3]
            eg += _PASS_EG[rank]
        elif not enemy & file & front:
            sentries = enemy & adjacent & front
            if (chess.popcount(sentries) == 1
                    and neighbours & chess.BB_FILES[chess.lsb(sentries) & 7]):
                eg += (0, 4, 10, 28, 52, 78, 0, 0)[rank]
                # Connected pawns can force an exchange on the next
                # advance if the lone sentry must give up its file.
                if chess.BB_PAWN_ATTACKS[color][sq] & pawns:
                    eg += 7 * rank
        elif rank >= 5:
            # The base table assumes that far-advanced pawns can run.
            eg -= EG_PAWN_TABLE[rel] // 2
    support = chess.popcount(attacks & pawns)
    return mg + 6 * support, eg + 8 * support, attacks, passed


# Mobility weights and king attack units by piece type.
_MOBILITY = ((0, 0, 0), (0, 0, 0), (4, 4, 2), (4, 5, 2),
             (2, 4, 3), (1, 2, 5))


# King distances are used repeatedly for every passer and pawn race.
_DISTANCE = tuple(tuple(chess.square_distance(a, b) for b in chess.SQUARES)
                  for a in chess.SQUARES)


def _bishop_scale(board, passed, color):
    """Estimate winning chances with only opposite-colored bishops and pawns."""
    own = board.pawns & board.occupied_co[color]
    surplus = chess.popcount(own) - chess.popcount(board.pawns & board.occupied_co[not color])
    scale = 10 + 25 * max(0, surplus - 1)
    free = 0
    for sq in chess.scan_forward(passed):
        block = sq + (8 if color else -8)
        if board.occupied & chess.BB_SQUARES[block] or board.is_attacked_by(not color, block):
            continue
        free += 1
        rank = (sq ^ (0 if color else 56)) >> 3
        if rank == 6 and not board.is_attacked_by(not color, sq):
            return 100
        scale = max(scale, 65 if rank >= 5 else 40)
    if free >= 2:
        scale = max(scale, 85)
    return min(scale, 100)


def static_score(board):
    """White-relative positional score. Search handles terminal nodes separately."""
    white = board.occupied_co[chess.WHITE] & board.pawns
    black = board.occupied_co[chess.BLACK] & board.pawns
    structure = (_pawn_score(False, black, white), _pawn_score(True, white, black))
    kings = (board.king(False), board.king(True))
    phase = min(TOTAL_PHASE, chess.popcount(board.knights | board.bishops)
                + 2 * chess.popcount(board.rooks) + 4 * chess.popcount(board.queens))
    opposite = (not board.knights and chess.popcount(board.bishops) == 2
                and board.bishops & chess.BB_LIGHT_SQUARES and board.bishops & chess.BB_DARK_SQUARES
                and board.bishops & board.occupied_co[0] and board.bishops & board.occupied_co[1])
    total = 0
    race = [99, 99] if phase == 0 else None
    for color, sign in ((True, 1), (False, -1)):
        own = board.occupied_co[color]
        pawns = own & board.pawns
        king = kings[color]
        target = kings[not color]
        friendly, enemy = _DISTANCE[king], _DISTANCE[target]
        zone = chess.BB_KING_ATTACKS[target] | chess.BB_SQUARES[target]
        mg, eg, attacks, passed = structure[color]
        safe = ~(own | structure[not color][2])
        flip = 0 if color else 56
        mg += MG_KING_TABLE[king ^ flip]
        eg += EG_KING_TABLE[king ^ flip]
        mg += 11 * chess.popcount(chess.BB_KING_ATTACKS[king] & pawns & _FRONT[color][king])
        if chess.popcount(own & board.bishops) >= 2:
            mg += 29
            eg += 24 if chess.popcount(board.pawns) >= 12 else 47
        for sq in chess.scan_forward(passed):
            block = sq + (8 if color else -8)
            rank = (sq ^ flip) >> 3
            eg += rank * 3 * (
                enemy[block] - friendly[block])
            file = chess.BB_FILES[sq & 7]
            path = file & _FRONT[color][sq]
            if (phase == 0 and enemy[block] <= 1 and friendly[block] > 1
                    and not attacks & (chess.BB_SQUARES[block] | chess.BB_SQUARES[sq])):
                # A lone pawn can't promote into the defending king. Cancel
                # the advancement premium, keeping its material value.
                eg -= _PASS_EG[rank] + max(0, EG_PAWN_TABLE[sq ^ flip])
            if attacks & chess.BB_SQUARES[sq]:
                eg += 6 * rank
            if passed & _ADJ[sq & 7]:
                eg += 4 * rank
            # A phalanx or diagonal chain can advance together. Score once
            # per passer, discounting blocked paths and nearby defenders.
            if rank >= 3 and passed & _ADJ[sq & 7] & chess.BB_KING_ATTACKS[sq]:
                danger = _CONNECTED[rank]
                if board.occupied & chess.BB_SQUARES[block]:
                    danger //= 4
                elif board.occupied & path or enemy[block] <= 1:
                    danger //= 2
                mg += danger // 2
                eg += danger
            if board.occupied & chess.BB_SQUARES[block]:
                eg -= rank * 9
            elif not board.occupied & path:
                # Count the initial double step and the defender's tempo.
                # The king can still capture immediately after promotion.
                moves = min(5, 7 - rank)
                goal = (sq & 7) + (56 if color else 0)
                lead = enemy[goal] - moves - (board.turn != color)
                if phase == 0:
                    if lead > 0:
                        race[color] = min(race[color], moves * 2 - (board.turn == color))
                    elif enemy[goal] < friendly[goal] and not attacks & chess.BB_SQUARES[sq]:
                        # Advancing an unsupported pawn towards the defending
                        # king can lose it. Retain its value if escorted.
                        eg -= rank * min(12, 4 * (friendly[goal] - enemy[goal]))
                if rank >= 3 and not board.is_attacked_by(not color, block):
                    eg += 7 * rank
                    if 0 < phase <= 3 and enemy[goal] > moves and not board.is_attacked_by(not color, goal):
                        eg += 5 * rank * min(enemy[goal] - moves, 3)
            behind = own & board.rooks & file & _FRONT[not color][sq]
            if behind:
                eg += 23
                if rank >= 4 and behind & chess.BB_FILE_ATTACKS[sq][board.occupied & chess.BB_FILE_MASKS[sq]]:
                    mg += _ROOK_ESCORT[rank] // 2
                    eg += _ROOK_ESCORT[rank]

        if phase == 0:
            # A home pawn with both advances available holds a spare
            # tempo for obtaining the opposition in king endings.
            home = pawns & (chess.BB_RANK_2 if color else chess.BB_RANK_7)
            shift = 8 if color else -8
            for sq in chess.scan_forward(home):
                if not board.occupied & (chess.BB_SQUARES[sq + shift] |
                                         chess.BB_SQUARES[sq + 2 * shift]):
                    eg += 12
            # Reward king penetration into the opposing half.
            eg += 20 * max(0, (king ^ flip) // 8 - 3)
            # Kings are the only pieces left to attack and defend pawns.
            for sq in chess.scan_forward(pawns):
                bit = chess.BB_SQUARES[sq]
                relative = sq ^ flip
                # A defended pawn can restrict the opposing king even
                # before it becomes a passer.
                if attacks & bit:
                    eg += 10 * max(0, (relative >> 3) - 2)
                distance = enemy[sq]
                # Compare arrival times. Do not reward a king that is
                # equally far from all targets just for being central.
                margin = distance - friendly[sq]
                eg += 10 * margin
                if margin < 0 and not attacks & bit:
                    eg -= max(0, 5 - distance) * 5
                    if distance <= 2 and friendly[sq] > 2:
                        eg -= (3 - distance) * 17
                if relative >= 32 and not (passed | attacks) & bit:
                    eg -= max(0, EG_PAWN_TABLE[relative])
                if (passed & chess.BB_SQUARES[sq] and distance <= 2
                        and _FRONT[color][sq] & chess.BB_SQUARES[target]):
                    eg -= 7 * ((sq ^ flip) >> 3)
            total += sign * eg * TOTAL_PHASE
            continue

        if phase <= 4 and not (board.rooks | board.queens | board.knights):
            # Weak pawns fixed on a hostile bishop's color can be attacked
            # even if the bishop cannot reach them immediately.
            bishops = board.bishops & board.occupied_co[not color]
            weak = pawns & ~attacks
            for complex_mask in (chess.BB_LIGHT_SQUARES, chess.BB_DARK_SQUARES):
                if bishops & complex_mask:
                    eg -= 13 * chess.popcount(weak & complex_mask)
            for sq in chess.scan_forward(weak):
                if enemy[sq] < friendly[sq]:
                    eg -= max(0, 4 - enemy[sq]) * 5
            # In bishop endings, value keeping pawns and protecting them
            # across the halfway line. Passers already have a separate bonus.
            advanced = _FRONT[color][chess.A4 if color else chess.A5]
            eg += 20 * chess.popcount(pawns)
            eg += 12 * chess.popcount(pawns & attacks & advanced)
            eg -= 10 * chess.popcount(weak & advanced & ~passed)
        pressure = chess.popcount(attacks & zone)
        for pt, mask in ((chess.KNIGHT, board.knights), (chess.BISHOP, board.bishops),
                         (chess.ROOK, board.rooks), (chess.QUEEN, board.queens)):
            mw, ew, units = _MOBILITY[pt]
            for sq in chess.scan_forward(own & mask):
                moves = board.attacks_mask(sq)
                mobility = chess.popcount(moves & safe)
                pressure += units * chess.popcount(moves & zone)
                mg += MG_VALUE[pt] + MG_PST[pt][sq ^ flip] + mw * mobility
                eg += EG_VALUE[pt] + EG_PST[pt][sq ^ flip] + ew * mobility
                if pt == chess.BISHOP and phase <= 6:
                    same = (chess.BB_LIGHT_SQUARES if chess.BB_SQUARES[sq] & chess.BB_LIGHT_SQUARES
                            else chess.BB_DARK_SQUARES)
                    eg -= (10 if not board.knights else 6) * chess.popcount(pawns & same)
                elif pt == chess.KNIGHT and phase <= 6:
                    # Stable outposts and blockades are valuable to a knight.
                    if attacks & chess.BB_SQUARES[sq] and (sq ^ flip) >= 24:
                        eg += 17
                    if structure[not color][3] & chess.BB_FILES[sq & 7] & _FRONT[color][sq]:
                        eg += 24
                if opposite and pt == chess.BISHOP and own & (board.queens | board.rooks):
                    holes = chess.popcount(moves & zone & safe)
                    mg += 12 * holes
                    eg += 8 * holes
                if pt == chess.ROOK:
                    file = chess.BB_FILES[sq & 7]
                    if not pawns & file:
                        mg += 11 if file & board.pawns else 22
                    if not (board.queens | board.bishops | board.knights):
                        targets = moves & board.occupied_co[not color] & board.pawns & ~structure[not color][2]
                        eg += 9 * chess.popcount(targets)
                        if (sq ^ flip) >> 3 == 6 and ((target ^ flip) >> 3 == 7 or targets):
                            eg += 18
                if chess.BB_SQUARES[sq] & structure[not color][2]:
                    mg -= 27
                    eg -= 19
        mg += min(150, pressure * pressure // 3)

        # Only chase a bare king. In middlegames an exposed king is a liability.
        if board.occupied_co[not color] == chess.BB_SQUARES[target]:
            eg += 32 * _king_edge_distance(target) + 18 * (7 - chess.square_distance(king, target))
            if own & board.bishops and own & board.knights and chess.popcount(own) == 3:
                eg += _kbn_corner_bonus(board, target, color)
        total += sign * (mg * phase + eg * (TOTAL_PHASE - phase))

    score = int(total / TOTAL_PHASE) + (10 if board.turn else -10)
    if phase == 2 and opposite:
        stronger = score > 0
        score = int(score * _bishop_scale(board, structure[stronger][3], stronger) / 100)
    # Near-simultaneous promotions need search to resolve checks.
    if race and abs(race[0] - race[1]) > 2:
        score += 350 if race[1] < race[0] else -350
    if board.halfmove_clock > 60:
        score = int(score * max(0, 100 - board.halfmove_clock) / 40)
    return score


def evaluate(board, ply=0):
    """Positive scores favor White."""
    if board.is_checkmate():
        return (-1 if board.turn else 1) * (MATE_SCORE - ply)
    if board.is_game_over() or board.halfmove_clock >= 100 or board.is_repetition(3):
        return 0
    return static_score(board)


def _king_edge_distance(sq):
    """How far the king is from the center (higher = closer to edge).
    Returns 0 (center) to 6 (corner). Used to reward pushing enemy king
    to the edge in mop-up endgames."""
    file = chess.square_file(sq)
    rank = chess.square_rank(sq)
    # Distance from center (3.5, 3.5)
    file_dist = max(3 - file, file - 4)
    rank_dist = max(3 - rank, rank - 4)
    return file_dist + rank_dist


def _chebyshev_distance(sq1, sq2):
    """Chebyshev (king) distance between two squares."""
    f1, r1 = chess.square_file(sq1), chess.square_rank(sq1)
    f2, r2 = chess.square_file(sq2), chess.square_rank(sq2)
    return max(abs(f1 - f2), abs(r1 - r2))


def _kbn_corner_bonus(board, losing_king_sq, winning_color):
    """In K+B+N vs K, drive the losing king to the corner whose color
    matches the bishop's square color.
    Dark-square bishop → target a1 (dark) or h8 (dark).
    Light-square bishop → target a8 (light) or h1 (light)."""
    bishops = list(board.pieces(chess.BISHOP, winning_color))
    if len(bishops) != 1:
        return 0

    # Bishop square color: 0 = dark, 1 = light
    bsq = bishops[0]
    bishop_color = (chess.square_file(bsq) + chess.square_rank(bsq)) % 2

    # Target corners matching bishop's square color
    # a1=(0,0) dark, h8=(7,7) dark, a8=(0,7) light, h1=(7,0) light
    if bishop_color == 0:  # dark-square bishop
        target_corners = [(0, 0), (7, 7)]  # a1, h8
    else:  # light-square bishop
        target_corners = [(0, 7), (7, 0)]  # a8, h1

    losing_file = chess.square_file(losing_king_sq)
    losing_rank = chess.square_rank(losing_king_sq)

    # Distance to nearest correct corner (Chebyshev)
    min_corner_dist = min(
        max(abs(losing_file - cf), abs(losing_rank - cr))
        for cf, cr in target_corners
    )

    # Strong bonus — KBN needs heavy guidance (40cp per unit closer)
    corner_bonus = (7 - min_corner_dist) * 40

    # Also reward the winning king being close to the losing king
    winning_king = board.king(winning_color)
    king_dist = _chebyshev_distance(winning_king, losing_king_sq)
    proximity_bonus = (7 - king_dist) * 10

    return corner_bonus + proximity_bonus

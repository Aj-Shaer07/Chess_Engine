import chess

from algorithms.evaluation import PIECE_VALUES


def order_moves(board, moves, tt_move=None, killers=None, history=None):
    """Prioritize the hash move, promotions and favorable exchanges."""
    def score(move):
        if move == tt_move:
            return 50000
        if move.promotion:
            return 20000 + PIECE_VALUES[move.promotion]
        if board.is_capture(move):
            victim = board.piece_type_at(move.to_square) or chess.PAWN
            attacker = board.piece_type_at(move.from_square)
            # A legal king capture is always safe.
            cost = 0 if attacker == chess.KING else PIECE_VALUES[attacker]
            gain = PIECE_VALUES[victim]
            losing = cost > gain and board.is_attacked_by(not board.turn, move.to_square)
            return (-10000 if losing else 10000) + 10 * gain - cost
        if killers and move in killers:
            return 800
        if history:
            return min(history.get((board.turn, move.from_square, move.to_square), 0), 700)
        return 0

    return sorted(moves, key=score, reverse=True)

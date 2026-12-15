import chess

from algorithms.evaluation import PIECE_VALUES


def order_moves(board, moves, tt_move=None, killers=None, history=None):
    """Prioritize the hash move, promotions and favorable exchanges."""
    targets = board.occupied_co[not board.turn]
    # Only a pawn can capture onto the empty en passant square.
    ep = board.ep_square
    killer_keys = {(m.from_square, m.to_square) for m in killers} if killers else ()
    def score(move):
        if tt_move is not None and move == tt_move:
            return 50000
        if move.promotion:
            return 20000 + PIECE_VALUES[move.promotion]
        if (targets & chess.BB_SQUARES[move.to_square] or
                (move.to_square == ep and board.pawns & chess.BB_SQUARES[move.from_square])):
            victim = board.piece_type_at(move.to_square) or chess.PAWN
            attacker = board.piece_type_at(move.from_square)
            # A legal king capture is always safe.
            cost = 0 if attacker == chess.KING else PIECE_VALUES[attacker]
            gain = PIECE_VALUES[victim]
            losing = cost > gain and board.is_attacked_by(not board.turn, move.to_square)
            return (-10000 if losing else 10000) + 10 * gain - cost
        if killer_keys and (move.from_square, move.to_square) in killer_keys:
            return 800
        if history:
            value = history.get((board.turn, move.from_square, move.to_square), 0)
            return 700 if value > 700 else value
        return 0

    return sorted(moves, key=score, reverse=True)

#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <stdexcept>
#include <string>
#include <vector>

namespace evergreen {
using Bits = uint64_t;
using std::abs;
using std::max;
using std::min;
enum Piece { Empty, Pawn, Knight, Bishop, Rook, Queen, King };
constexpr Bits bit(int s) { return Bits(1) << s; }
constexpr Bits file(int s) { return 0x0101010101010101ULL << (s & 7); }
constexpr Bits rank(int s) { return Bits(255) << (s & 56); }
constexpr Bits light = 0x55aa55aa55aa55aaULL;
inline int count(Bits b) { return __builtin_popcountll(b); }
inline int lo(Bits b) { return __builtin_ctzll(b); }
inline int hi(Bits b) { return 63 - __builtin_clzll(b); }
inline int take(Bits &b) {
    int s = hi(b);
    b ^= bit(s);
    return s;
}
inline int distance(int a, int b) { return max(abs((a & 7) - (b & 7)), abs((a >> 3) - (b >> 3))); }
inline int step(bool white) { return white ? 8 : -8; }
inline Bits front(int s, bool white) {
    Bits below = bit(s & 56) - 1;
    return white ? ~(below | rank(s)) : below;
}
struct Geometry {
    Bits knight[64]{}, king[64]{}, pawn[2][64]{}, rays[8][64]{}, aligned[64]{};
    Geometry() {
        for (int i = 0; i < 64; i++) {
            for (int j = 0; j < 64; j++) {
                int x = abs((i & 7) - (j & 7)), y = abs((i >> 3) - (j >> 3));
                if (x * y == 2)
                    knight[i] |= bit(j);
                if (max(x, y) == 1)
                    king[i] |= bit(j);
                if (x == 1 && y == 1)
                    pawn[j > i][i] |= bit(j);
            }
            int d = 0;
            for (int delta : {1, 8, -1, -8, 7, 9, -7, -9}) {
                for (int j = i + delta; j >= 0 && j < 64 && distance(j, j - delta) == 1; j += delta)
                    rays[d][i] |= bit(j);
                aligned[i] |= rays[d][i];
                ++d;
            }
        }
    }
};
inline const Geometry geo;
inline Bits slide(int s, Bits occ, int start) {
    Bits result = 0;
    for (int d = start; d < start + 4; d++) {
        Bits line = geo.rays[d][s], blocked = line & occ;
        if (blocked)
            line ^= geo.rays[d][(d & 2) ? hi(blocked) : lo(blocked)];
        result |= line;
    }
    return result;
}

struct Move {
    int from = 0, to = 0, promo = 0;
    bool operator==(Move m) const { return from == m.from && to == m.to && promo == m.promo; }
    explicit operator bool() const { return from != to; }
    std::string uci() const {
        if (!*this)
            return "0000";
        std::string s;
        for (int i : {from, to}) {
            s += char('a' + (i & 7));
            s += char('1' + (i >> 3));
        }
        if (promo)
            s += " pnbrqk"[promo];
        return s;
    }
};
using Moves = std::vector<Move>;

struct Board {
    std::array<Bits, 7> p{};
    Bits side[2]{}, rights = 0;
    int ep = -1, clock = 0;
    bool turn = true;

    Bits all() const { return side[0] | side[1]; }
    int king(bool c) const { return lo(p[King] & side[c]); }
    int piece(int s) const {
        for (int t = Pawn; t <= King; t++)
            if (p[t] & bit(s))
                return t;
        return Empty;
    }
    Bits attacks(int s, int t) const {
        if (t == Knight)
            return geo.knight[s];
        if (t == King)
            return geo.king[s];
        Bits result = 0;
        if (t == Bishop || t == Queen)
            result |= slide(s, all(), 4);
        if (t == Rook || t == Queen)
            result |= slide(s, all(), 0);
        return result;
    }
    bool attacked(int s, bool c) const {
        Bits own = side[c];
        if (own &
            ((geo.pawn[!c][s] & p[Pawn]) | (geo.king[s] & p[King]) | (geo.knight[s] & p[Knight])))
            return true;
        Bits diag = own & (p[Bishop] | p[Queen]), orth = own & (p[Rook] | p[Queen]);
        return (diag && (slide(s, all(), 4) & diag)) || (orth && (slide(s, all(), 0) & orth));
    }
    bool check() const { return attacked(king(turn), !turn); }
    bool capture(Move m) const {
        return (bit(m.to) & side[!turn]) || (m.to == ep && (bit(m.from) & p[Pawn]));
    }
    Board play(Move m) const {
        Board b = *this;
        b.turn = !turn;
        b.ep = -1;
        ++b.clock;
        if (!m)
            return b;
        int t = piece(m.from);
        Bits from = bit(m.from), to = bit(m.to);
        b.rights &= ~(from | to);
        if (capture(m)) {
            int s = (t == Pawn && m.to == ep) ? m.to - step(turn) : m.to;
            b.side[!turn] ^= bit(s);
            b.p[piece(s)] ^= bit(s);
            b.clock = 0;
        }
        if (t == Pawn) {
            b.clock = 0;
            if (abs(m.to - m.from) == 16)
                b.ep = (m.to + m.from) / 2;
        }
        if (t == King) {
            b.rights &= ~rank(turn ? 0 : 63);
            if (abs(m.to - m.from) == 2) {
                Bits rook = m.to > m.from ? bit(m.from + 3) | bit(m.from + 1)
                                          : bit(m.from - 4) | bit(m.from - 1);
                b.p[Rook] ^= rook;
                b.side[turn] ^= rook;
            }
        }
        b.side[turn] ^= from | to;
        b.p[t] ^= from;
        b.p[m.promo ? m.promo : t] |= to;
        return b;
    }
    bool legal(Move m) const {
        Board b = play(m);
        return !b.attacked(b.king(turn), !turn);
    }
    Bits ep_sources() const { return ep < 0 ? 0 : geo.pawn[!turn][ep] & p[Pawn] & side[turn]; }
    bool legal_ep() const {
        Bits src = ep_sources();
        while (src)
            if (legal({take(src), ep}))
                return true;
        return false;
    }
    // Match python-chess traversal, including king-first evasions. Stable
    // ordering matters because late-move reductions depend on the index.
    // Caller has ruled out check. A knight off all king rays cannot
    // be pinned. A pawn on the king's file can also advance safely.
    bool hasMoveOutsideCheck() const {
        int k = king(turn);
        Bits free = side[turn] & ~geo.aligned[k];
        Bits push = (free | (side[turn] & file(k))) & p[Pawn];
        if ((turn ? push << 8 : push >> 8) & ~all())
            return true;
        for (Bits knights = free & p[Knight]; knights;)
            if (geo.knight[take(knights)] & ~side[turn])
                return true;
        return !moves(false, true).empty();
    }
    Moves moves(bool tactical = false, bool first = false) const {
        Moves list;
        list.reserve(first ? 1 : tactical ? 8 : 40);
        bool checked = check();
        // Outside check only a king move, a vacated king ray, or an
        // en passant capture can expose our king to a new attack.
        Bits sensitive = checked ? ~Bits(0) : geo.aligned[king(turn)] | p[King];
        auto add = [&](int a, int b, bool promote = false) {
            if (((bit(a) & sensitive) || b == ep) && !legal({a, b}))
                return false;
            if (promote) {
                for (int t = Queen; t >= Knight; t--)
                    list.push_back({a, b, t});
            } else
                list.push_back({a, b});
            return first;
        };
        Bits us = side[turn], them = side[!turn], pawns = us & p[Pawn];
        auto pieces = [&](Bits src) {
            while (src) {
                int a = take(src);
                Bits dst = attacks(a, piece(a)) & (tactical ? them : ~us);
                while (dst)
                    if (add(a, take(dst)))
                        return true;
            }
            return false;
        };
        if (checked && pieces(us & p[King]))
            return list;
        if (pieces(us & ~p[Pawn] & (checked ? ~p[King] : ~Bits(0))))
            return list;
        if (!tactical && !checked && rights) {
            int k = king(turn);
            for (int d : {1, -1}) {
                int r = k + (d == 1 ? 3 : -4);
                if (k != (turn ? 4 : 60) || !(rights & bit(r)))
                    continue;
                Bits path = bit(k + d) | bit(k + 2 * d);
                if (d < 0)
                    path |= bit(k - 3);
                if (!(all() & path) && legal({k, k + d}) && add(k, k + 2 * d))
                    return list;
            }
        }
        Bits src = pawns;
        while (src) {
            int a = take(src);
            Bits dst = geo.pawn[turn][a] & them;
            while (dst) {
                int b = take(dst);
                if (add(a, b, b < 8 || b >= 56))
                    return list;
            }
        }
        auto ep_moves = [&]() {
            Bits src = ep_sources();
            while (src)
                if (add(take(src), ep))
                    return true;
            return false;
        };
        if (tactical && ep_moves())
            return list;
        Bits singles = (turn ? pawns << 8 : pawns >> 8) & ~all();
        Bits doubles = (turn ? singles << 8 : singles >> 8) & ~all() & rank(turn ? 24 : 32);
        if (tactical)
            singles &= rank(turn ? 56 : 0);
        while (singles) {
            int b = take(singles);
            if (add(b - step(turn), b, b < 8 || b >= 56))
                return list;
        }
        if (!tactical) {
            while (doubles) {
                int b = take(doubles);
                if (add(b - 2 * step(turn), b))
                    return list;
            }
            ep_moves();
        }
        return list;
    }
    bool insufficient() const {
        if (p[Pawn] | p[Rook] | p[Queen])
            return false;
        if (p[Knight])
            return count(all()) <= 3;
        return !(p[Bishop] & light) || !(p[Bishop] & ~light);
    }
};
} // namespace evergreen

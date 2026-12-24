#pragma once
#include "evaluation.hpp"

namespace evergreen {
// Non-incremental inputs for the small residual head on top of v3c.
// Values are counts from the mover's perspective, then the opponent's.
using Context = std::array<int16_t, 96>;
// GCC's generic x86-64 target otherwise emits a library call for each
// bit count. Keep a baseline version for CPUs without POPCNT.
#if defined(__GNUC__) && !defined(__clang__) && defined(__x86_64__) && defined(__linux__)
__attribute__((target_clones("popcnt", "default")))
#endif
inline Context context(const Board &b) {
    struct Control {
        Bits once = 0, twice = 0, pawns = 0, minor = 0, rooks = 0;
        Bits byType[7]{};
        int attackers = 0;
        void add(Bits targets, int t) {
            twice |= once & targets;
            once |= targets;
            byType[t] |= targets;
        }
    } map[2];
    for (bool c : {false, true}) {
        auto &a = map[c];
        Bits zone = geo.king[b.king(!c)];
        for (Bits mask = b.side[c]; mask;) {
            int s = take(mask), t = b.piece(s);
            Bits hit = t == Pawn ? geo.pawn[c][s] : b.attacks(s, t);
            a.add(hit, t);
            if (t != King && t != Pawn && (hit & zone))
                ++a.attackers;
        }
        a.pawns = a.byType[Pawn];
        a.minor = a.byType[Knight] | a.byType[Bishop];
        a.rooks = a.byType[Rook];
    }
    Context result{};
    for (bool c : {false, true}) {
        auto f = result.data() + (c == b.turn ? 0 : 48);
        const auto &a = map[c], &d = map[!c];
        Bits us = b.side[c], them = b.side[!c], pawns = b.p[Pawn] & us;
        int king = b.king(c), target = b.king(!c);
        Bits zone = geo.king[target], free = ~us & ~d.pawns;
        Bits safe = ~d.once | (a.twice & ~d.twice & ~d.pawns);
        Bits weak = them & a.once & ~d.once;
        for (int t = Pawn; t <= Queen; ++t) {
            f[t-1] = count(us & b.p[t]);
            f[t+4] = count(weak & b.p[t]);
            f[t+9] = count(them & b.p[t] & a.twice & ~d.twice & ~d.pawns);
            if (t != Pawn) {
                f[t+13] = count(a.byType[t] & free & safe);
                f[t+17] = count(a.byType[t] & zone);
                f[t+21] = count(a.byType[t] & b.attacks(target,t) & free & safe);
            }
        }
        f[27] = a.attackers;
        f[28] = count(zone & a.once & ~d.twice);
        f[29] = count(zone & a.twice);
        f[30] = count(zone & ~them & ~a.once);
        f[31] = count(geo.king[king] & pawns);
        f[32] = count(them & a.pawns & ~(b.p[Pawn] | b.p[King]));
        f[33] = count(them & (b.p[Rook] | b.p[Queen]) & a.minor);
        f[34] = count(us & b.p[Queen] & d.rooks);
        f[35] = count(pawns & a.pawns);
        f[36] = count(us & a.pawns & (b.p[Bishop] | b.p[Knight]) & ~d.pawns);
        f[37] = count(a.once & ~d.once & front(c ? 24 : 32,c));
        f[38] = count(a.twice & ~d.twice & ~us);
        f[39] = count((b.p[Knight] | b.p[Bishop] | b.p[Rook]) & us & ~a.once);
        for (Bits todo = pawns; todo;) {
            int s = take(todo), r = (s ^ (c ? 0 : 56)) / 8;
            if (!r || r == 7)
                continue;
            int next = s + step(c);
            if (!(bit(next) & b.all()) && (safe & bit(next))) {
                ++f[40];
                f[41] += count(geo.pawn[c][next] & them & ~b.p[Pawn]);
            }
            if (!(adjacent(s) & pawns))
                ++f[42];
            if (!(front(s,c) & (adjacent(s) | file(s)) & b.p[Pawn] & them)) {
                f[43] += r;
                if (a.once & bit(s))
                    f[44] += r;
                if (!(front(s,c) & file(s) & (b.all() | d.once)))
                    f[45] += r;
                f[46] += distance(target,next) - distance(king,next);
            }
        }
        f[47] = count(a.once & ~d.pawns & 0x00003c3c3c3c0000ULL);
    }
    return result;
}
} // namespace evergreen

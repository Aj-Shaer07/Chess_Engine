#pragma once
#include "board.hpp"
namespace evergreen {
// Numeric tables are loaded once from algorithms.evaluation.
struct Weights {
    bool improved = true;
    int mg[7][64]{}, eg[7][64]{}, material[7]{}, endMaterial[7]{}, value[7]{};
    int mobility[6][3]{}, passMG[8]{}, passEG[8]{}, connected[8]{}, escort[8]{};
};
struct Pawns {
    int mg = 0, eg = 0;
    Bits attacks = 0, passed = 0;
};

inline Bits adjacent(int s) {
    Bits f = file(s);
    return ((s & 7) ? f >> 1 : 0) | ((s & 7) != 7 ? f << 1 : 0);
}
inline Pawns pawn_score(const Weights &w, bool c, Bits own, Bits enemy) {
    Pawns a;
    for (Bits todo = own; todo;) {
        int s = take(todo), rel = c ? s : s ^ 56, r = rel / 8;
        Bits f = file(s), adj = adjacent(s), ahead = front(s, c), neighbors = adj & own;
        a.attacks |= geo.pawn[c][s];
        a.mg += w.mg[Pawn][rel] + w.material[Pawn];
        a.eg += w.eg[Pawn][rel] + w.endMaterial[Pawn];
        if (neighbors & rank(s))
            a.eg += 3 * r;
        if (!neighbors) {
            a.mg -= 11;
            a.eg -= 15;
        }
        if (own & f & ahead) {
            a.mg -= 12;
            a.eg -= 21;
            if (!neighbors && ((own & bit(s + step(c))) || (enemy & f & ahead)))
                a.eg -= 50;
        } else if (!(enemy & (f | adj) & ahead)) {
            a.passed |= bit(s);
            a.mg += w.passMG[r];
            a.eg += w.passEG[r];
        } else if (!(enemy & f & ahead)) {
            Bits sentries = enemy & adj & ahead;
            if (count(sentries) == 1 && (neighbors & file(lo(sentries)))) {
                constexpr int bonus[] = {0, 4, 10, 28, 52, 78, 0, 0};
                a.eg += bonus[r];
                if (geo.pawn[c][s] & own)
                    a.eg += 7 * r;
            }
        } else if (r >= 5) {
            int v = w.eg[Pawn][rel];
            a.eg -= (v - (v < 0)) / 2;
        }
    }
    int support = count(a.attacks & own);
    a.mg += 6 * support;
    a.eg += 8 * support;
    return a;
}

// A pair on adjacent files, level or one rank apart.
inline bool connected(int s, Bits passed) {
    return passed & adjacent(s) & geo.king[s];
}

inline bool advanced_pair(const Board &b, const Weights &w) {
    for (bool c : {true, false}) {
        Bits own = b.side[c] & b.p[Pawn], enemy = b.side[!c] & b.p[Pawn];
        if (count(own) < 2)
            continue;
        Bits passed = pawn_score(w, c, own, enemy).passed;
        for (Bits todo = passed & front(c ? 24 : 32, c); todo;)
            if (connected(take(todo), passed))
                return true;
    }
    return false;
}

// Once the heavy pieces are gone a bishop can defend squares the
// opposing bishop can never contest. Scale only the positional score.
inline int bishop_scale(const Board &b, const Pawns &strong, bool c) {
    Bits pawns = b.p[Pawn], own = pawns & b.side[c];
    int surplus = count(own) - count(pawns & b.side[!c]);
    int scale = 10 + 25 * max(0, surplus - 1);
    int free = 0;
    for (Bits todo = strong.passed; todo;) {
        int s = take(todo), next = s + step(c);
        if ((b.all() & bit(next)) || b.attacked(next, !c))
            continue;
        ++free;
        int r = (s ^ (c ? 0 : 56)) / 8;
        if (r == 6 && !b.attacked(s, !c))
            return 100;
        scale = max(scale, r >= 5 ? 65 : 40);
    }
    if (free >= 2)
        scale = max(scale, 85);
    return min(scale, 100);
}

// A search has one immutable set of weights. Only pawn placements
// influence pawn_score; king activity and blockades are scored below.
struct PawnCache {
    struct Slot {
        Bits white = 0, black = 0;
        std::array<Pawns, 2> scores{};
    };
    std::vector<Slot> slots = std::vector<Slot>(1024);
    const std::array<Pawns, 2> &lookup(const Weights &w, Bits white, Bits black) {
        Bits hash = (white * 0x9e3779b97f4a7c15ULL) ^ (black * 0xbf58476d1ce4e5b9ULL);
        auto &slot = slots[hash >> 54];
        if (slot.white != white || slot.black != black)
            slot = {white, black, {pawn_score(w, false, black, white), pawn_score(w, true, white, black)}};
        return slot.scores;
    }
};

#if defined(__GNUC__) && !defined(__clang__) && defined(__x86_64__) && defined(__linux__)
__attribute__((target_clones("popcnt", "default")))
#endif
inline int evaluate(const Board &b, const Weights &w, PawnCache *cache = nullptr) {
    auto &p = b.p;
    Bits white = b.side[1] & p[Pawn], black = b.side[0] & p[Pawn];
    std::array<Pawns, 2> uncached;
    if (!cache)
        uncached = {pawn_score(w, false, black, white), pawn_score(w, true, white, black)};
    const auto &structure = cache ? cache->lookup(w, white, black) : uncached;
    int phase = min(24, count(p[Knight] | p[Bishop]) + 2 * count(p[Rook]) + 4 * count(p[Queen]));
    bool opposite = !p[Knight] && count(p[Bishop]) == 2 && (p[Bishop] & light) &&
                    (p[Bishop] & ~light) && (p[Bishop] & b.side[0]) && (p[Bishop] & b.side[1]);
    int total = 0, race[] = {99, 99};
    for (bool c : {true, false}) {
        int sign = c ? 1 : -1, flip = c ? 0 : 56, k = b.king(c), target = b.king(!c);
        Bits own = b.side[c], pawns = own & p[Pawn], zone = geo.king[target] | bit(target);
        auto [mg, eg, attacks, passed] = structure[c];
        Bits hostile = structure[!c].attacks, safe = ~(own | hostile);
        mg += w.mg[King][k ^ flip];
        eg += w.eg[King][k ^ flip];
        mg += 11 * count(geo.king[k] & pawns & front(k, c));
        if (count(own & p[Bishop]) >= 2) {
            mg += 29;
            eg += count(p[Pawn]) >= 12 ? 24 : 47;
        }
        for (Bits todo = passed; todo;) {
            int s = take(todo), block = s + step(c), r = (s ^ flip) / 8;
            Bits path = file(s) & front(s, c);
            eg += 3 * r * (distance(target, block) - distance(k, block));
            if (!phase && distance(target, block) <= 1 && distance(k, block) > 1 &&
                !(attacks & (bit(block) | bit(s))))
                eg -= w.passEG[r] + max(0, w.eg[Pawn][s ^ flip]);
            if (attacks & bit(s))
                eg += 6 * r;
            if (passed & adjacent(s))
                eg += 4 * r;
            // Count each pawn once, even in a trio. A distant passer on an
            // adjacent file cannot support the next step.
            if (r >= 3 && connected(s, passed)) {
                int danger = w.connected[r];
                if (b.all() & bit(block))
                    danger /= 4;
                else if ((b.all() & path) || distance(target, block) <= 1)
                    danger /= 2;
                mg += danger / 2;
                eg += danger;
            }
            if (b.all() & bit(block))
                eg -= 9 * r;
            else if (!(b.all() & path)) {
                int n = min(5, 7 - r), goal = (s & 7) + (c ? 56 : 0),
                    enemy = distance(target, goal), friendly = distance(k, goal);
                if (!phase) {
                    if (enemy - n - (b.turn != c) > 0)
                        race[c] = min(race[c], n * 2 - (b.turn == c));
                    else if (enemy < friendly && !(attacks & bit(s)))
                        eg -= r * min(12, 4 * (friendly - enemy));
                }
                if (r >= 3 && !b.attacked(block, !c)) {
                    eg += 7 * r;
                    if (phase > 0 && phase <= 3 && enemy > n && !b.attacked(goal, !c))
                        eg += 5 * r * min(enemy - n, 3);
                }
            }
            Bits behind = own & p[Rook] & file(s) & front(s, !c);
            if (behind) {
                eg += 23;
                if (r >= 4 && (behind & b.attacks(s, Rook))) {
                    mg += w.escort[r] / 2;
                    eg += w.escort[r];
                }
            }
        }
        if (!phase) {
            for (Bits todo = pawns; todo;) {
                int s = take(todo), rel = s ^ flip;
                if (rel / 8 == 1 && !(b.all() & (bit(s + step(c)) | bit(s + 2 * step(c)))))
                    eg += 12;
                if (attacks & bit(s))
                    eg += 10 * max(0, rel / 8 - 2);
                int d = distance(target, s), margin = d - distance(k, s);
                eg += 10 * margin;
                if (margin < 0 && !(attacks & bit(s))) {
                    eg -= max(0, 5 - d) * 5;
                    if (d <= 2 && distance(k, s) > 2)
                        eg -= (3 - d) * 17;
                }
                if (rel >= 32 && !((passed | attacks) & bit(s)))
                    eg -= max(0, w.eg[Pawn][rel]);
                if ((passed & bit(s)) && d <= 2 && (front(s, c) & bit(target)))
                    eg -= 7 * (rel / 8);
            }
            eg += 20 * max(0, (k ^ flip) / 8 - 3);
            total += sign * eg * 24;
            continue;
        }
        if (phase <= 4 && !(p[Rook] | p[Queen] | p[Knight])) {
            Bits bishops = p[Bishop] & b.side[!c], weak = pawns & ~attacks;
            for (Bits mask : {light, ~light})
                if (bishops & mask)
                    eg -= 13 * count(weak & mask);
            for (Bits todo = weak; todo;) {
                int s = take(todo);
                if (distance(target, s) < distance(k, s))
                    eg -= 5 * max(0, 4 - distance(target, s));
            }
            eg += 20 * count(pawns) + 12 * count(pawns & attacks & front(c ? 24 : 32, c)) -
                  10 * count(weak & front(c ? 24 : 32, c) & ~passed);
        }
        // Count attacks on loose pieces once per target. A minor attacking
        // an exchange or a rook attacking the queen also forces a response.
        Bits threats = 0, favorable = 0;
        int pressure = count(attacks & zone);
        for (int t = Knight; t <= Queen; t++) {
            for (Bits todo = own & p[t]; todo;) {
                int s = take(todo);
                Bits moves = b.attacks(s, t);
                if (w.improved && phase > 4) {
                    threats |= moves;
                    if (t == Knight || t == Bishop)
                        favorable |= moves & (p[Rook] | p[Queen]);
                    if (t == Rook)
                        favorable |= moves & p[Queen];
                }
                int mobility = count(moves & safe);
                pressure += w.mobility[t][2] * count(moves & zone);
                mg += w.material[t] + w.mg[t][s ^ flip] + w.mobility[t][0] * mobility;
                eg += w.endMaterial[t] + w.eg[t][s ^ flip] + w.mobility[t][1] * mobility;
                if (t == Bishop && phase <= 6)
                    eg -= (p[Knight] ? 6 : 10) * count(pawns & ((bit(s) & light) ? light : ~light));
                if (t == Knight && phase <= 6) {
                    if ((attacks & bit(s)) && (s ^ flip) >= 24)
                        eg += 17;
                    if (structure[!c].passed & file(s) & front(s, c))
                        eg += 24;
                }
                if (t == Rook && !(pawns & file(s)))
                    mg += (file(s) & p[Pawn]) ? 11 : 22;
                // A heavy piece can exploit checks on squares the other
                // bishop cannot cover. This pressure vanishes after trades.
                if (opposite && t == Bishop && (p[Queen] | p[Rook]) & own) {
                    int holes = count(moves & zone & safe);
                    mg += 12 * holes;
                    eg += 8 * holes;
                }
                if (t == Rook && !(p[Queen] | p[Bishop] | p[Knight])) {
                    Bits targets = moves & b.side[!c] & p[Pawn] & ~hostile;
                    eg += 9 * count(targets);
                    if ((s ^ flip) / 8 == 6 && ((target ^ flip) / 8 == 7 || targets))
                        eg += 18;
                }
                if (bit(s) & hostile) {
                    mg -= 27;
                    eg -= 19;
                }
            }
        }
        if (w.improved && phase > 4) {
            Bits targets = threats & b.side[!c] & ~(p[Pawn] | p[King]);
            for (Bits todo = targets; todo;) {
                int sq = take(todo);
                if (!b.attacked(sq, !c)) {
                    mg += 32;
                    eg += 24;
                } else if (favorable & bit(sq)) {
                    mg += 20;
                    eg += 14;
                }
            }
            // Penalize a king on a pawnless file while enemy heavy pieces remain.
            if ((b.side[!c] & p[Queen]) && !(pawns & file(k)))
                mg -= (p[Pawn] & file(k)) ? 17 : 32;
        }
        mg += min(150, pressure * pressure / 3);
        if (b.side[!c] == bit(target)) {
            auto edge = [](int x) { return max(3 - x, x - 4); };
            int near = 7 - distance(k, target);
            eg += 32 * (edge(target & 7) + edge(target / 8)) + 18 * near;
            if ((own & p[Bishop]) && (own & p[Knight]) && count(own) == 3) {
                int corner = (bit(lo(own & p[Bishop])) & light) ? 7 : 0;
                eg += 40 * (7 - min(distance(target, corner), distance(target, 63 - corner))) +
                      near * 10;
            }
        }
        total += sign * (mg * phase + eg * (24 - phase));
    }
    int score = total / 24 + (b.turn ? 10 : -10);
    if (phase == 2 && opposite)
        score = score * bishop_scale(b, structure[score > 0], score > 0) / 100;
    if (!phase && abs(race[0] - race[1]) > 2)
        score += race[1] < race[0] ? 350 : -350;
    if (b.clock > 60)
        score = score * max(0, 100 - b.clock) / 40;
    return score;
}
} // namespace evergreen

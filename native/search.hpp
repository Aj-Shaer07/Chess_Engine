#pragma once
#include "evaluation.hpp"
#include "nnue.hpp"
#include <deque>
#include <functional>
#include <unordered_map>
namespace evergreen {
constexpr int Mate = 100000, Infinity = 1000000;
using Key = std::array<Bits, 9>;
inline Key key(const Board &b, bool tactical = false, int ply = 0) {
    int ep = b.ep;
    if (!tactical && ep >= 0 && !b.legal_ep())
        ep = -1;
    Bits extra = tactical ? ply : max(0, b.clock - 50);
    return {b.p[Pawn], b.p[Knight], b.p[Bishop],
            b.p[Rook], b.p[Queen],  b.p[King],
            b.side[1], b.rights,    (extra << 8) | Bits((ep + 1) * 2 + b.turn)};
}
struct Hash {
    size_t operator()(const Key &k) const {
        Bits h = 0;
        for (auto x : k)
            h = (h ^ x) * 0x9e3779b97f4a7c15ULL;
        return h ^ (h >> 32);
    }
};
struct Entry {
    int depth, score, bound;
    Move move;
    bool usable(int v, int alpha, int beta) const {
        return !bound || (bound > 0 ? v >= beta : v <= alpha);
    }
};
inline int bound(int score, int alpha, int beta) {
    return score >= beta ? 1 : score <= alpha ? -1 : 0;
}
inline int adjust(int v, int ply) { return abs(v) >= Mate - 1000 ? v + (v > 0 ? ply : -ply) : v; }
using Map = std::unordered_map<Key, Entry, Hash>;
struct Table {
    Map entries;
    std::deque<Key> fifo;
    void store(const Key &k, Entry entry) {
        auto [it, inserted] = entries.emplace(k, entry);
        if (!inserted) {
            if (it->second.depth <= entry.depth)
                it->second = entry;
            return;
        }
        fifo.push_back(k);
        constexpr size_t limit = 1 << 20;
        if (entries.size() > limit)
            for (size_t i = 0; i < limit / 4; i++) {
                entries.erase(fifo.front());
                fifo.pop_front();
            }
    }
};

struct Stats {
    int nodes = 0, qnodes = 0, cutoffs = 0, tt_hits = 0, tt_probes = 0, max_ply = 0, max_qply = 0;
};
struct Result {
    int value;
    Move move;
};
struct Search {
    int localPieces = 4;
    const Weights &w;
    Table &table;
    Stats stats;
    const Network *net = nullptr;
    bool verify = false;
    bool neuralSearch = false;
    std::vector<Network::Accumulator> accumulators;

    PawnCache pawnCache;

    void descend(const Board &parent, const Board &child, int ply) {
        if (!net)
            return;
        if (accumulators.size() <= size_t(ply + 1))
            accumulators.resize(ply + 2);
        auto &next = accumulators[ply + 1];
        next = accumulators[ply];
        net->update(next, parent, child);
        if (verify && next != net->refresh(child))
            throw std::logic_error("NNUE incremental update mismatch");
    }

    Map tactics;
    std::unordered_map<Key, int, Hash> wdl;
    std::function<void()> poll;
    std::function<int(const Board &)> probe;
    std::vector<Board> past;
    std::unordered_map<int, std::array<Move, 2>> killers;
    int history[2][64][64]{};
    Search(const Weights &weights, Table &tt) : w(weights), table(tt) {}
    // 'past' contains the boards before the root followed by the current line.
    bool draw(const Board &b, int ply) const {
        if (b.insufficient() || b.clock >= 100)
            return true;
        if (b.clock < 4)
            return false;
        int needed = ply ? 1 : 2;
        for (int i = 1; i <= b.clock && size_t(i) <= past.size(); i++) {
            const Board &prev = past[past.size() - i];
            if (prev.rights != b.rights || prev.legal_ep())
                break;
            if (prev.turn == b.turn && prev.p == b.p && prev.side[1] == b.side[1] && !--needed)
                return true;
        }
        return false;
    }
    int tableScore(const Board &b, int ply) {
        if (b.check() && b.moves(false, true).empty())
            return -Mate + ply;
        if (b.rights)
            return Infinity;
        if (!neuralSearch)
            return probe(b);
        // Only zeroing moves are probed. WDL is independent of ply, while
        // checkmate above must keep its distance from the current root.
        Key k = key(b);
        if (auto it = wdl.find(k); it != wdl.end())
            return it->second;
        int value = probe(b);
        if (value != Infinity && wdl.size() < 65536)
            wdl.emplace(k, value);
        return value;
    }
    int priority(const Board &b, Move m, int ply) {
        if (m.promo)
            return 20000 + w.value[m.promo];
        if (b.capture(m)) {
            int victim = b.piece(m.to), t = b.piece(m.from);
            int gain = w.value[victim ? victim : int(Pawn)], cost = t == King ? 0 : w.value[t];
            bool losing = cost > gain && b.attacked(m.to, !b.turn);
            return (losing ? -10000 : 10000) + 10 * gain - cost;
        }
        if (w.improved && ply >= 0 && (bit(m.from) & b.p[Pawn]) &&
            (geo.pawn[b.turn][m.to] & b.side[!b.turn] & ~(b.p[Pawn] | b.p[King])))
            return 900;
        if (ply < 0)
            return 0;
        auto &pair = killers[ply];
        if (m == pair[0] || m == pair[1])
            return 800;
        return min(history[b.turn][m.from][m.to], 700);
    }
    // Stable sort preserves the reference engine's tie breaks.
    void order(const Board &b, Moves &moves, int ply = -1) {
        if (moves.size() < 2)
            return;
        // Most lists are short and contain many ties. Keep equal scores
        // in generation order, with no heap allocation on the common path.
        if (moves.size() <= 64) {
            int scores[64];
            for (size_t i = 0; i < moves.size(); ++i) {
                Move m = moves[i];
                int score = priority(b, m, ply);
                size_t j = i;
                while (j && scores[j - 1] < score) {
                    moves[j] = moves[j - 1];
                    scores[j] = scores[j - 1];
                    --j;
                }
                moves[j] = m;
                scores[j] = score;
            }
            return;
        }
        std::vector<std::pair<int, Move>> scores;
        scores.reserve(moves.size());
        for (Move m : moves)
            scores.emplace_back(priority(b, m, ply), m);
        std::stable_sort(scores.begin(), scores.end(),
                         [](const auto &a, const auto &b) { return a.first > b.first; });
        for (size_t i = 0; i < moves.size(); i++)
            moves[i] = scores[i].second;
    }
    void tick() {
        if (((stats.nodes + stats.qnodes) & 1023) == 0)
            poll();
    }
    // Mate scores include distance from the root. The side to move can
    // already be mated, but cannot deliver mate without making a move.
    // Never clip the root: it must still return an actual move.
    static bool mateWindow(int &alpha, int &beta, int ply) {
        alpha = max(alpha, -Mate + ply);
        beta = min(beta, Mate - ply - 1);
        return alpha >= beta;
    }
    int quiet(const Board &b, int alpha, int beta, int ply) {
        stats.qnodes++;
        tick();
        stats.max_qply = max(stats.max_qply, ply);
        if (neuralSearch && ply && mateWindow(alpha, beta, ply))
            return alpha;
        if (b.clock || !ply)
            return tactical(b, alpha, beta, ply);
        Key k = key(b, true, ply);
        auto it = tactics.find(k);
        bool cached = it != tactics.end();
        if (cached && it->second.usable(it->second.score, alpha, beta))
            return it->second.score;
        int value = tactical(b, alpha, beta, ply);
        if (tactics.size() >= 32768 && !cached)
            tactics.clear();
        tactics[k] = {0, value, bound(value, alpha, beta), {}};
        return value;
    }
    int tactical(const Board &b, int alpha, int beta, int ply) {
        if (ply && !b.clock && count(b.all()) <= localPieces) {
            int exact = tableScore(b, ply);
            if (exact != Infinity)
                return exact;
        }
        bool check = b.check();
        Moves moves;
        if (check) {
            moves = b.moves();
            if (moves.empty())
                return -Mate + ply;
        }
        if (draw(b, ply))
            return 0;
        if (!check) {
            if (!b.hasMoveOutsideCheck())
                return 0;
            int stand = evaluate(b, w, &pawnCache);
            if (net)
                stand += net->correction(accumulators[ply], b);
            stand *= b.turn ? 1 : -1;
            if (stand >= beta)
                return stand;
            alpha = max(alpha, stand);
            moves = b.moves(true);
        }
        order(b, moves);
        for (auto m : moves) {
            past.push_back(b);
            Board child = b.play(m);
            descend(b, child, ply);
            int score = -quiet(child, -beta, -alpha, ply + 1);
            past.pop_back();
            if (score >= beta)
                return score;
            alpha = max(alpha, score);
        }
        return alpha;
    }

    Result negamax(const Board &b, int depth, int alpha, int beta, int ply, int ext) {
        stats.nodes++;
        tick();
        stats.max_ply = max(stats.max_ply, ply);
        if (depth <= 0)
            return {quiet(b, alpha, beta, ply), {}};
        if (neuralSearch && ply && mateWindow(alpha, beta, ply))
            return {alpha, {}};
        bool check = b.check();
        if (draw(b, ply))
            return {check && b.moves(false, true).empty() ? -Mate + ply : 0, {}};
        if (ply && !b.clock && count(b.all()) <= localPieces) {
            int exact = tableScore(b, ply);
            if (exact != Infinity)
                return {exact, {}};
        }
        Key k = key(b);
        stats.tt_probes++;
        Move hash;
        if (auto it = table.entries.find(k); it != table.entries.end()) {
            Entry e = it->second;
            hash = e.move;
            int v = adjust(e.score, -ply);
            if (e.depth >= depth && e.usable(v, alpha, beta)) {
                stats.tt_hits++;
                return {v, e.move};
            }
        }
        Bits minors = b.p[Knight] | b.p[Bishop];
        bool sparse = !(b.p[Rook] | b.p[Queen]) && count(minors) <= 2;
        // A null move is followed by a board with unchanged occupancy.
        bool lastReal = !past.empty() && past.back().all() != b.all();
        if (!sparse && !check && depth >= 3 && ply && beta == alpha + 1 && lastReal &&
            abs(beta) < Mate - 1000 && (b.side[b.turn] & ~(b.p[Pawn] | b.p[King]))) {
            past.push_back(b);
            Board child = b.play({});
            descend(b, child, ply);
            int v = -negamax(child, depth - 3, -beta, -beta + 1, ply + 1, ext).value;
            past.pop_back();
            if (v >= beta) {
                stats.cutoffs++;
                return {beta, {}};
            }
        }
        Moves moves;
        int original = alpha;
        Result best{-Infinity, {}};
        // Python orders siblings only after searching the hash move. History
        // can change in that subtree, so sorting everything up front diverges.
        int index = 0;
        for (;; ++index) {
            bool firstHash = hash && index == 0;
            if (index == int(bool(hash))) {
                // A full-key hit supplies a legal move. A cutoff on that
                // move avoids generating and scoring the siblings entirely.
                moves = b.moves();
                if (moves.empty())
                    return {check ? -Mate + ply : 0, {}};
                if (hash)
                    moves.erase(std::remove(moves.begin(), moves.end(), hash), moves.end());
                order(b, moves, ply);
            }
            if (!firstHash && size_t(index - int(bool(hash))) >= moves.size())
                break;
            Move m = firstHash ? hash : moves[index - int(bool(hash))];
            bool capture = b.capture(m);
            int r = sparse && (b.p[Pawn] & bit(m.from)) ? (m.to ^ (b.turn ? 0 : 56)) / 8 : 0;
            Board child = b.play(m);
            bool gives = child.check();
            bool lever = r == 4 && !capture && !ext &&
                         (geo.pawn[b.turn][m.to] & child.p[Pawn] & child.side[child.turn]);
            bool liquidation = sparse && capture && minors && !(child.p[Knight] | child.p[Bishop]);
            bool extend = ((liquidation || gives) && ext < 3) || lever ||
                          (r >= 5 && !capture && !m.promo && ext < 2);
            // Look beyond the final queen capture when connected passers
            // have reached the fifth. Share the existing three-ply budget.
            int extra = extend;
            if (w.improved && ext < 2 && capture && (b.p[Queen] & bit(m.to)) &&
                !child.p[Queen] && advanced_pair(child, w))
                extra = 2;
            int d = depth - 1 + extra;
            descend(b, child, ply);
            past.push_back(b);
            auto visit = [&](int n, int a, int z) {
                return -negamax(child, n, -z, -a, ply + 1, ext + extra).value;
            };
            int v;
            if (!index)
                v = visit(d, alpha, beta);
            else {
                int reduction = 0;
                if (index >= 3 && depth >= 3 && !check && !gives && (!sparse || (ply && r < 3)) &&
                    !capture && !m.promo)
                    reduction = (!sparse && index >= 10 && depth >= 5) ? 2 : 1;
                // Do not shorten a forcing pawn attack, or take two plies
                // off a move near the root of the principal variation.
                if (w.improved && reduction) {
                    if ((bit(m.to) & child.p[Pawn]) &&
                        (geo.pawn[b.turn][m.to] & child.side[child.turn] &
                         ~(child.p[Pawn] | child.p[King])))
                        reduction = 0;
                    else if (ply < 2 || beta > alpha + 1)
                        reduction = 1;
                }
                v = visit(d - reduction, alpha, alpha + 1);
                if (reduction && v > alpha)
                    v = visit(d, alpha, alpha + 1);
                if (v > alpha && v < beta)
                    v = visit(d, alpha, beta);
            }
            past.pop_back();
            if (v > best.value)
                best = {v, m};
            if (v > alpha) {
                alpha = v;
                if (!capture && !m.promo)
                    history[b.turn][m.from][m.to] += depth * depth;
            }
            if (alpha >= beta) {
                stats.cutoffs++;
                if (!capture && !m.promo) {
                    auto &pair = killers[ply];
                    if (!(m == pair[0]) && !(m == pair[1]))
                        pair = {m, pair[0]};
                }
                break;
            }
        }
        table.store(k,
                    {depth, adjust(best.value, ply), bound(best.value, original, beta), best.move});
        return best;
    }
    // A mate score may come from a reduced line. Replay the winning strategy
    // with every legal defense, using hash moves as hints, never as proof.
    bool verifyMate(const Board &b, int ply, int distance, int &budget) {
        if (budget <= 0)
            return false;
        --budget;
        stats.nodes++;
        tick();
        stats.max_ply = max(stats.max_ply, ply);
        auto moves = b.moves();
        bool defending = ply % 2;
        if (moves.empty())
            return defending && b.check();
        if (ply >= distance || draw(b, ply))
            return false;

        Move hint;
        if (!defending) {
            auto it = table.entries.find(key(b));
            if (it != table.entries.end()) {
                hint = it->second.move;
                auto pos = std::find(moves.begin(), moves.end(), hint);
                if (pos != moves.end())
                    std::iter_swap(moves.begin(), pos);
            }
        }
        for (Move m : moves) {
            if (!budget)
                return false;
            Board child = b.play(m);
            // Quiescence may have found a finish beyond the stored line.
            if (!defending && !(m == hint) && !child.check())
                continue;
            past.push_back(b);
            bool won = verifyMate(child, ply + 1, distance, budget);
            past.pop_back();
            if (won != defending)
                return won;
        }
        return defending;
    }

    Result run(const Board &root, int limit, int &reached) {
        // Reuse bounds across iterations, never across unrelated searches.
        // Old cutoffs and hash moves otherwise change which lines get reduced.
        if (w.improved) {
            table.entries.clear();
            table.fifo.clear();
        }
        const int n = count(root.all());
        neuralSearch = w.improved && net;
        // A move cannot increase the piece count. The neural correction
        // is zero throughout this tree, even if a pawn promotes.
        if (n <= 6 && !verify)
            net = nullptr;
        if (net)
            accumulators.push_back(net->refresh(root));
        const int requested = limit;
        limit += n <= 6 ? 3 : n <= 10 ? 2 : n <= 16 ? 1 : 0;
        Result best{0, {}};
        for (int d = 1; d <= limit; d++) {
            int a = d <= 2 ? -Infinity : best.value - 50, z = d <= 2 ? Infinity : best.value + 50;
            Result v = negamax(root, d, a, z, 0, 0);
            if (v.value <= a || v.value >= z)
                v = negamax(root, d, -Infinity, Infinity, 0, 0);
            best.value = v.value;
            if (v.move)
                best.move = v.move;
            reached = d;
            if (abs(v.value) >= Mate - d)
                break;
            // Keep the selected depth and forcing extensions. Avoid stacking
            // whole-tree bonus iterations in costly, decisive heavy endings.
            if (neuralSearch && n <= 10 && d >= max(requested, 8) &&
                (root.p[Queen] | root.p[Rook]) &&
                ((abs(v.value) >= 20000 && stats.nodes >= 250000) ||
                 (abs(v.value) >= 700 && stats.nodes >= 1000000)))
                break;
            // Skip only bonus endgame iterations after the requested depth.
            if (w.improved && d >= requested && d < limit && best.move &&
                v.value >= Mate - 31) {
                int budget = 50000;
                past.push_back(root);
                bool proven = verifyMate(root.play(best.move), 1, Mate - v.value, budget);
                past.pop_back();
                if (proven)
                    break;
            }
        }
        // A drawn root intentionally has no move. Never invent a reply.
        if (!root.turn)
            best.value = -best.value;
        return best;
    }
};
} // namespace evergreen

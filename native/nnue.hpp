#pragma once
#include "context.hpp"
#include <string>

namespace evergreen {
// EGNNUE01: two views of the same 768 x 64 feature transformer.
// Weights are signed little-endian Q12, accumulated in 32 bits.
struct Network {
    static constexpr int width = 64, scale = 4096;
    using Row = std::array<int16_t, width>;
    using Accumulator = std::array<std::array<int32_t, width>, 2>;
    Row bias, head[2];
    std::array<Row, 768> features;
    int16_t output;
    int cap = 120;
    static constexpr int hidden = 16, inputs = 96;
    static constexpr int extraBytes = 2 * (hidden * (inputs + 2) + 1);
    bool contextual = false;
    std::array<std::array<int16_t, inputs>, hidden> weights{};
    std::array<int16_t, hidden> offsets{}, gains{};
    int16_t intercept = 0;

    explicit Network(const std::string &body) {
        constexpr size_t legacy = 2 * (width * (1 + 768 + 2) + 1);
        contextual = body.size() == legacy + 2 + extraBytes;
        if (!contextual && body.size() != legacy && body.size() != legacy + 2)
            throw std::invalid_argument("Wrong Evergreen NNUE size");
        size_t offset = 0;
        auto read = [&]() -> int16_t {
            unsigned low = uint8_t(body[offset++]);
            int high = int8_t(body[offset++]);
            return int16_t(high * 256 + low);
        };
        auto row = [&](auto &r) {
            for (auto &v : r)
                v = read();
        };
        row(bias);
        for (auto &r : features)
            row(r);
        row(head[0]);
        row(head[1]);
        output = read();
        if (body.size() != legacy) {
            cap = read();
            if (cap != 200 && cap != 150)
                throw std::invalid_argument("Invalid v3 output bound");
        }
        if (contextual) {
            for (auto &r : weights)
                row(r);
            row(offsets);
            row(gains);
            intercept = read();
        }
    }

    int residual(const Board &b) const {
        auto x = context(b);
        int64_t total = int64_t(intercept) * scale;
        for (int i = 0; i < hidden; ++i) {
            int32_t h = offsets[i];
            for (int j = 0; j < inputs; ++j)
                h += weights[i][j] * x[j];
            total += std::clamp(int(h), 0, scale) * gains[i];
        }
        return std::clamp(int(total * 100 / (scale * scale)), -120, 120);
    }

    void change(Accumulator &a, bool color, int piece, int sq, int sign) const {
        for (bool view : {false, true}) {
            int group = 6 * (view != color) + piece - 1;
            const auto &row = features[group * 64 + (view ? sq : sq ^ 56)];
            for (int i = 0; i < width; ++i)
                a[view][i] += sign * row[i];
        }
    }

    Accumulator refresh(const Board &b) const {
        Accumulator a;
        for (auto &view : a)
            std::copy(bias.begin(), bias.end(), view.begin());
        for (Bits todo = b.all(); todo;) {
            int s = take(todo);
            change(a, b.side[1] & bit(s), b.piece(s), s, 1);
        }
        return a;
    }

    // Diff color occupancy so even a same-piece capture replaces both
    // features. Castling, en passant and promotion use the same update.
    void update(Accumulator &a, const Board &before, const Board &after) const {
        for (bool c : {false, true}) {
            for (Bits todo = before.side[c] ^ after.side[c]; todo;) {
                int s = take(todo);
                bool added = after.side[c] & bit(s);
                change(a, c, (added ? after : before).piece(s), s, added ? 1 : -1);
            }
        }
    }

    // v3 adds dynamic geometry that piece-square inputs cannot express cheaply.
    // Evaluate both colors identically and keep the original small-ending fallback.
    static int ending(const Board &b, bool c) {
        int score = 0, king = b.king(c), enemy = b.king(!c);
        Bits own = b.side[c], other = b.side[!c];
        for (Bits pieces = own & (b.p[Knight] | b.p[Bishop]); pieces;) {
            int s = take(pieces);
            Bits moves = b.attacks(s, b.piece(s)) & ~own;
            int escapes = 0;
            while (moves && escapes < 2) {
                int to = take(moves);
                // A minor can often trade its way out, even onto a defended square.
                if ((bit(to) & other & ~b.p[Pawn]) || !b.attacked(to, !c))
                    ++escapes;
            }
            if (!escapes) {
                int pressure = std::clamp(distance(king, s) - distance(enemy, s), 0, 5);
                int loss = 48 + 18 * pressure + 10 * max(0, 4 - distance(enemy, s));
                score -= b.attacked(s, c) ? loss / 3 : loss;
            } else if (escapes == 1)
                score -= 12;
        }
        // Reward advanced passers whose next square can be supported, even
        // when the enemy king is blocking. A loose pawn gets no such bonus.
        for (Bits pawns = own & b.p[Pawn]; pawns;) {
            int s = take(pawns), r = (s ^ (c ? 0 : 56)) / 8;
            if (r < 3 || (front(s, c) & b.p[Pawn] & (file(s) | (adjacent(s) & other))))
                continue;
            int next = s + step(c);
            if (b.attacked(s, !c) && !b.attacked(s, c))
                continue;
            // An outside passer ties down the opposing king in minor endings.
            // Count empty files to the nearest opposing pawn on either wing.
            Bits foes = other & b.p[Pawn];
            if (foes && !b.p[Rook] && b.attacked(s, c)) {
                int gap = 7;
                while (foes)
                    gap = min(gap, abs((s & 7) - (take(foes) & 7)));
                score += 8 * std::clamp(gap - 1, 0, 3) * (r - 2);
            }
            if (b.attacked(next, c) || distance(king, next) < distance(enemy, next))
                score += 6 * (r - 2) + 4 * max(0, 4 - distance(king, next));
        }
        return score;
    }

    int correction(const Accumulator &a, const Board &b) const {
        if (count(b.all()) <= 6)
            return 0;
        bool turn = b.turn;
        int64_t sum = int64_t(output) * scale;
        for (int j = 0; j < 2; ++j)
            for (int i = 0; i < width; ++i)
                sum += std::clamp(int(a[turn ^ j][i]), 0, scale) * head[j][i];
        int cp = int(sum * 100 / (scale * scale));
        cp = std::clamp(cp, -cap, cap);
        if (cap == 200 && count(b.all()) <= 14 && !b.p[Queen]) {
            // Sparse minor piece endings are rare in the training data.
            if (!b.p[Rook])
                cp /= 2;
            cp += ending(b, turn) - ending(b, !turn);
        }
        if (cap == 150 && count(b.all()) <= 16 && !b.p[Queen]) {
            // Keep most of the trained signal and temper the explicit terms.
            int geometry = ending(b, turn) - ending(b, !turn);
            cp = cp * 3 / 4 + geometry * 2 / 3;
        }
        if (contextual)
            cp += residual(b);
        if (b.clock > 60)
            cp = cp * max(0, 100 - b.clock) / 40;
        return turn ? cp : -cp;
    }
};
} // namespace evergreen

#pragma once
#include "board.hpp"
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

    explicit Network(const std::string &body) {
        if (body.size() != 2 * (width * (1 + 768 + 2) + 1))
            throw std::invalid_argument("Wrong Evergreen NNUE size");
        size_t offset = 0;
        auto read = [&]() -> int16_t {
            unsigned low = uint8_t(body[offset++]);
            int high = int8_t(body[offset++]);
            return int16_t(high * 256 + low);
        };
        auto row = [&](Row &r) {
            for (auto &v : r)
                v = read();
        };
        row(bias);
        for (auto &r : features)
            row(r);
        row(head[0]);
        row(head[1]);
        output = read();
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

    int correction(const Accumulator &a, const Board &b) const {
        if (count(b.all()) <= 6)
            return 0;
        bool turn = b.turn;
        int64_t sum = int64_t(output) * scale;
        for (int j = 0; j < 2; ++j)
            for (int i = 0; i < width; ++i)
                sum += std::clamp(int(a[turn ^ j][i]), 0, scale) * head[j][i];
        int cp = int(sum * 100 / (scale * scale));
        cp = std::clamp(cp, -120, 120);
        if (b.clock > 60)
            cp = cp * max(0, 100 - b.clock) / 40;
        return turn ? cp : -cp;
    }
};
} // namespace evergreen

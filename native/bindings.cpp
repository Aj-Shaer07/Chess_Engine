#include "search.hpp"
#include <chrono>
#include <mutex>
#include <memory>
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
namespace py = pybind11;
using namespace evergreen;

static Board convert(py::handle obj) {
    Board b;
    const char *names[] = {"pawns", "knights", "bishops", "rooks", "queens", "kings"};
    for (int i = 1; i <= 6; i++)
        b.p[i] = obj.attr(names[i - 1]).cast<Bits>();
    auto sides = obj.attr("occupied_co").cast<std::array<Bits, 2>>();
    for (int c = 0; c < 2; c++) {
        b.side[c] = sides[c];
        if (count(b.side[c] & b.p[King]) != 1)
            throw py::value_error("Expected one king per side");
    }
    b.turn = obj.attr("turn").cast<bool>();
    b.rights = obj.attr("clean_castling_rights")().cast<Bits>();
    auto ep = obj.attr("ep_square");
    if (!ep.is_none())
        b.ep = ep.cast<int>();
    b.clock = obj.attr("halfmove_clock").cast<int>();
    return b;
}
static Weights load_weights(py::object module) {
    Weights w{};
    auto dict = [&](const char *name, int i) -> py::object {
        return module.attr(name)[py::int_(i)];
    };
    for (int i = 1; i <= 6; i++) {
        w.material[i] = dict("MG_VALUE", i).cast<int>();
        w.endMaterial[i] = dict("EG_VALUE", i).cast<int>();
        w.value[i] = dict("PIECE_VALUES", i).cast<int>();
        for (int j = 0; j < 64; j++) {
            w.mg[i][j] = dict("MG_PST", i)[py::int_(j)].cast<int>();
            w.eg[i][j] = dict("EG_PST", i)[py::int_(j)].cast<int>();
        }
    }
    auto mobility = module.attr("_MOBILITY").cast<std::array<std::array<int, 3>, 6>>();
    for (int i = 0; i < 6; i++)
        std::copy_n(mobility[i].begin(), 3, w.mobility[i]);
    for (int i = 0; i < 8; i++) {
        w.passMG[i] = module.attr("_PASS_MG")[py::int_(i)].cast<int>();
        w.passEG[i] = module.attr("_PASS_EG")[py::int_(i)].cast<int>();
        w.connected[i] = module.attr("_CONNECTED")[py::int_(i)].cast<int>();
        w.escort[i] = module.attr("_ROOK_ESCORT")[py::int_(i)].cast<int>();
    }
    return w;
}
static Board checked(py::object obj) {
    if (!obj.attr("is_valid")().cast<bool>() || obj.attr("chess960").cast<bool>())
        throw py::value_error("Expected a valid standard chess position");
    return convert(obj);
}
struct Engine {
    Weights w;
    Table table;
    std::mutex mutex;
    std::unique_ptr<const Network> net;
    bool verify;
    Engine(py::object module, bool improved, py::object data, bool verify)
        : w(load_weights(module)), verify(verify) {
        w.improved = improved;
        if (!data.is_none())
            net = std::make_unique<Network>(data.cast<std::string>());
    }
    py::dict run(py::object board, int depth, py::object poll, py::object probe, int localPieces) {
        if (depth < 1 || depth > 16)
            throw py::value_error("Invalid search depth");
        Board root = checked(board);
        Search s(w, table);
        s.net = net.get();
        s.verify = verify;
        s.localPieces = std::clamp(localPieces, 0, 6);
        auto copy = board.attr("copy")();
        while (py::len(copy.attr("move_stack")) && s.past.size() < size_t(root.clock)) {
            auto m = copy.attr("pop")();
            if (copy.attr("is_irreversible")(m).cast<bool>())
                break;
            s.past.push_back(convert(copy));
        }
        std::reverse(s.past.begin(), s.past.end());
        s.poll = [&]() {
            if (!poll.is_none()) {
                py::gil_scoped_acquire gil;
                poll();
            }
        };
        s.probe = [&](const Board &b) {
            py::gil_scoped_acquire gil;
            auto val = probe(b.p, b.side[1], b.turn, b.ep);
            if (val.is_none())
                return Infinity;
            int v = val.cast<int>();
            return abs(v) < 2 ? 0 : (v > 0 ? 20000 : -20000);
        };
        Result r;
        int reached = 0;
        auto start = std::chrono::steady_clock::now();
        {
            py::gil_scoped_release release;
            std::lock_guard<std::mutex> guard(mutex);
            r = s.run(root, depth, reached);
        }
        auto elapsed = std::chrono::duration<double>(std::chrono::steady_clock::now() - start);
        py::dict out;
        out["uci"] = r.move.uci();
        out["depth"] = reached;
        out["eval_cp"] = r.value;
        out["time_ms"] = int(elapsed.count() * 1000);
        out["nodes"] = s.stats.nodes;
        out["qnodes"] = s.stats.qnodes;
        out["tt_hits"] = s.stats.tt_hits;
        out["tt_probes"] = s.stats.tt_probes;
        out["max_ply"] = s.stats.max_ply;
        out["max_qply"] = s.stats.max_qply;
        out["cutoffs"] = s.stats.cutoffs;
        return out;
    }
};
PYBIND11_MODULE(_evergreen, m) {
    // Offline training batches: packed side-relative piece codes -> context
    // inputs followed by the quantized v3c prediction (little endian int16).
    m.def("context_batch", [](py::bytes records, py::bytes model) {
        std::string data = records;
        if (data.size() % 64)
            throw py::value_error("Invalid input size");
        Network net(model.cast<std::string>());
        std::string out;
        out.reserve(data.size() / 64 * 194);
        auto append = [&](int v) {
            out.push_back(char(uint16_t(v) & 255));
            out.push_back(char(uint16_t(v) >> 8));
        };
        for (size_t start = 0; start < data.size(); start += 64) {
            Board b;
            for (int j = 0; j < 64; j += 2) {
                int code = uint8_t(data[start+j]) + 256 * uint8_t(data[start+j+1]);
                if (code == 768)
                    break;
                if (code > 768 || (b.all() & bit(code % 64)))
                    throw py::value_error("Invalid piece code");
                b.side[code < 384] |= bit(code % 64);
                b.p[code / 64 % 6 + 1] |= bit(code % 64);
            }
            if (count(b.p[King] & b.side[0]) != 1 || count(b.p[King] & b.side[1]) != 1 ||
                (b.p[Pawn] & (rank(0) | rank(56))))
                throw py::value_error("Invalid board");
            for (auto v : context(b))
                append(v);
            append(net.correction(net.refresh(b), b));
        }
        return py::bytes(out);
    });
    py::class_<Engine>(m, "Engine", py::module_local())
        .def(py::init<py::object, bool, py::object, bool>(), py::arg("module"), py::arg("improved") = true,
             py::arg("network") = py::none(), py::arg("verify") = false)
        .def("search", &Engine::run, py::arg("board"), py::arg("depth"), py::arg("poll"),
             py::arg("probe"), py::arg("local_pieces") = 4)
        .def("evaluate", [](Engine &e, py::object board) {
            Board b = checked(board);
            return evaluate(b, e.w) + (e.net ? e.net->correction(e.net->refresh(b), b) : 0);
        })
        .def("legal",
             [](Engine &, py::object board) {
                 std::vector<std::string> out;
                 for (auto move : checked(board).moves())
                     out.push_back(move.uci());
                 return out;
             })
        .def("clear", [](Engine &e) {
            py::gil_scoped_release release;
            std::lock_guard<std::mutex> guard(e.mutex);
            e.table = Table{};
        });
}

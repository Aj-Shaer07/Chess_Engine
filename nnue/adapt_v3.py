"""Mix Stockfish-labelled Evergreen games with replay from the original split."""
import argparse
from pathlib import Path
import struct
import zlib

import chess
import torch
from algorithms import native
from nnue.train import features
from nnue.train_large import dataset
from nnue.train_v3 import warm_start

CAP = 150


def selfplay(path):
    classical = native.new_engine()
    geometry = native._evergreen.Engine(
        native.evaluation, network=bytes(len(native.load_network(native.MODELS["2"])))
        + struct.pack("<H", CAP))
    by_split = {"train": [], "valid": []}
    for line in path.read_text().splitlines():
        split, value, fen = line.split(" ", 2)
        b = chess.Board(fen)
        sign = 1 if b.turn else -1
        if abs(classical.evaluate(b)) > 800:
            continue
        # Account for the C++ geometry term instead of learning it twice.
        scale = .75 if not b.queens and chess.popcount(b.occupied) <= 16 else 1.
        x = [features(b, b.turn), features(b, not b.turn)]
        by_split[split].append((x, int(value)*sign, geometry.evaluate(b)*sign, scale))
    for split in ("train", "valid"):
        x, value, base, scale = zip(*by_split[split])
        yield (torch.tensor(x, dtype=torch.int32), torch.Tensor(value),
               torch.Tensor(base), torch.Tensor(scale))


def train(args):
    torch.set_num_threads(4)
    torch.manual_seed(516)
    net = warm_start()
    (sx, st, sb, ss), (hx, ht, hb, hs) = selfplay(args.labels)
    x, t, b = dataset(args.data / "train.bin", 1000000)
    vx, vt, vb = dataset(args.data / "valid.bin", 32000)
    print("selfplay train, validation", len(sx), len(hx))
    opt = torch.optim.AdamW(net.parameters(), lr=0.00045, weight_decay=0.01)
    lr = torch.optim.lr_scheduler.CosineAnnealingLR(opt, args.epochs, eta_min=0.00004)
    best = float("inf")
    for epoch in range(args.epochs):
        # Cycle through a fresh sample from the broad base distribution.
        sample = torch.randperm(len(t))[:150000]
        idx = torch.arange(len(st)).repeat(6)
        inputs = torch.cat([x[sample], sx[idx]])
        teacher = torch.cat([t[sample], st[idx]])
        base = torch.cat([b[sample], sb[idx]])
        scale = torch.cat([torch.ones(len(sample)), ss[idx]])
        for batch in torch.randperm(len(inputs)).split(2048):
            correction = net(inputs[batch]) * scale[batch]
            target = (teacher[batch] - base[batch]).clamp(-150, 150) / 100
            loss = torch.nn.functional.smooth_l1_loss(correction, target, reduction="none", beta=.4)
            prob = torch.sigmoid((base[batch] + 100 * correction) / 160)
            wdl = (prob - torch.sigmoid(teacher[batch] / 160)).square()
            loss = ((loss + 4 * wdl) / (1 + (teacher[batch] / 300).square())).mean()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
        lr.step()
        with torch.no_grad():
            val = (vt - vb - (100*net(vx)).clamp(-CAP, CAP)).abs()
            held = (ht - hb - hs * (100*net(hx)).clamp(-CAP, CAP)).abs()
            scores = [float(group.mean()) for group in
                      (val, val[vt.abs() <= 200], held, held[ht.abs() <= 200])]
        print(epoch+1, scores, flush=True)
        if sum(scores) < best:
            best = sum(scores)
            body = net.export()[12:] + struct.pack("<H", CAP)
            args.output.write_bytes(b"EGNNUE03" + struct.pack("<I", zlib.crc32(body)) + body)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("labels", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--epochs", type=int, default=12)
    train(parser.parse_args())

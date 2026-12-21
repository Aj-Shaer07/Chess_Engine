"""Fit a small position-dependent head without changing the v3c transformer."""
import argparse
from pathlib import Path
import struct
import zlib

import chess
import numpy as np
import torch
from torch import nn

from algorithms import native
from nnue.check_large import canonical

BASE = native.MODEL_DIR / "evergreen-v3c.nnue"


def extract(records, base):
    pieces = np.ascontiguousarray(records[:, :32], dtype="<i2")
    batch = native._evergreen.context_batch(pieces.tobytes(), base)
    raw = np.frombuffer(batch, dtype="<i2").reshape(-1, 97)
    static = records[:, 33].astype("float32") + raw[:, 96]
    return np.column_stack((raw[:, :96], static, records[:, 32])).astype("float32")


def labelled(path):
    groups = {"train": [], "valid": []}
    engine = native.new_engine()
    for line in path.read_text().splitlines():
        split, cp, fen = line.split(" ", 2)
        b = chess.Board(fen)
        score = engine.evaluate(b)
        if abs(score) <= 800:
            sign = 1 if b.turn else -1
            groups[split].append(canonical(b) + struct.pack("<hh", int(cp)*sign, score*sign))
    return [np.frombuffer(b"".join(groups[s]), dtype="<i2").reshape(-1, 34)
            for s in ("train", "valid")]


def export(net, std, base):
    params = (net[0].weight / std, net[0].bias, net[2].weight, net[2].bias)
    data = torch.cat([p.flatten() for p in params]).mul(4096).round()
    if not data.isfinite().all() or data.abs().max() > 32767:
        raise ValueError("Invalid Q12 weights")
    body = base + data.numpy().astype("<i2").tobytes()
    return b"EGNNUE04" + struct.pack("<I", zlib.crc32(body)) + body


def train(args):
    torch.set_num_threads(4)
    torch.manual_seed(603)
    base = native.load_network(BASE)
    def packed(name):
        return np.fromfile(args.data / (name + ".bin"), dtype="<i2").reshape(-1, 34)
    a, b = labelled(args.labels)
    selfplay = torch.from_numpy(extract(a, base))
    training = torch.from_numpy(extract(packed("train"), base))
    validation = [torch.from_numpy(extract(r, base)) for r in (packed("valid"), b)]
    std = training[:, :96].std(0).clamp_min(.5)
    net = nn.Sequential(nn.Linear(96, 16), nn.Hardtanh(0, 1), nn.Linear(16, 1))
    opt = torch.optim.AdamW(net.parameters(), lr=.003)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(opt, args.epochs, eta_min=.00015)
    best = float("inf")
    samples = torch.cat([training, selfplay.repeat(16,1)])
    def predict(x):
        return net(x[:, :96] / std).flatten()
    print("Training", len(training), "+", len(selfplay), "self-play")
    for epoch in range(args.epochs+1):
        if epoch:
            for idx in torch.randperm(len(samples)).split(4096):
                batch = samples[idx]
                static, teacher = batch[:, 96], batch[:, 97]
                y = predict(batch)
                target = (teacher - static).clamp(-180, 180) / 100
                loss = nn.functional.smooth_l1_loss(y, target, reduction="none", beta=.5)
                probability = torch.sigmoid((static + 100*y) / 170)
                loss += 5 * (probability - torch.sigmoid(teacher / 170)).square()
                opt.zero_grad(set_to_none=True)
                (loss / (1 + (teacher / 320).square())).mean().backward()
                opt.step()
            schedule.step()
        with torch.no_grad():
            scores = []
            for data in validation:
                change = (predict(data) * 100).clamp(-120,120) if epoch else 0
                error = (data[:, 97] - data[:, 96] - change).abs()
                scores.extend([float(error.mean()), float(error[data[:, 97].abs() <= 200].mean())])
            print(epoch, [round(x,3) for x in scores], flush=True)
            criterion = sum(scores)
            if criterion < best:
                best = criterion
                if epoch:
                    args.output.write_bytes(export(net, std, base))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("labels", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--epochs", type=int, default=26)
    train(parser.parse_args())

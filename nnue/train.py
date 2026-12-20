"""Train a bounded, side-to-move correction to Evergreen's static score."""
import argparse
import copy
from pathlib import Path
import struct
import zlib

import chess
import torch
from torch import nn

from algorithms import native

WIDTH = 64
SCALE = 4096
PAD = 768


def features(board, side):
    result = [(int(piece.color != side) * 6 + piece.piece_type - 1) * 64
              + (sq if side else sq ^ 56) for sq, piece in board.piece_map().items()]
    return result + [PAD] * (32 - len(result))


def dataset(path):
    engine = native.new_engine()
    if engine is None:
        raise RuntimeError("Build the current C++ extension before training")
    rows = {"train": [], "valid": []}
    for line in path.read_text().splitlines():
        split, cp, fen = line.split(" ", 2)
        board = chess.Board(fen)
        baseline = engine.evaluate(board)
        if abs(baseline) > 800:
            continue
        error = (int(cp) - baseline) * (1 if board.turn else -1)
        rows[split].append(([features(board, board.turn), features(board, not board.turn)], error, int(cp)))
    for split in ("train", "valid"):
        x, y, teacher = zip(*rows[split])
        yield torch.tensor(x), torch.tensor(y, dtype=torch.float32), torch.tensor(teacher)


class Network(nn.Module):
    def __init__(self):
        super().__init__()
        self.embedding = nn.EmbeddingBag(PAD + 1, WIDTH, mode="sum", padding_idx=PAD)
        nn.init.normal_(self.embedding.weight, std=0.035)
        self.bias = nn.Parameter(torch.full((WIDTH,), 0.2))
        self.head = nn.Linear(2 * WIDTH, 1)

    def forward(self, x):
        acc = self.embedding(x.flatten(0, 1)) + self.bias
        return self.head(acc.clamp(0, 1).reshape(-1, WIDTH * 2)).flatten()

    def export(self):
        params = [self.bias, self.embedding.weight[:PAD], self.head.weight, self.head.bias]
        values = torch.cat([p.detach().flatten() for p in params])
        weights = (values * SCALE).round()
        if not torch.isfinite(weights).all() or weights.abs().max() > 32767:
            raise ValueError("Invalid quantized weights")
        body = weights.numpy().astype("<i2").tobytes()
        return b"EGNNUE01" + struct.pack("<I", zlib.crc32(body)) + body


def train(args):
    torch.set_num_threads(4)
    torch.manual_seed(args.seed)
    (x, y, teacher), (vx, vy, vt) = dataset(args.data)
    net = Network()
    optimizer = torch.optim.AdamW(net.parameters(), lr=0.003)
    # Weight close games more heavily. A large centipawn error in an
    # already won position should not dominate a difficult trade decision.
    weights = 1 / (1 + (teacher.float() / 200).square())
    close = vt.abs() <= 200
    best = vy[close].abs().mean().item()
    selected = None
    print(f"{len(y)} train, {len(vy)} validation, close baseline MAE {best:.2f} cp", flush=True)
    for epoch in range(args.epochs):
        for batch in torch.randperm(len(y)).split(512):
            prediction = net(x[batch])
            errors = nn.functional.smooth_l1_loss(prediction, y[batch].clamp(-80, 80) / 100,
                                                beta=0.5, reduction="none")
            loss = (errors * weights[batch]).mean()
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
        with torch.no_grad():
            cp = (net(vx) * 100).clamp(-120, 120)
            absolute = (vy - cp).abs()
            mae = absolute[close].mean().item()
        print(f"epoch {epoch+1} close MAE {mae:.2f}, overall {absolute.mean():.2f} cp", flush=True)
        if mae < best:
            best = mae
            selected = copy.deepcopy(net)
        if epoch == args.epochs // 2:
            optimizer.param_groups[0]["lr"] *= 0.3
    if selected is None:
        raise RuntimeError("No improvement on validation set. No weights written.")
    args.output.write_bytes(selected.export())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    train(parser.parse_args())

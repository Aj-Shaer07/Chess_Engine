"""Fit the Evergreen residual network on packed, unique position records."""
import argparse
from pathlib import Path
import time

import numpy as np
import torch
from torch import nn

from nnue.train import Network, PAD


def dataset(path, expected):
    if path.stat().st_size != expected * 68:
        raise ValueError(f"{path} must contain exactly {expected} complete records")
    data = torch.from_numpy(np.fromfile(path, dtype="<i2").reshape(-1, 34))
    x = data[:, :32].int()
    # Swap piece colors and flip the ranks for the opposite perspective.
    mirror = ((x + 384) % PAD) ^ 56
    mirror[x == PAD] = PAD
    inputs = torch.stack([x, mirror], 1)
    teacher, baseline = data[:, 32:].float().unbind(1)
    return inputs, teacher, baseline


def train(args):
    torch.set_num_threads(args.threads)
    torch.manual_seed(42)
    x, teacher, base = dataset(args.data / "train.bin", args.count)
    vx, vt, vb = dataset(args.data / "valid.bin", args.valid)
    close = vt.abs() <= 200
    print(f"{len(x)} training / {len(vt)} validation ({int(close.sum())} close)")
    net = Network()
    optimizer = torch.optim.AdamW(net.parameters(), lr=0.002, weight_decay=0.02)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, args.epochs, eta_min=0.0001)
    target = (teacher - base).clamp(-100, 100) / 100
    weights = 1 / (1 + (teacher / 300).square())
    initial = (vt - vb).abs()
    best = (initial.mean() + initial[close].mean()).item()
    best_epoch = 0
    print(f"baseline MAE {initial.mean():.3f} cp, close {initial[close].mean():.3f}")
    for epoch in range(1, args.epochs + 1):
        start = time.perf_counter()
        net.train()
        for batch in torch.randperm(len(x)).split(4096):
            prediction = net(x[batch])
            errors = nn.functional.smooth_l1_loss(prediction, target[batch], beta=0.4, reduction="none")
            loss = (errors * weights[batch]).mean()
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
        schedule.step()
        net.eval()
        with torch.no_grad():
            cp = (net(vx) * 100).clamp(-120, 120)
            errors = (vt - vb - cp).abs()
            mae, local = errors.mean().item(), errors[close].mean().item()
        if mae + local < best:
            best, best_epoch = mae + local, epoch
            args.output.write_bytes(net.export())
        print(f"{epoch:2} MAE {mae:.3f}, close {local:.3f}, best {best_epoch}, "
              f"{time.perf_counter() - start:.1f}s", flush=True)
    if not best_epoch:
        raise RuntimeError("No checkpoint beat the baseline")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--epochs", type=int, default=18)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--count", type=int, default=1_000_000)
    parser.add_argument("--valid", type=int, default=32_000)
    train(parser.parse_args())

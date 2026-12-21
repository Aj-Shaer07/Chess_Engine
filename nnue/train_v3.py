"""Fine-tune the quantized v2 checkpoint on the original packed train split."""
import argparse
from pathlib import Path
import struct
import zlib

import numpy as np
import torch
from algorithms import native
from nnue.train import Network, SCALE, PAD
from nnue.train_large import dataset


def warm_start():
    net = Network()
    values = np.frombuffer(native.load_network(native.MODELS["2"]), dtype="<i2")
    flat = torch.from_numpy(values.astype("float32")) / SCALE
    with torch.no_grad():
        for param in [net.bias, net.embedding.weight[:PAD], net.head.weight, net.head.bias]:
            param.copy_(flat[:param.numel()].reshape_as(param))
            flat = flat[param.numel():]
    assert not flat.numel()
    return net


def train(data, output, epochs, balanced=False):
    torch.set_num_threads(4)
    torch.manual_seed(173)
    net = warm_start()
    x, teacher, base = dataset(data / "train.bin", 1_000_000)
    vx, vt, vb = dataset(data / "valid.bin", 32_000)
    ending = (x[:, 0] != PAD).sum(1) <= 14
    ve = (vx[:, 0] != PAD).sum(1) <= 14
    close = vt.abs() <= 200
    print("Endgames train/validation", int(ending.sum()), int(ve.sum()))
    # Emphasize sparse boards and close scores, but keep imbalanced positions.
    weights = (1 + 2 * ending.float()) / (1 + (teacher / 400).square())
    target = (teacher - base).clamp(-220, 220) / 100
    if balanced:
        # Train for accuracy around equality without letting large evaluator
        # disagreements in very sparse positions dominate the gradients.
        weights = (1 + 0.35 * ending.float()) / (1 + (teacher / 240).square())
        target = (teacher - base).clamp(-145, 145) / 100
    opt = torch.optim.AdamW(net.parameters(), lr=0.00065 if balanced else 0.001, weight_decay=0.02)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(opt, epochs, eta_min=0.00005)
    best = float("inf")
    for epoch in range(epochs + 1):
        if epoch:
            for batch in torch.randperm(len(x)).split(4096):
                pred = net(x[batch])
                loss = torch.nn.functional.smooth_l1_loss(
                    pred, target[batch], beta=0.55, reduction="none")
                if balanced:
                    pred_cp = base[batch] + 100 * pred
                    prob_error = (torch.sigmoid(pred_cp / 140) -
                                  torch.sigmoid(teacher[batch] / 140))
                    loss = loss + 6 * prob_error.square()
                opt.zero_grad(set_to_none=True)
                (weights[batch] * loss).mean().backward()
                opt.step()
            schedule.step()
        with torch.no_grad():
            cap = (150 if balanced else 200) if epoch else 120
            err = (vt - vb - (net(vx)*100).clamp(-cap, cap)).abs()
            scores = [float(t.mean()) for t in (err, err[close], err[ve])]
        print(epoch, "MAE overall, close, ending", *scores, flush=True)
        criterion = (scores[0] + 3 * scores[1] + 0.2 * scores[2]) if balanced else sum(scores)
        if epoch and criterion < best:
            best = criterion
            body = net.export()[12:] + struct.pack("<H", cap)
            output.write_bytes(b"EGNNUE03" + struct.pack("<I", zlib.crc32(body)) + body)
            print("Saved epoch", epoch, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--balanced", action="store_true")
    args = parser.parse_args()
    train(args.data, args.output, args.epochs, args.balanced)

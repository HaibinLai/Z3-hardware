"""Optional CPU rerun. The gallery builds from committed CSVs without Torch."""

import argparse
import csv
from decimal import Decimal, localcontext
from itertools import permutations
import json
from pathlib import Path
import platform

import torch
from torch.nn import functional as F


def gradients():
    target = torch.tensor([0])
    with localcontext() as ctx:
        ctx.prec = 90
        for j in range(1200, 2101):
            m = j / 100
            x = torch.tensor([[0.0, -m]], dtype=torch.float32, requires_grad=True)
            q = Decimal.from_float(x[0, 1].item()).exp()
            ref = -q / (1 + q)
            standard = torch.autograd.grad(F.cross_entropy(x, target), x)[0][0, 0]
            rewritten = torch.autograd.grad(torch.log1p(torch.exp(x[0, 1] - x[0, 0])), x)[0][0, 0]
            yield -x[0, 1].item(), float(ref), standard.item(), rewritten.item()


def products():
    ones = torch.ones(4, dtype=torch.float32)
    for p in range(19, 30):
        for order in sorted(set(permutations("AB11"))):
            entries = [dict(A=2**p, B=-(2**p)).get(k, 1) for k in order]
            x = torch.tensor(entries, dtype=torch.float32)
            assert sum(entries) == 2
            yield (
                p,
                "".join(order),
                2**p + 1,
                torch.dot(x, ones).item(),
                torch.matmul(x[None], ones[:, None]).item(),
            )


def main(folder):
    folder.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(1)
    for name, fields, rows in [
        ("gradient", "margin,reference,standard,rewritten", gradients()),
        ("dot", "p,order,condition_number,dot,matmul", products()),
    ]:
        with (folder / f"{name}.csv").open("w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(fields.split(","))
            w.writerows(rows)
    info = dict(
        torch=str(torch.__version__),
        python=platform.python_version(),
        os=platform.system(),
        arch=platform.machine(),
        threads=torch.get_num_threads(),
        device="cpu",
    )
    print(info)
    (folder / "torch.json").write_text(json.dumps(info, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, help="Output directory for this run")
    main(p.parse_args().folder)

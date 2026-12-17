#!/usr/bin/env python3
"""Check the published RTL traces offline, or regenerate them with run.sh."""

import argparse
import csv
import gzip
import hashlib
import itertools
import json
from collections import Counter
from functools import lru_cache
from pathlib import Path
import struct
import subprocess

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
DOMAIN = (-(1 << 24), -1, 0, 1, 1 << 24)
BUCKET = 1 << 17


@lru_cache(None)
def bits(x):
    return struct.pack(">f", x).hex()


@lru_cache(None)
def value(h):
    return struct.unpack(">f", bytes.fromhex(h))[0]


def tree(a):
    # The products a_i * 1 are exact. Fold opposite halves, rounding each add.
    while len(a) > 1:
        m = len(a) // 2
        a = [value(bits(a[i] + a[i + m])) for i in range(m)]
    return bits(a[0] + 0)


def gallery():
    with (HERE.parent / "precision_gallery/data/dot.csv").open() as f:
        data = list(csv.DictReader(f))
    pairs = [(int(row["p"]), row["order"]) for row in data]
    assert pairs == list(
        itertools.product(
            range(19, 30), sorted(set("".join(s) for s in itertools.permutations("AB11")))
        )
    )
    for (p, order), row in zip(pairs, data):
        assert row["dot"] == row["matmul"]
        lookup = {"A": 1 << p, "B": -(1 << p), "1": 1}
        yield p, order, tuple(lookup[s] for s in order), bits(float(row["dot"]))


def extension():
    # Keep the 132 CPU-matched cases separate from the 48 RTL-only cases.
    orders = sorted(set(map("".join, itertools.permutations("AB11"))))
    for p, order in itertools.product(range(30, 34), orders):
        lookup = {"A": 1 << p, "B": -(1 << p), "1": 1}
        yield p, order, tuple(lookup[s] for s in order)


def controls(n):
    # Exercise lane pairing, non-unit multipliers, fraction bits and nonzero C.
    for i in range(n):
        yield tuple(range(1, n + 1)), tuple(-0.5 if j == i else 0 for j in range(n)), 0.25
    yield (1 + 2**-10,) + (0,) * (n - 1), (1 + 2**-10,) * n, 0


def simulate_dots(work, out, n):
    tests = list(controls(n))
    sweep = list(gallery()) if n == 4 else []
    extra = list(extension()) if n == 4 else []
    with (work / "dot.hex").open("w") as f:
        for a, b, c in tests:
            print(" ".join(map(bits, (*a, *b, c))), file=f)
        tail = " 3f800000" * n + " 00000000\n"
        for a in itertools.chain((s[2] for s in sweep + extra), itertools.product(DOMAIN, repeat=n)):
            f.write(" ".join(map(bits, a)) + tail)

    def run(name):
        trace = work / (name + ".txt")
        with trace.open("w") as f:
            subprocess.run([work / name / "Vtb"], cwd=work, stdout=f, check=True)
        with trace.open() as f:
            for line in f:
                if line.startswith("DOT "):
                    _, vx, vt = line.split()
                    yield vx, vt

    old, new = run(f"vortex{n}"), run(f"vx_dec{n}")
    wide = run("wide") if sweep else None
    for a, b, c in tests:
        ref = bits(sum(x * y for x, y in zip(a, b)) + c)
        assert next(old) == next(new) == (ref, ref), (a, b, c)
        if wide:
            assert next(wide) == (ref, ref)
    if sweep:
        with (out / "permutations.csv").open("w") as f:
            print("p,order,vortex,ventus,vortex29", file=f)
            for p, order, _, _ in sweep:
                vx, vt = next(old)
                assert next(new) == (vx, vt)
                w, t = next(wide)
                assert t == vt
                print(p, order, vx, vt, w, sep=",", file=f)
        with (out / "extended.csv").open("w") as f:
            print("p,order,vortex,ventus,vortex29", file=f)
            for p, order, _ in extra:
                vx, vt = next(new)
                assert next(old) == (vx, vt)
                w, t = next(wide)
                assert t == vt
                print(p, order, vx, vt, w, sep=",", file=f)
    # The Cartesian cases are implicit in row order for the larger trace.
    path = out / ("dot4.csv" if n == 4 else "dot8.csv.gz")
    stream = path.open("wb") if n == 4 else gzip.GzipFile(path, "wb", mtime=0)
    with stream as f:
        f.write(b"a0,a1,a2,a3,vortex,ventus\n" if n == 4 else b"vortex,ventus\n")
        for a in itertools.product(DOMAIN, repeat=n):
            vx, vt = next(old)
            assert next(new) == (vx, vt), ("upstream drift", a)
            if wide:
                assert next(wide) == (vx, vt), ("wider window", a)
            prefix = ",".join(map(str, a)) + "," if n == 4 else ""
            f.write(f"{prefix}{vx},{vt}\n".encode())
    for rows in (old, new, wide):
        if rows:
            assert next(rows, None) is None


def simulate_nyuzi(work, out):
    def bins(path, tag):
        text = subprocess.check_output([work / path], cwd=work, text=True)
        return [line.split()[1:] for line in text.splitlines() if line.startswith(tag + " ")]

    rtl = bins("nyuzi_obj/Vtb", "RTL")
    emu = bins("emu", "EMU")
    assert len(rtl) == len(emu) == 192
    with (out / "nyuzi.csv").open("w") as f:
        print("first,last,rtl,emulator", file=f)
        for (base, y), (x, z) in zip(rtl, emu):
            assert base == x
            print(base, f"{int(x, 16) + BUCKET - 1:08x}", y, z, sep=",", file=f)


def check_dots(root, n):
    digest = hashlib.sha256()
    counts = Counter()
    zero = Counter()
    witness = tuple(
        json.loads((HERE.parents[1] / "results/ventus_tree_case.json").read_text())["a"]
    )
    stream = (root / "dot4.csv").open() if n == 4 else gzip.open(root / "dot8.csv.gz", "rt")
    with stream as f:
        rows = csv.DictReader(f)
        for a in itertools.product(DOMAIN, repeat=n):
            row = next(rows)
            if n == 4:
                assert tuple(int(row[f"a{i}"]) for i in range(n)) == a
            vx, vt = row["vortex"], row["ventus"]
            digest.update(bytes.fromhex(vx + vt))
            ref = bits(sum(a))  # Integer sum is exact, followed by a single FP32 RNE.
            counts["bit_matches"] += vx == vt
            counts["vortex_matches_rne"] += vx == ref
            counts["ventus_matches_rne"] += vt == ref
            counts["ventus_matches_tree"] += vt == tree(a)
            if n == 8 and sum(a) == 0:
                assert vx == bits(0)
                zero[str(value(vt))] += 1
            if a == witness:
                assert vx == bits(2) and vt == bits(1)
        assert next(rows, None) is None
    size = len(DOMAIN) ** n
    return dict(
        cases=size,
        **counts,
        **({"ventus_when_sum_zero": dict(sorted(zero.items()))} if zero else {}),
        disagreements=size - counts["bit_matches"],
        output_pairs_sha256=digest.hexdigest(),
    )


def check_sweep(root):
    counts = Counter()
    with (root / "permutations.csv").open() as f:
        rows = csv.DictReader(f)
        for p, order, a, cpu in gallery():
            r = next(rows)
            assert (int(r["p"]), r["order"]) == (p, order)
            assert sum(a) == 2 and r["ventus"] == tree(a)
            for name in ("vortex", "ventus", "vortex29"):
                counts[name + "_exact"] += r[name] == bits(2)
                counts[name + "_matches_gallery_cpu"] += r[name] == cpu
            counts["disagreements"] += r["vortex"] != r["ventus"]
            counts["neither_exact"] += r["vortex"] != bits(2) and r["ventus"] != bits(2)
            counts["cases"] += 1
        assert next(rows, None) is None
    return dict(counts)


def check_extension(root):
    counts = Counter()
    with (root / "extended.csv").open() as f:
        rows = csv.DictReader(f)
        for p, order, a in extension():
            r = next(rows)
            assert (int(r["p"]), r["order"]) == (p, order)
            assert sum(a) == 2 and r["ventus"] == tree(a)
            for name in ("vortex", "ventus", "vortex29"):
                counts[name + "_exact"] += r[name] == bits(2)
                counts[name + "_zero"] += r[name] == bits(0)
            counts["cases"] += 1
        assert next(rows, None) is None
    return dict(counts)


def check_nyuzi(root):
    summary = {}
    with (root / "nyuzi.csv").open() as f:
        rows = csv.DictReader(f)
        for e in (252, 253, 254):
            counts = Counter()
            for i in range(64):
                x = (e << 23) + i * BUCKET
                r = next(rows)
                assert int(r["first"], 16) == x and int(r["last"], 16) == x + BUCKET - 1
                y, z = int(r["rtl"], 16), int(r["emulator"], 16)
                assert 0 < z < 0x7F800000
                assert z == int(bits(1.0 / value(r["first"])), 16) & 0xFFFE0000
                assert 0 <= y < 1 << 31
                counts["bit_matches"] += BUCKET * (y == z)
                if y == 0:
                    counts["rtl_zero"] += BUCKET
                elif y >= 0x7F800000:
                    counts["rtl_inf" if y == 0x7F800000 else "rtl_nan"] += BUCKET
                else:
                    counts["rtl_finite_nonzero"] += BUCKET
            summary[str(e)] = dict(
                cases=64 * BUCKET, **counts, disagreements=64 * BUCKET - counts["bit_matches"]
            )
        assert next(rows, None) is None
    return summary


def main():
    if not __debug__:
        raise SystemExit("Run without -O so all trace checks are enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--simulate", type=Path, help="directory containing the built RTL harnesses"
    )
    args = parser.parse_args()
    root = RESULTS
    if args.simulate:
        work = args.simulate.resolve()
        root = work / "results"
        root.mkdir(exist_ok=True)
        for n in (4, 8):
            simulate_dots(work, root, n)
        simulate_nyuzi(work, root)
    report = {
        "dot4": check_dots(root, 4),
        "dot8": check_dots(root, 8),
        "permutations": check_sweep(root),
        "extended": check_extension(root),
        "nyuzi": check_nyuzi(root),
    }
    rendered = json.dumps(report, indent=2) + "\n"
    print(rendered, end="")
    if args.simulate:
        (root / "summary.json").write_text(rendered)
        for name in ("dot4.csv", "permutations.csv", "extended.csv", "nyuzi.csv"):
            assert (root / name).read_bytes() == (RESULTS / name).read_bytes(), name
    assert report == json.loads((RESULTS / "summary.json").read_text())


if __name__ == "__main__":
    main()

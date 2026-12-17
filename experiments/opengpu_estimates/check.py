#!/usr/bin/env python3
"""Recheck compressed traces with Python's standard library, without an HDL build."""

import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "results"
OPS = ("vfrec7", "vfrsqrt7")
EXPONENTS = (0, 252, 253, 254)
INF, NAN = 0x7F800000, 0x7FC00000


def entry(op, i):
    # Midpoint estimates independently recover the published 7-bit tables.
    # prepare.py checks every entry against the pinned manual on each build.
    if op == "vfrec7":
        y = 2 / (1 + (i + 0.5) / 128)
    else:
        y = math.sqrt((2 if i < 64 else 4) / (1 + (i % 64 + 0.5) / 64))
    return round(128 * (y - 1))


def oracle(x, op, rm):
    sign, mag = x & 0x80000000, x & 0x7FFFFFFF
    if mag > INF:
        return NAN, 0 if mag & (1 << 22) else 16
    if mag == 0:
        return sign | INF, 8
    if op == "vfrsqrt7" and sign:
        return NAN, 16
    if mag == INF:
        return sign, 0
    e, f = divmod(mag, 1 << 23)
    if e == 0:
        shift = 24 - f.bit_length()
        f, e = (f << shift) - (1 << 23), 1 - shift
    if op == "vfrsqrt7":
        index = ((e & 1) << 6) | (f >> 17)
        return ((380 - e) // 2 << 23) | (entry(op, index) << 16), 0
    if e < -1:
        maximum = rm == 1 or (rm == 2 and not sign) or (rm == 3 and bool(sign))
        return sign | (INF - int(maximum)), 5
    fraction = entry(op, f >> 16) << 16
    if e >= 253:
        return sign | ((fraction + (1 << 23)) >> (e - 252)), 0
    return sign | ((253 - e) << 23) | fraction, 0


def read_rows(name):
    with (ROOT / name).open() as f:
        for row in csv.DictReader(f):
            yield {k: v if k == "op" else int(v, 16) for k, v in row.items()}


def verify(row, x):
    op = row["op"]
    expected = oracle(x, op, row["rm"])
    assert (row["isa"], row["isa_flags"]) == expected, row
    assert (row["repaired"], row["repaired_flags"]) == expected, row
    mag = x & 0x7FFFFFFF
    small = 0x00200000 <= mag < 0x00400000
    large = 0x7E800000 <= mag < INF
    assert (row["original"] != expected[0]) == (op == "vfrec7" and (small or large)), row
    assert (row["original_flags"] != expected[1]) == (op == "vfrec7" and small), row


def summary():
    # Visit every normalization/table boundary, even if equal outputs were merged.
    rows = iter(read_rows("ranges.csv"))
    sweep = {}
    for op in OPS:
        sweep[op] = {}
        for e in EXPONENTS:
            start, limit = e << 23, (e + 1) << 23
            counts = Counter()
            while start < limit:
                row = next(rows)
                end = row["last"] + 1
                assert (row["op"], row["rm"], row["first"]) == (op, 0, start)
                assert start < end <= limit
                x = start
                while x < end:
                    verify(row, x)
                    # Seven high fraction bits suffice for both operations.
                    width = 1 << (16 if e else max(0, x.bit_length() - 8))
                    x = (x // width + 1) * width
                verify(row, end - 1)
                n = end - start
                counts["inputs"] += n
                for variant in ("original", "repaired"):
                    for suffix in ("", "_flags"):
                        counts[variant + suffix + "_mismatches"] += n * (
                            row[variant + suffix] != row["isa" + suffix]
                        )
                counts["original_nan"] += n * (row["original"] > INF)
                counts["original_infinity"] += n * (row["original"] == INF)
                counts["original_zero"] += n * (row["original"] == 0)
                start = end
            sweep[op][str(e)] = dict(counts)
    assert next(rows, None) is None
    probes = list(read_rows("probes.csv"))
    seen = set()
    for row in probes:
        x = row["first"]
        assert x == row["last"]
        verify(row, x)
        seen.add((row["op"], row["rm"], x))
    mags = {x & 0x7FFFFFFF for _, _, x in seen}
    assert len(mags) == 22 and len(seen) == len(probes) == 440
    assert all(
        (op, rm, s | x) in seen
        for op in OPS
        for rm in range(5)
        for s in (0, 0x80000000)
        for x in mags
    )
    # Published SEW=32 examples in the RISC-V V text.
    for x, rec, rsqrt in [
        (0x00718ABC, 0x7E900000, 0x5F080000),
        (0x7F765432, 0x00214000, 0x1F820000),
    ]:
        for op, y in zip(OPS, (rec, rsqrt)):
            assert (op, 0, x) in seen and oracle(x, op, 0) == (y, 0)

    answers = (ROOT / "proof.txt").read_text().splitlines()[1::2]
    assert answers == 2 * ["sat"] + 4 * ["unsat"]
    # Cardinalities follow from the two sign-independent intervals proved in properties.smt2.
    small = 2 * (0x00400000 - 0x00200000)
    large = 2 * (INF - 0x7E800000)
    return {
        "rne_sweep": sweep,
        "directed_transactions": len(seen),
        "formal_per_rounding_mode": {
            "encodings_per_op": 1 << 32,
            "vfrec7_original_result_mismatches": small + large,
            "vfrec7_original_flags_mismatches": small,
            "vfrsqrt7_original_result_or_flags_mismatches": 0,
            "either_op_repaired_result_or_flags_mismatches": 0,
        },
        "sha256": {
            name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
            for name in ("ranges.csv", "probes.csv", "proof.txt", "spike.txt")
        },
    }


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so trace checks are enabled.")
    assert summary() == json.loads((ROOT / "summary.json").read_text())
    print(
        "Verified both RNE sweeps, 440 probes and recorded proof outputs. Run run.sh to repeat Z3."
    )

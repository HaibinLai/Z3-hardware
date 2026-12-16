"""Reproduce two Vortex DSP_SEED bug figures from RTL snapshots and partition logs.

Run with Python 3, matplotlib, numpy, iverilog and vvp on PATH.
The fresh simulation covers the first 8192 consecutive FP32 patterns above
and including 2**126, and a sparse sweep elsewhere. Full counts use the
published Verilator extrema and are never extrapolated from the plotted dots.
"""

import csv
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BASE, N = 0x7E800000, 1 << 23
DEN = 1 << 47
TOL = Fraction(1, 10000)  # RTU tolerance quoted in the original source, line 22
OUT = ROOT / "figures"
TB = """
module tb;
  reg clk = 0, reset = 1;
  reg [31:0] x = 0;
  wire [31:0] y;
  wire [4:0] flags;
  integer f;
  VortexRecipTop dut(clk, reset, x, 32'b0, 32'b0, y, flags);
  task tick;
    begin #1 clk=1; #1 clk=0; end
  endtask
  initial begin
    f = $fopen("inputs.hex", "r");
    tick;
    reset = 0;
    while ($fscanf(f, "%h", x) == 1) begin
      repeat (5) tick;
      $display("%08h %08h", x, y);
    end
    $fclose(f);
  end
endmodule
"""


def exact(bits):
    return Fraction(struct.unpack(">f", struct.pack(">I", bits))[0])


def error(x, y):
    if y >> 23 & 255 == 255:
        assert y & (N - 1), "unexpected infinity"
        return None
    return abs(exact(x) * exact(y) - 1)


def simulate(variant, xs):
    src = ROOT / "variants" / variant / "build/preprocessed.sv"
    hashes = json.loads((ROOT / "results/published-models.json").read_text())
    assert hashlib.sha256(src.read_bytes()).hexdigest() == hashes[str(src.relative_to(ROOT))]
    with TemporaryDirectory() as tmp:
        path = Path(tmp)
        (path / "tb.sv").write_text(TB)
        (path / "inputs.hex").write_text("".join(f"{x:08x}\n" for x in xs))
        subprocess.run(
            ["iverilog", "-g2012", "-s", "tb", "-o", "sim", str(src), "tb.sv"], cwd=tmp, check=True
        )
        lines = subprocess.check_output(["vvp", "sim"], cwd=tmp, text=True).splitlines()
    pairs = dict(tuple(int(v, 16) for v in line.split()) for line in lines)
    assert list(pairs) == xs
    for case in json.loads((ROOT / "results/probes/directed.json").read_text()):
        assert pairs[int(case["x"], 16)] == int(case[variant]["bits"], 16)
    return pairs


def partitions(variant, exponent):
    path = ROOT / "variants" / variant / f"results/native-e{exponent}-partitions.tsv"
    with path.open() as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    assert [int(r["index"]) for r in rows] == list(range(1024))
    assert all(int(r["finite"]) + int(r["nan"]) == 8192 for r in rows)
    return rows


def check(old, new):
    before = partitions("original", 253)
    assert all(int(r["finite"]) == 8192 for r in before)
    # Every signed error in each remaining bin is strictly below -1e-4.
    assert all(Fraction(int(r["max_numerator"]), DEN) < -TOL for r in before[1:])
    first = [exact(x) * exact(old[x]) - 1 for x in range(BASE, BASE + 8192)]
    assert [min(first), max(first)] == [
        Fraction(int(before[0][k]), DEN) for k in ("min_numerator", "max_numerator")
    ]
    crossing = next(k for k, v in enumerate(first) if abs(v) > TOL)
    assert all(v < -TOL for v in first[crossing:])
    for e in [253, 254]:
        fixed = partitions("fixed", e)
        assert all(int(r["finite"]) == 8192 and not int(r["zero"]) for r in fixed)
        peak = max(abs(int(r[k])) for r in fixed for k in ("min_numerator", "max_numerator"))
        assert Fraction(peak, DEN) <= TOL
        region = next(
            r
            for r in json.loads((ROOT / "results/summary.json").read_text())["regions"]
            if r["exponent"] == e
        )
        assert Fraction(peak, DEN) == Fraction(region["certified_max_abs"])
    top = partitions("original", 254)
    assert sum(int(r["nan"]) for r in top) == N - 1 and sum(int(r["zero"]) for r in top) == 1
    assert old[BASE + N] == 0 and new[BASE + N] == 0x400000
    for x in old:
        if BASE <= x < BASE + N:
            assert (error(x, old[x]) > TOL) == (x >= BASE + crossing)
        if BASE + N < x < BASE + 2 * N:
            assert error(x, old[x]) is None
        if 0x00800000 <= x < BASE + 2 * N:
            assert error(x, new[x]) <= TOL
    print("Inputs simulated per revision:", len(old))
    print("First violation:", crossing, hex(BASE + crossing), "total", N - crossing, "of", N)
    for k in [crossing - 1, crossing, N // 2, N - 1, N, N + N // 2]:
        x = BASE + k
        print(
            f"{x:08x}",
            *(
                f"{d[x]:08x} {float(error(x, d[x])) if error(x, d[x]) is not None else 'NaN'}"
                for d in [old, new]
            ),
        )
    return crossing


def run():
    directed = json.loads((ROOT / "results/probes/directed.json").read_text())
    # Log-spaced ULP offsets for the tolerance plot, linear sweep for the transfer curve.
    ks = np.unique(np.rint(np.geomspace(1, N - 1, 235)).astype(int))
    sweep = [int(v) for v in np.linspace(BASE - N, BASE + 2 * N - 1, 601, dtype=np.int64)]
    xs = sorted(
        set(
            [int(r["x"], 16) for r in directed]
            + list(range(BASE, BASE + 8192))
            + [BASE + int(k) for k in ks]
            + sweep
            + [BASE + N - 1, BASE + N, BASE + N + 1]
        )
    )
    old, new = (simulate(v, xs) for v in ["original", "fixed"])
    crossing = check(old, new)
    return ks, sweep, old, new, crossing


INK, GRAY, GRID = "#18293D", "#475B70", "#DFE6EC"
GREEN, ORANGE, BLUE = "#00877D", "#BB500E", "#2E68B5"


def setup(title, subtitle):
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 12,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.edgecolor": GRAY,
            "axes.labelcolor": INK,
            "xtick.color": GRAY,
            "ytick.color": GRAY,
            "text.color": INK,
            "pdf.fonttype": 42,
            "svg.fonttype": "path",
            "svg.hashsalt": "Vortex",
        }
    )
    fig = plt.figure(figsize=(11.4, 6.55), facecolor="white")
    ax = fig.add_axes([0.104, 0.176, 0.858, 0.595])
    fig.text(0.034, 0.938, title, fontsize=19.4, fontweight="bold", va="center")
    fig.text(0.035, 0.878, subtitle, fontsize=12.5, color=GRAY, va="center")
    ax.tick_params(which="both", length=0, pad=7, labelsize=11)
    ax.grid(True, color=GRID, lw=0.9)
    ax.set_axisbelow(True)
    return fig, ax


def save(fig, name):
    OUT.mkdir(exist_ok=True)
    for suffix in ("png", "pdf", "svg"):
        fig.savefig(
            OUT / f"{name}.{suffix}",
            dpi=200,
            facecolor="white",
            metadata={"CreationDate": None}
            if suffix == "pdf"
            else ({"Date": None} if suffix == "svg" else {}),
        )
    svg = OUT / f"{name}.svg"
    svg.write_text("".join(line.rstrip() + "\n" for line in svg.read_text().splitlines()))
    plt.close(fig)


def scatter(ks, old, new, crossing):
    fig, ax = setup(
        f"Vortex reciprocal error exceeds tolerance after {crossing} FP32 steps",
        "DSP_SEED  /  First subnormal outputs     ·     Each dot is a simulated input. The horizontal line marks the RTU tolerance.",
    )
    ks = np.unique(np.append(ks, [crossing, N // 2]))

    def ratios(d):
        return [float(error(BASE + int(k), d[BASE + int(k)]) / TOL) for k in ks]

    a, b = np.array(ratios(old)), np.array(ratios(new))
    ax.set(xscale="log", yscale="log", xlim=(0.74, 1.42e7), ylim=(3e-11, 1.3e5))
    ax.set_xticks([10**k for k in range(8)])
    ax.set_yticks([10.0**k for k in range(-10, 5, 2)])
    ax.minorticks_off()
    ax.axhline(1, color=INK, lw=1.65)
    for m, c, name in [
        (a <= 1, GREEN, "Original, within tolerance"),
        (a > 1, ORANGE, "Original, over tolerance"),
    ]:
        ax.scatter(
            ks[m], a[m], s=32, edgecolors="white", linewidths=0.65, c=c, label=name, zorder=3
        )
    ax.scatter(
        ks,
        b,
        s=24,
        c=BLUE,
        edgecolors="white",
        linewidths=0.52,
        zorder=3,
        label="Repaired, same inputs",
    )
    ax.legend(
        loc="lower left",
        bbox_to_anchor=(-0.015, 1.012),
        frameon=False,
        ncol=3,
        fontsize=11.5,
        markerscale=1.48,
        borderaxespad=0,
        handletextpad=0.2,
        columnspacing=1.6,
    )
    ax.set_ylabel(r"Relative error  $|xy-1|$  /  $10^{-4}$", labelpad=9)
    ax.set_xlabel(
        r"FP32 steps above $2^{126}$  ($k$),  where $x = 2^{126}(1+k\,/\,2^{23})$", labelpad=7
    )
    ax.text(1.1, 1.75, "RTU tolerance", fontsize=11.5, fontweight="bold")
    for k, xytext, label in [
        (crossing, (13, 140), f"First violation\n{BASE + crossing:#010x}"),
        (N // 2, (1.8e4, 6.8e3), "50% error\n5,000× tolerance"),
    ]:
        val = a[ks == k][0]
        ax.scatter([k], [val], s=186, facecolors="none", edgecolors=INK, linewidths=1.5, zorder=4)
        ax.annotate(
            label,
            xy=(k, val),
            xytext=xytext,
            ha="left",
            va="center",
            arrowprops=dict(arrowstyle="-", color=GRAY, lw=1.1, shrinkB=8),
            fontsize=11.7,
            color=INK,
            linespacing=1.35,
            bbox=dict(boxstyle="round,pad=.15", fc="white", ec="none", alpha=0.93),
        )
    ax.text(1.2e3, 2.2e-9, "Repaired RTL stays below tolerance", color=BLUE, fontsize=11.6)
    fig.text(
        0.035,
        0.026,
        f"Full interval  [2¹²⁶, 2¹²⁷)     ·     {N - crossing:,} of {N:,} inputs exceed tolerance before repair. None do afterward.",
        color=GRAY,
        fontsize=11.5,
    )
    save(fig, "reciprocal-tolerance")


def curve(sweep, old, new):
    fig, ax = setup(
        "A finite input produces a NaN in the Vortex reciprocal unit",
        "DSP_SEED  /  FP32     ·     The original result falls to zero at 2¹²⁷. Every larger positive finite input produces a NaN.",
    )
    xs = sorted(set(sweep + [BASE, BASE + N // 2, BASE + N, BASE + N + N // 2]))
    scale = 1 << 126
    u = np.array([float(exact(x) / scale) for x in xs])

    def outputs(d):
        return np.array(
            [float(exact(d[x]) * scale) if error(x, d[x]) is not None else np.nan for x in xs]
        )

    a, b = outputs(old), outputs(new)
    assert all(np.isnan(a[u > 2])) and all(np.isfinite(b))
    ax.set(xlim=(0.45, 4.035), ylim=(-0.105, 2.12))
    ax.set_xticks(np.arange(0.5, 4.1, 0.5))
    ax.set_yticks([0, 0.25, 0.5, 1, 1.5, 2], ["0", "0.25", "0.5", "1", "1.5", "2"])
    ax.axvspan(1, 2, color="#FFF5E9", zorder=-2)
    ax.axvspan(2, 4, color="#FCECE8", zorder=-2)
    ax.axvline(1, lw=1.1, color=GRAY, linestyle="--")
    ax.axvline(2, lw=1.1, color=GRAY, linestyle="--")
    ax.plot(u, 1 / u, lw=1.9, color=INK, label="Exact reciprocal")
    ax.plot(u, a, lw=2.4, color=ORANGE, label="Original RTL")
    ax.scatter(
        u[::9],
        b[::9],
        s=32,
        edgecolors="white",
        linewidths=0.6,
        color=GREEN,
        label="Repaired RTL",
        zorder=5,
    )
    ax.set_xlabel(r"Input  $x\,/\,2^{126}$", labelpad=8)
    ax.set_ylabel(r"Output  $y\,\times\,2^{126}$", labelpad=11)
    ax.legend(
        loc="lower left",
        bbox_to_anchor=(-0.01, 1.008),
        frameon=False,
        ncol=3,
        fontsize=11.5,
        handlelength=2.1,
        markerscale=1.4,
        borderaxespad=0,
        columnspacing=2.1,
    )
    ax.text(1.5, 1.76, "Wrong scale", ha="center", fontweight="bold", fontsize=13, color=ORANGE)
    ax.text(1.5, 1.56, "Finite, but too small", ha="center", color=INK, fontsize=11.4)
    ax.text(3, 1.76, "8,388,607 NaNs", ha="center", fontweight="bold", fontsize=14, color="#A53729")
    ax.text(3, 1.56, "No finite output to plot", ha="center", color=INK, fontsize=11.4)
    ax.scatter([1.5, 2], [a[xs.index(BASE + N // 2)], 0], s=76, c=ORANGE, ec="white", zorder=6)
    for p, t, label in [((1.5, 1 / 3), (0.65, 0.105), "50% error"), ((2, 0), (2.19, 0.12), "Zero")]:
        ax.annotate(
            label,
            p,
            xytext=t,
            va="center",
            fontsize=11.5,
            color=ORANGE,
            fontweight="bold",
            arrowprops=dict(arrowstyle="-", color=ORANGE, lw=1.1, shrinkB=5),
        )
    ax.annotate(
        "0x7f400000\nNaN → 0x002aaaab",
        xy=(3, 1 / 3),
        xytext=(3, 0.96),
        ha="center",
        va="center",
        linespacing=1.4,
        arrowprops=dict(arrowstyle="-", color=GREEN, lw=1.35, shrinkB=6),
        fontsize=12,
        color=INK,
    )
    ax.scatter([3], [b[xs.index(BASE + N + N // 2)]], s=113, ec=GREEN, fc="white", lw=2, zorder=6)
    fig.text(
        0.035,
        0.026,
        "Icarus RTL sweep   ·   NaN count from exhaustive Verilator results   ·   The repaired and exact curves overlap at this scale.",
        color=GRAY,
        fontsize=11.1,
    )
    save(fig, "reciprocal-output")


if __name__ == "__main__":
    ks, sweep, old, new, crossing = run()
    scatter(ks, old, new, crossing)
    curve(sweep, old, new)

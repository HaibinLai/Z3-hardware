"""Build the five detailed plots. See README.md for data provenance."""

import csv
import json
from pathlib import Path
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
import numpy as np

ROOT = Path(__file__).resolve().parent
RTL = ROOT.parent / "vortex_reciprocal"
sys.path.insert(0, str(RTL / "scripts"))
from reciprocal_failure import simulate, error, INK, GRAY, GREEN, BLUE, ORANGE, GRID, TOL  # noqa: E402

DATA = ROOT / "data"
OUT = ROOT / "figures"
RED = "#9D2C51"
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
    }
)


def figure(title, subtitle):
    fig = plt.figure(figsize=(11.4, 6.3), facecolor="white")
    fig.text(0.042, 0.934, title, fontsize=19.2, fontweight="bold", va="center")
    fig.text(0.043, 0.872, subtitle, fontsize=12, color=GRAY, va="center")
    return fig


def axis(fig, box):
    ax = fig.add_axes(box)
    ax.tick_params(which="both", length=0, pad=7, labelsize=11)
    ax.grid(True, color=GRID, lw=0.85)
    ax.set_axisbelow(True)
    return ax


def save(fig, name, foot):
    fig.text(0.043, 0.036, foot, color=GRAY, fontsize=11.1)
    for ext in ("png", "pdf"):
        fig.savefig(
            OUT / f"{name}.{ext}", dpi=180, metadata={"CreationDate": None} if ext == "pdf" else {}
        )
    plt.close(fig)


def map_data():
    # One interior FP32 input per cell, avoiding the special case at fraction = 0.
    bins = 128
    es = range(249, 255)
    xs = [(e << 23) + (2 * i + 1) * (1 << 15) for e in es for i in range(bins)]
    witnesses = [
        int(c["x"], 16) for c in json.loads((RTL / "results/probes/directed.json").read_text())
    ]
    colors = ["#e0f2f1", "#93d6ce", "#31988e", "#f9ba73", "#df7536", RED]

    def code(err):
        if err is None:
            return 5
        return sum(err >= b for b in [TOL / 10000, TOL / 1000, TOL, 100 * TOL])

    grids = []
    for idx, variant in enumerate(("original", "fixed")):
        outputs = simulate(variant, sorted(set(xs + witnesses)))
        values = [error(x, outputs[x]) for x in xs]
        z = np.array([code(v) for v in values]).reshape(len(es), bins)
        if idx == 0:
            assert (z[-1] == 5).all() and (z[-2] >= 3).all()
            original = outputs
        else:
            assert z.max() <= 2 and all(original[x] == outputs[x] for x in xs if x >> 23 <= 252)
        grids.append(z)
    return es, colors, grids


def fp_map():
    es, colors, grids = map_data()
    fig = figure(
        "The patch changes outputs at biased exponents 253 and 254",
        "Vortex DSP_SEED    /    Positive FP32 inputs    ·    Each cell shows one RTL output at the center of a fraction bin.",
    )
    for idx, (title, z) in enumerate(zip(("Original RTL", "Repaired RTL"), grids)):
        ax = axis(fig, [0.09 + idx * 0.47, 0.295, 0.395, 0.46])
        ax.grid(False)
        ax.imshow(
            z,
            cmap=ListedColormap(colors),
            interpolation="nearest",
            aspect="auto",
            vmin=0,
            vmax=5,
            origin="lower",
            extent=(0, 1, 248.5, 254.5),
        )
        for y in np.arange(249.5, 254.5):
            ax.axhline(y, color="white", lw=1.1)
        ax.set_title(title, fontsize=14, weight="bold", pad=12, loc="left")
        ax.set_xticks([0, 0.25, 0.5, 0.75, 1])
        ax.set_yticks(list(es))
        ax.set_xlabel(r"Fraction field  $f\,/\,2^{23}$", labelpad=6)
        if idx == 0:
            ax.set_ylabel("Biased exponent", labelpad=8)
            ax.text(0.5, 254, "NaN", color="white", ha="center", va="center", fontweight="bold")
    labels = ["< 10⁻⁸", "10⁻⁸ to 10⁻⁷", "10⁻⁷ to 10⁻⁴", "10⁻⁴ to 10⁻²", "≥ 10⁻²", "NaN"]
    fig.text(0.043, 0.121, "Relative error", weight="bold", fontsize=11.4)
    for pos, c, label in zip([0.193, 0.294, 0.45, 0.605, 0.76, 0.874], colors, labels):
        fig.add_artist(
            plt.Rectangle((pos, 0.118), 0.018, 0.028, transform=fig.transFigure, color=c)
        )
        fig.text(pos + 0.024, 0.12, label, fontsize=10.9)
    save(
        fig,
        "fp32-map",
        "Icarus Verilog   ·   768 samples per circuit. The exact power of two at fraction zero is outside this sample.",
    )


def ulp_counts():
    report = json.loads((RTL / "results/summary.json").read_text())
    regions = report["regions"]
    assert [r["exponent"] for r in regions] == [127, 253, 254]
    triples = []
    for r in regions:
        hist = r["fixed"]["signed_ulp_distance_counts"]
        bins = [hist.get(str(i), 0) for i in (-1, 0, 1)]
        assert (
            sum(bins) == report["cases_per_region"]
            and bins[0] + bins[-1] == r["fixed"]["correctly_rounded_mismatches"]
        )
        triples.append(bins)
    low, exact, high = np.array(triples).T
    return low, exact, high


def ulp():
    low, exact, high = ulp_counts()
    total = int(sum(low + high))
    fig = figure(
        "The repaired reciprocal can still miss by one FP32 step",
        "Vortex DSP_SEED    /    Signed distance from the correctly rounded reciprocal    ·    All 8,388,608 fractions per row",
    )
    ax = axis(fig, [0.16, 0.218, 0.637, 0.522])
    ax.grid(axis="y", visible=False)
    ys = np.array([2, 1, 0])
    ax.barh(ys, -low, height=0.35, color=BLUE)
    ax.barh(ys, high, height=0.35, color=ORANGE)
    ax.axvline(0, c=INK, lw=1.4)
    for y, below, above, n in zip(ys, low, high, exact):
        ax.text(-below - 1100, y, f"{below:,}", ha="right", va="center", color=BLUE, weight="bold")
        ax.text(above + 1100, y, f"{above:,}", ha="left", va="center", color=ORANGE, weight="bold")
        ax.text(
            1.055,
            y,
            f"{n:,}",
            va="center",
            transform=ax.get_yaxis_transform(),
            color=GREEN,
            weight="bold",
        )
    ax.text(
        1.055,
        1.09,
        "Exact matches",
        transform=ax.transAxes,
        color=GREEN,
        weight="bold",
        fontsize=11.5,
    )
    ax.text(0.02, 1.09, "← One step low", transform=ax.transAxes, color=BLUE, weight="bold")
    ax.text(0.51, 1.09, "One step high →", transform=ax.transAxes, color=ORANGE, weight="bold")
    ax.set_yticks(ys, ["E = 127", "E = 253", "E = 254"])
    ax.set_ylim(-0.55, 2.55)
    ax.set_xlim(-15200, 57000)
    ax.set_xticks(np.arange(-10000, 50001, 10000), ["10k", "0", "10k", "20k", "30k", "40k", "50k"])
    ax.set_xlabel("Number of positive inputs", labelpad=9)
    ax.spines["left"].set_visible(False)
    save(
        fig,
        "ulp-distance",
        f"Verilator   ·   {total:,} of {sum(low + high + exact):,} inputs differ by one step. None differ by more in the three exponent groups shown.",
    )


def gradient_data():
    m, ref, g, h = np.loadtxt(DATA / "gradient.csv", delimiter=",", skiprows=1).T
    info = json.loads((DATA / "torch.json").read_text())
    k = np.flatnonzero(g == 0)[0]
    assert np.all(g[k:] == 0) and np.all(h < 0) and np.max(abs(h / ref - 1)) < 1e-6
    return m, ref, g, h, info, k


def gradient():
    m, ref, g, h, info, k = gradient_data()
    fig = figure(
        "The target gradient vanishes while the reference is still nonzero",
        f"PyTorch {info['torch']}    /    {info['arch']} CPU    ·    FP32 logits [0, −m], target class 0    ·    {len(m)} margins at intervals of 0.01",
    )
    ax = axis(fig, [0.107, 0.195, 0.845, 0.545])
    ax.axvspan(m[k], 21, color="#FFF1E7", zorder=-2)
    ax.axvline(m[k], color=GRAY, ls="--", lw=1.3)
    ax.plot(m, g / ref, c=ORANGE, lw=2, label="Cross-entropy")
    ax.plot(m, h / ref, c=GREEN, lw=2.4, label="Binary log1p rewrite")
    ax.set(xlim=(12, 21), ylim=(-0.12, 2.1))
    ax.set_yticks([0, 0.5, 1, 1.5, 2])
    ax.set_ylabel("Target gradient / reference", labelpad=9)
    ax.set_xlabel("Logit margin  m", labelpad=7)
    ax.legend(loc="lower left", bbox_to_anchor=(-0.01, 1.01), frameon=False, ncol=2)
    ax.text(
        17.05,
        1.69,
        f"First zero in sweep:  m = {m[k]:.2f}",
        fontsize=12.2,
        weight="bold",
        color=ORANGE,
    )
    ax.text(17.05, 1.43, "The rewritten gradient tracks the reference.", fontsize=11.3)
    j = np.flatnonzero(m == 18)[0]
    ax.scatter([18], [0], s=65, color=ORANGE, ec="white", zorder=4)
    ax.annotate(
        f"m = 18    /    reference ≈ {ref[j]:.3g}",
        (18, 0),
        xytext=(17.15, 0.48),
        arrowprops=dict(arrowstyle="-", color=GRAY, shrinkB=5),
        fontsize=11.8,
    )
    save(
        fig,
        "gradient",
        "Reference: −exp(−m) / (1 + exp(−m)), evaluated with 90-digit Decimal arithmetic at the actual FP32 input.",
    )


def dot_data():
    with (DATA / "dot.csv").open() as f:
        rows = list(csv.DictReader(f))
    powers = sorted({int(r["p"]) for r in rows})
    orders = sorted({r["order"] for r in rows})
    a = {(r["order"], int(r["p"])): float(r["dot"]) for r in rows}
    assert all(r["dot"] == r["matmul"] for r in rows)
    matrix = np.array([[a[order, p] for p in powers] for order in orders])
    assert set(matrix.ravel()) == {0.0, 1.0, 2.0}
    return powers, orders, matrix


def cancellation():
    powers, orders, matrix = dot_data()
    fig = figure(
        "Same four numbers, different order, three possible FP32 sums",
        "PyTorch CPU    /    Dot product with four ones    ·    A = 2ᵖ, B = −2ᵖ    ·    The exact result is 2 for every cell.",
    )
    ax = axis(fig, [0.145, 0.183, 0.626, 0.612])
    ax.grid(False)
    ax.imshow(
        matrix,
        aspect="auto",
        cmap=ListedColormap([RED, "#FCC27D", "#CBEBE6"]),
        interpolation="nearest",
        vmin=0,
        vmax=2,
    )
    ax.set_yticks(
        range(len(orders)), [" ".join(o) for o in orders], fontfamily="monospace", fontsize=10.5
    )
    ax.set_xticks(range(len(powers)), powers)
    ax.set_xlabel("Exponent p    ·    Dot product condition number = 2ᵖ + 1", labelpad=6)
    for (i, j), v in np.ndenumerate(matrix):
        ax.text(
            j,
            i,
            str(int(v)),
            color="white" if v == 0 else INK,
            weight="bold",
            fontsize=10.1,
            ha="center",
            va="center",
        )
    for x in np.arange(0.5, len(powers) - 1):
        ax.axvline(x, color="white", lw=0.95)
    for y in np.arange(0.5, len(orders) - 1):
        ax.axhline(y, color="white", lw=0.95)
    for i, (v, c, label) in enumerate(
        [(2, GREEN, "Exact"), (1, ORANGE, "50% error"), (0, RED, "100% error")]
    ):
        fig.text(0.804, 0.727 - i * 0.16, f"{v}    {label}", color=c, weight="bold")
        fig.text(0.804, 0.684 - i * 0.16, f"{np.sum(matrix == v)} cases", color=GRAY, fontsize=11)
    info = json.loads((DATA / "torch.json").read_text())
    save(
        fig,
        "cancellation",
        f"PyTorch {info['torch']}   ·   {info['arch']} CPU   ·   torch.dot and 1 × 4 by 4 × 1 torch.matmul matched on all {matrix.size} cases in this run.",
    )


def laplace(x):
    y = x * x.dtype.type(4)
    y[:-1] -= x[1:]
    y[1:] -= x[:-1]
    y[:, :-1] -= x[:, 1:]
    y[:, 1:] -= x[:, :-1]
    return y


def cg_trace(dtype, tol=1e-8):
    # 2D five-point operator. Only the recursive norm determines the stop.
    def norm(a):
        return np.sqrt(np.sum(np.square(a, dtype=np.float64), dtype=np.float64))

    b = laplace(np.ones((128, 128), dtype=np.float64))
    x = np.zeros_like(b, dtype=dtype)
    r = b.astype(dtype)
    d = r.copy()
    rr = np.sum(r * r)
    bn = norm(b)
    trace = [(1.0, 1.0)]
    for _ in range(1280):
        q = laplace(d)
        alpha = rr / np.sum(d * q)
        x += alpha * d
        r -= alpha * q
        rr2 = np.sum(r * r)
        trace.append((norm(r) / bn, norm(b - laplace(x.astype(np.float64))) / bn))
        if trace[-1][0] <= tol:
            return np.array(trace).T
        d *= rr2 / rr
        d += r
        rr = rr2
    raise RuntimeError("CG exceeded iteration budget")


def convergence():
    tol = 1e-8
    rec, true = cg_trace(np.float32, tol)
    _, control = cg_trace(np.float64, tol)
    assert rec[-1] <= tol < true[-1] and control[-1] <= tol
    k = len(rec) - 1
    fig = figure(
        "The solver stops while the recomputed residual is still too large",
        f"NumPy {np.__version__}    /    Conjugate gradients on a 128 × 128 Poisson grid    ·    The stopping rule uses the recursive residual.",
    )
    ax = axis(fig, [0.107, 0.195, 0.846, 0.546])
    ax.set_yscale("log")
    ax.set(xlim=(0, k * 1.21), ylim=(2e-9, 2))
    ax.set_yticks([1e-8, 1e-6, 1e-4, 1e-2, 1])
    ax.plot(true, lw=2.6, color=ORANGE, label="FP32 solve, residual recomputed in FP64")
    ax.plot(rec, lw=1.9, color=BLUE, label="FP32 recursive residual")
    ax.axhline(tol, xmax=1 / 1.21, color=INK, lw=1.3, ls="--")
    ax.axvline(k, color=GRAY, lw=1, ls=":")
    ax.text(6, 1.7e-8, "Stopping tolerance", color=INK, fontsize=11.2)
    ax.text(k - 6, 0.18, f"Stop at step {k}", ha="right", fontsize=11.6, weight="bold")
    ax.set_xlabel("CG iteration", labelpad=7)
    ax.set_ylabel("Relative residual norm", labelpad=7)
    for ys, col in [(true, ORANGE), (rec, BLUE)]:
        ax.scatter([k], [ys[-1]], s=65, color=col, ec="white", zorder=6)
        ax.text(
            k + 5, ys[-1], f"{ys[-1]:.2e}", va="center", color=col, weight="bold", fontsize=11.2
        )
    ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(-0.014, 1.01), ncol=2)
    ax.annotate(
        f"{true[-1] / tol:,.0f}× the tolerance",
        xy=(k - 9, true[-1]),
        xytext=(k * 0.675, 0.008),
        arrowprops=dict(arrowstyle="-", color=ORANGE),
        color=ORANGE,
        weight="bold",
    )
    print("CG FP32", k, rec[-1], true[-1], "FP64", len(control) - 1, control[-1])
    save(
        fig,
        "cg-residual",
        f"Control   ·   With FP64 throughout, the recomputed residual reaches {control[-1]:.3g} at iteration {len(control) - 1} on the same problem.",
    )


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    fp_map()
    ulp()
    gradient()
    cancellation()
    convergence()

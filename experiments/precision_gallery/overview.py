"""Draw the README plate from the same RTL runs and data as the seven figures."""

import numpy as np
import gallery as g
import reciprocal_failure as rtl
from matplotlib import pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.patches import Rectangle

W, H = 900, 1130
INK, GRAY, TEAL, BLUE, RUST, RED = g.INK, g.GRAY, g.GREEN, g.BLUE, g.ORANGE, g.RED
AMBER = "#efac5c"


def rect(x, y, w, h):
    return [x / W, 1 - (y + h) / H, w / W, h / H]


def label(fig, x, y, s, sz=13, c=INK, bold=False, align="left"):
    fig.text(
        x / W,
        1 - y / H,
        s,
        fontsize=sz,
        color=c,
        va="center",
        ha=align,
        weight="bold" if bold else "normal",
    )


def band(fig, y, title, note):
    fig.add_artist(Rectangle((0, 1 - (y + 40) / H), 1, 40 / H, transform=fig.transFigure, fc=INK))
    label(fig, 17, y + 20, title, 16, "white", True)
    label(fig, W - 17, y + 20, note, 12.5, "#cee5f3", align="right")


def panel(fig, x, y, letter, title, subtitle):
    label(fig, x, y, letter, 16, TEAL, True)
    label(fig, x + 25, y, title, 16, INK, True)
    label(fig, x, y + 24, subtitle, 13, GRAY)


def axes(fig, x, y, w=365, h=137):
    ax = g.axis(fig, rect(x, y, w, h))
    ax.tick_params(labelsize=12, pad=5)
    ax.spines["left"].set_color("#9eaebd")
    ax.spines["bottom"].set_color("#9eaebd")
    return ax


def outputs(fig, sweep, old, new):
    panel(
        fig,
        16,
        66,
        "A",
        "When the reciprocal becomes NaN",
        "The original output hits zero at x = 2¹²⁷.",
    )
    ax = axes(fig, 67, 116)
    xs = sorted(set(sweep + [rtl.BASE + rtl.N]))
    u = np.array([float(rtl.exact(x) / (1 << 126)) for x in xs])

    def series(d):
        return [
            np.nan if rtl.error(x, d[x]) is None else float(rtl.exact(d[x]) * (1 << 126))
            for x in xs
        ]

    ax.axvspan(2, 4, color="#fae9ec", zorder=-3)
    ax.plot(u, 1 / u, c=INK, lw=1.6)
    ax.plot(u, series(old), c=RUST, lw=2.5)
    ax.scatter(u[::14], series(new)[::14], s=20, c=TEAL, ec="white", lw=0.45, zorder=4)
    ax.scatter([2], [0], s=48, c=RUST, ec="white", zorder=5)
    ax.text(3, 1.52, "8,388,607 NaNs", ha="center", color=RED, weight="bold")
    ax.text(0.96, 0.28, "Original", ha="center", color=RUST, weight="bold")
    ax.text(3, 0.65, "Repaired", ha="center", color=TEAL, weight="bold")
    ax.set(
        xlim=(0.45, 4.04),
        ylim=(-0.1, 2.1),
        xticks=[0.5, 1, 2, 3, 4],
        yticks=[0, 1, 2],
        xlabel="Input  x / 2¹²⁶",
        ylabel="Output  y × 2¹²⁶",
    )


def tolerance(fig, ks, old, new, k):
    panel(
        fig,
        468,
        66,
        "B",
        "First tolerance violation",
        f"The error exceeds 10⁻⁴ after {k} FP32 steps.",
    )
    ax = axes(fig, 527, 116, w=354)
    ks = np.unique(np.append(ks, k))

    def ratio(d):
        return [float(rtl.error(x, d[x]) / rtl.TOL) for x in (rtl.BASE + int(i) for i in ks)]

    ax.set(
        xscale="log",
        yscale="log",
        xlim=(0.65, 1.55e7),
        ylim=(3e-11, 1e5),
        xticks=[1, 100, 1e4, 1e6],
        yticks=[1e-10, 1e-5, 1, 1e4],
        xlabel="FP32 steps above 2¹²⁶",
        ylabel="Error / 10⁻⁴",
    )
    ax.axhline(1, c=INK, lw=1.3)
    ax.scatter(ks, ratio(old), c=RUST, s=10, lw=0, zorder=3)
    ax.scatter(ks, ratio(new), c=TEAL, s=9, lw=0, zorder=3)
    ax.scatter(
        [k], [ratio(old)[np.searchsorted(ks, k)]], s=105, fc="none", ec=INK, lw=1.5, zorder=4
    )
    ax.annotate(
        f"k = {k}",
        (k, 1),
        xytext=(4, 270),
        arrowprops=dict(arrowstyle="-", color=GRAY, shrinkB=6),
        weight="bold",
    )
    ax.text(1e5, 4e-7, "Repaired", ha="center", color=TEAL, weight="bold")


def fields(fig):
    panel(
        fig,
        16,
        328,
        "C",
        "Which inputs trigger the error?",
        "768 inputs per circuit. Teal ≤ 10⁻⁴. Red = NaN.",
    )
    es, colors, grids = g.map_data()
    for j, (grid, name) in enumerate(zip(grids, ["Original", "Repaired"])):
        ax = axes(fig, 69 + j * 193, 394, 169, 119)
        ax.grid(False)
        ax.set_title(name, fontsize=12.5, weight="bold", color=[RUST, TEAL][j], pad=5)
        ax.imshow(
            grid,
            interpolation="nearest",
            aspect="auto",
            origin="lower",
            cmap=ListedColormap(colors),
            vmin=0,
            vmax=5,
            extent=(0, 1, 248.5, 254.5),
        )
        ax.set_xticks([0, 0.5, 1], ["0", "0.5", "1"])
        for y in np.arange(249.5, 254.5):
            ax.axhline(y, c="white", lw=0.7)
        ax.set_yticks(list(es) if not j else [])
        if not j:
            ax.set_ylabel("Exponent")
            ax.text(
                0.5,
                253,
                "Over tolerance",
                ha="center",
                va="center",
                weight="bold",
                fontsize=11,
                color=INK,
            )
    label(fig, 247, 550, "Fraction field / 2²³", align="center")


def rounding(fig):
    low, match, high = g.ulp_counts()
    misses = low + high
    panel(
        fig,
        468,
        328,
        "D",
        "Rounding after the repair",
        f"{sum(misses):,} of {sum(match + misses):,} outputs miss by one step.",
    )
    ax = axes(fig, 537, 394, 338, 119)
    y = [2, 1, 0]
    ax.grid(axis="y", visible=False)
    ax.barh(y, low, color=BLUE, height=0.48)
    ax.barh(y, high, left=low, color=RUST, height=0.48)
    for yc, n in zip(y, misses):
        ax.text(n + 1500, yc, f"{n:,}", va="center", weight="bold", fontsize=12)
    ax.set(
        xlim=(0, 62500),
        ylim=(-0.52, 2.52),
        yticks=y,
        yticklabels=["127", "253", "254"],
        ylabel="Exponent",
    )
    ax.set_xticks([0, 20000, 40000, 60000], ["0", "20k", "40k", "60k"])
    label(fig, 538, 380, "■  One step low", 12, BLUE, True)
    label(fig, 695, 380, "■  One step high", 12, RUST, True)
    label(fig, 706, 550, "Positive inputs with a rounding difference", align="center")


def gradients(fig):
    m, ref, std, fixed, _, k = g.gradient_data()
    panel(
        fig,
        16,
        642,
        "E",
        "Cross-entropy loses the gradient",
        f"First sampled zero at margin {m[k]:.2f} on CPU.",
    )
    ax = axes(fig, 67, 695)
    ax.axvspan(m[k], m[-1], color="#fdf0e4", zorder=-3)
    ax.plot(m, std / ref, c=RUST, lw=1.9)
    ax.plot(m, fixed / ref, c=TEAL, lw=2)
    ax.set(
        xlim=(12, 21),
        ylim=(-0.12, 2.13),
        xticks=[12, 14, 16, 18, 20],
        yticks=[0, 1, 2],
        xlabel="Logit margin",
        ylabel="Gradient / reference",
    )
    ax.text(18.8, 1.22, "log1p rewrite", ha="center", color=TEAL, weight="bold")
    ax.text(18.8, 0.21, "Cross-entropy", ha="center", color=RUST, weight="bold")


def dot(fig):
    powers, orders, mat = g.dot_data()
    panel(
        fig,
        468,
        642,
        "F",
        "Order changes the FP32 sum",
        "Permuting 2ᵖ, −2ᵖ, 1, 1. The exact sum is 2.",
    )
    ax = axes(fig, 527, 695, 354)
    ax.grid(axis="x", visible=False)
    base = np.zeros(len(powers))
    for v, c in [(2, TEAL), (1, AMBER), (0, RED)]:
        counts = (mat == v).sum(axis=0)
        ax.bar(powers, counts, bottom=base, color=c, width=0.87)
        base += counts
    assert np.all(base == len(orders))
    ax.set(
        xlim=(18.4, 29.6),
        ylim=(0, 12),
        yticks=[0, 4, 8, 12],
        xticks=powers,
        ylabel="Permutations",
        xlabel="Exponent p",
    )
    ax.text(
        21,
        6,
        "Sum = 2",
        color="white",
        weight="bold",
        ha="center",
        bbox=dict(fc=TEAL, ec="none", pad=2),
    )
    ax.text(
        24, 8, "1", color=INK, weight="bold", ha="center", bbox=dict(fc=AMBER, ec="none", pad=1)
    )
    ax.text(
        27,
        8,
        "Sum = 0",
        color="white",
        weight="bold",
        ha="center",
        bbox=dict(fc=RED, ec="none", pad=1),
    )


def cg(fig):
    rec, true = g.cg_trace(np.float32)
    k = len(rec) - 1
    assert rec[-1] <= 1e-8 < true[-1]
    panel(
        fig,
        16,
        907,
        "G",
        "The solver reports convergence too early",
        f"128 × 128 Poisson grid. At step {k}, the recomputed relative residual is {true[-1] / 1e-8:.0f}× the stopping tolerance.",
    )
    ax = axes(fig, 82, 955, 792, 119)
    ax.set(
        yscale="log",
        xlim=(0, k * 1.18),
        ylim=(1.8e-9, 2),
        yticks=[1, 1e-4, 1e-8],
        xticks=[0, 50, 100, 150, 200, k],
        xlabel="Conjugate gradient iteration",
        ylabel="Rel. residual",
    )
    ax.axhline(1e-8, c=INK, ls="--", lw=1.3, xmax=1 / 1.18)
    ax.axvline(k, c=GRAY, ls=":", lw=1.3)
    for series, c in [(true, RUST), (rec, BLUE)]:
        ax.plot(series, lw=2.1, c=c)
        ax.scatter([k], [series[-1]], s=38, c=c, ec="white", zorder=5)
        ax.text(k + 4, series[-1], f"{series[-1]:.2e}", va="center", color=c, weight="bold")
    ax.text(6, 3e-8, "Tolerance", fontsize=12, weight="bold")
    ax.annotate(
        "Recomputed in FP64",
        (210, true[210]),
        xytext=(165, 0.006),
        color=RUST,
        weight="bold",
        arrowprops=dict(arrowstyle="-", color=RUST),
    )
    ax.annotate(
        "Recursive FP32 residual",
        (k - 5, rec[-6]),
        xytext=(90, 6e-7),
        color=BLUE,
        weight="bold",
        arrowprops=dict(arrowstyle="-", color=BLUE),
    )


def main():
    plt.rcParams.update(
        {"axes.labelsize": 12.5, "svg.hashsalt": "Z3-hardware", "svg.fonttype": "path"}
    )
    fig = plt.figure(figsize=(W / 72, H / 72), facecolor="white")
    band(fig, 0, "Vortex GPU  /  FP32 reciprocal", "DSP_SEED   ·   Original and repaired RTL")
    ks, sweep, old, new, k = rtl.run()
    outputs(fig, sweep, old, new)
    tolerance(fig, ks, old, new, k)
    fields(fig)
    rounding(fig)
    band(fig, 576, "Software experiments", "PyTorch CPU   ·   NumPy   ·   Independent of Vortex")
    gradients(fig)
    dot(fig)
    cg(fig)
    g.OUT.mkdir(exist_ok=True)
    for ext, meta in [("png", {}), ("pdf", {"CreationDate": None})]:
        fig.savefig(g.OUT / f"overview.{ext}", dpi=192, metadata=meta)
    plt.close(fig)


if __name__ == "__main__":
    main()

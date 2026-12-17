"""Plot the recorded RNE outputs. Nonfinite values use separate labelled rows."""

import json
from pathlib import Path
import struct

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

from check import INF, ROOT, read_rows, summary

INK, GRAY, GRID = "#18293D", "#475B70", "#DDE5EC"
OLD, FIX, SAME = "#B74616", "#007D73", "#57718C"
OUT = Path(__file__).resolve().parent / "figures"
plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 12,
        "text.color": INK,
        "axes.labelcolor": INK,
        "xtick.color": GRAY,
        "ytick.color": GRAY,
        "axes.edgecolor": "#B2C2CE",
        "pdf.fonttype": 42,
    }
)


def fp(x):
    return struct.unpack(">f", x.to_bytes(4, "big"))[0]


def panel(ax, rows, small):
    scale = 2 ** (-128 if small else 126)
    # Scale finite values by 2^-127 on the left and 2^126 on the right.
    max_y = 2 if small else 1
    xmax = 4
    xmin = 0.5 if small else 1
    ax.set(xlim=(xmin, xmax), ylim=(-0.045 * max_y, 1.38 * max_y))
    ax.set_xticks(([0.5] if small else []) + [1, 1.5, 2, 2.5, 3, 3.5, 4])
    ticks = [max_y * i / 4 for i in range(5)]
    ax.set_yticks(
        ticks + [1.16 * max_y, 1.31 * max_y],
        [f"{y:g}" for y in ticks] + (["+∞", ""] if small else ["NaN", "+∞"]),
    )
    ax.tick_params(length=0, pad=6, labelsize=11.5)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(color=GRID, linewidth=0.8)
    ax.axhspan(1.08 * max_y, 1.38 * max_y, color="#F0F4F7", zorder=1)
    ax.axvspan(1, 2 if small else 4, color="#FFF1E7", alpha=0.5, zorder=0)
    ax.axvline(2, color="#A8B6C5", lw=1, ls="--")
    if small:
        ax.axvline(1, color="#A8B6C5", lw=1, ls="--")
    ax.set_xlabel(r"Input $x\,/\,2^{-128}$" if small else r"Input $x\,/\,2^{126}$", labelpad=7)
    ax.set_ylabel(
        r"Estimate $y\,/\,2^{127}$" if small else r"Estimate $y\,/\,2^{-126}$", labelpad=6
    )

    def height(bits):
        if bits == INF:
            return max_y * (1.16 if small else 1.31)
        if bits > INF:
            return max_y * 1.16
        return fp(bits) * scale * (2 if small else 1)

    curves = {SAME: [], FIX: [], OLD: []}
    for r in rows:
        if (r["first"] < 0x800000) != small or not r["first"]:
            continue
        lo = max(xmin, fp(r["first"]) / scale)
        hi = 4 if r["last"] == 0x7F7FFFFF else fp(r["last"] + 1) / scale
        if hi <= lo:
            continue
        pair = (
            [(SAME, "original")]
            if r["original"] == r["repaired"]
            else [(OLD, "original"), (FIX, "repaired")]
        )
        for color, key in pair:
            curves[color].append((lo, hi, height(r[key])))

    for color, segments in curves.items():
        xs, ys = [], []
        for lo, hi, y in segments:
            if xs and (lo != xs[-1] or (y != ys[-1] and max(y, ys[-1]) > max_y)):
                xs.append(float("nan"))
                ys.append(float("nan"))
            xs.extend([lo, hi])
            ys.extend([y, y])
        ax.plot(xs, ys, color=color, lw=2.7, solid_capstyle="butt", zorder=4)
    if small:
        ax.text(1.5, 2.51, "Early overflow", color=OLD, fontsize=11.5, ha="center", weight="bold")
        ax.text(2.14, 1.58, "Finite result required\nNo overflow flag", color=FIX, fontsize=12)
        ax.annotate(
            "",
            xy=(1.45, 1.38),
            xytext=(2.1, 1.65),
            arrowprops={"arrowstyle": "->", "color": FIX, "lw": 1.2},
        )
    else:
        ax.text(2.55, 1.204, "8,323,072 NaNs", color=OLD, fontsize=11.5, weight="bold", ha="center")
        ax.scatter([4 - 1 / 128], [1.31], color=OLD, s=22, zorder=5, clip_on=False)
        ax.annotate(
            "65,536 infinities",
            xy=(3.99, 1.31),
            xytext=(3.7, 1.325),
            va="center",
            ha="right",
            fontsize=11,
            color=OLD,
            arrowprops={"arrowstyle": "->", "color": OLD},
        )
        probe = next(r for r in rows if r["first"] <= 0x7F765432 <= r["last"])
        x, y = fp(0x7F765432) / scale, height(probe["repaired"])
        ax.scatter([x], [y], color=FIX, edgecolor="white", s=62, zorder=6)
        ax.annotate(
            "ISA example\n0x7f765432",
            xy=(x, y),
            xytext=(3.5, 0.59),
            ha="center",
            color=FIX,
            fontsize=12,
            arrowprops={"arrowstyle": "->", "color": FIX, "lw": 1.2},
        )


def render():
    stats = summary()
    assert stats == json.loads((ROOT / "summary.json").read_text())
    rows = [row for row in read_rows("ranges.csv") if row["op"] == "vfrec7"]
    fig = plt.figure(figsize=(12.6, 6.9), facecolor="white")
    fig.text(
        0.035,
        0.93,
        "OpenGPU   /   Two errors in the FP32 reciprocal estimate",
        size=21,
        weight="bold",
    )
    lines = [Line2D([], [], color=c, lw=3) for c in [OLD, FIX, SAME]]
    fig.legend(
        lines,
        ["Original RTL", "Patched RTL = RISC-V estimate", "All three agree"],
        loc="center left",
        bbox_to_anchor=(0.025, 0.866),
        frameon=False,
        ncol=3,
        columnspacing=2.2,
    )
    for x, letter, title, sub, small in [
        (
            0.035,
            "A",
            "Small inputs overflow too soon",
            "2,097,152 result and flag mismatches",
            True,
        ),
        (0.537, "B", "Large inputs need subnormal outputs", "16,777,216 result mismatches", False),
    ]:
        fig.text(x, 0.77, letter + "   " + title, size=14.5, weight="bold")
        fig.text(x, 0.717, sub, color=GRAY, size=12.3)
        panel(fig.add_axes([x + 0.055, 0.201, 0.376, 0.465]), rows, small)
    fig.add_artist(
        Line2D([0.505, 0.505], [0.147, 0.806], color=GRID, lw=1, transform=fig.transFigure)
    )
    fig.text(
        0.035,
        0.047,
        "vfrec7.v   ·   RNE   ·   Nonnegative FP32 inputs   ·   Peach shading marks inputs where the original RTL differs from the ISA.",
        color=GRAY,
        size=11.6,
    )
    OUT.mkdir(exist_ok=True)
    fig.savefig(OUT / "vfrec7.png", dpi=180)
    fig.savefig(OUT / "vfrec7.pdf", metadata={"CreationDate": None, "ModDate": None})


if __name__ == "__main__":
    render()

"""Render the two RTL comparisons from the recorded traces."""

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

from alignment import RESULTS, bits, check_nyuzi, check_sweep

INK, GRAY = "#18293D", "#475B70"
TEAL, BLUE, ORANGE = "#007E75", "#4977AE", "#C45B20"
GOLD, ROSE = "#EDB126", "#89234E"
OUT = Path(__file__).resolve().parent / "figures"
plt.rcParams.update({"font.family": "DejaVu Sans", "pdf.fonttype": 42, "text.color": INK})


def label(x, y, text, size=13, color=INK, bold=False, ha="left"):
    fig.text(
        x,
        y,
        text,
        fontsize=size,
        color=color,
        ha=ha,
        va="center",
        weight="bold" if bold else "normal",
    )


def grid(top, names, totals, heading, colors):
    left, width, height = 0.208, 0.622, 0.057
    dx = width / len(colors[0])
    label(0.911, top + 0.022, heading, 11.5, GRAY, True, "center")
    for i, row in enumerate(colors):
        bottom = top - (i + 1) * height
        mid = bottom + height / 2
        label(left - 0.014, mid, names[i], 12.5, INK, True, "right")
        label(0.911, mid, totals[i], 13, INK, True, "center")
        for j, (color, text) in enumerate(row):
            fig.add_artist(
                Rectangle(
                    (left + j * dx, bottom),
                    dx,
                    height,
                    transform=fig.transFigure,
                    facecolor=color,
                    edgecolor="white",
                    lw=0.8,
                )
            )
            if text:
                label(left + (j + 0.5) * dx, mid, text, 13, "white", True, "center")
    return lambda j: left + (j + 0.5) * dx


def dot_panel():
    label(0.037, 0.942, "A    Which input orders preserve the sum of 2?", 19, bold=True)
    label(
        0.039,
        0.879,
        r"Each cell counts the orders that return 2 out of the 12 permutations of $(2^p,\,1,\,1,\,-2^p)$.",
        13,
        GRAY,
    )
    with (RESULTS / "permutations.csv").open() as f:
        data = list(csv.DictReader(f))
    colors, totals = [], []
    for key in ("ventus", "vortex", "vortex29"):
        counts = [sum(r[key] == bits(2) for r in data if int(r["p"]) == p) for p in range(19, 30)]
        colors.append([({12: TEAL, 4: BLUE, 0: ORANGE}[n], str(n)) for n in counts])
        totals.append(f"{sum(counts)} / {len(data)}")
    pos = grid(
        0.784,
        ["Ventus FP32", "Vortex · 24 bits", "Vortex · 29 bits"],
        totals,
        "Exact results",
        colors,
    )
    label(0.194, 0.806, "Exponent p", 11.5, GRAY, True, "right")
    for j in range(11):
        label(pos(j), 0.806, str(19 + j), 12, GRAY, True, "center")
    label(
        0.039,
        0.568,
        "With TF32 inputs, widening the Vortex alignment window from 24 to 29 bits restores all 60 missing sums.",
        12.3,
        GRAY,
    )


def recip_panel(summary):
    label(0.037, 0.470, "B    Where Nyuzi’s reciprocal estimate diverges", 19, bold=True)
    label(
        0.039,
        0.409,
        "Each cell covers 131,072 positive FP32 inputs. The C emulator returns finite, nonzero values throughout.",
        12.3,
        GRAY,
    )
    with (RESULTS / "nyuzi.csv").open() as f:
        data = list(csv.DictReader(f))

    def classify(r):
        if r["rtl"] == r["emulator"]:
            return TEAL
        y = int(r["rtl"], 16)
        if y == 0:
            return GOLD
        if y == 0x7F800000:
            return ROSE
        return ORANGE if y > 0x7F800000 else BLUE

    rows = [[(classify(r), "") for r in data[i : i + 64]] for i in range(0, 192, 64)]
    totals = [f"{s['bit_matches']:,}" for s in summary.values()]
    pos = grid(0.313, ["252", "253", "254"], totals, "Bit matches", rows)
    label(0.194, 0.337, "Biased exponent", 11.5, GRAY, True, "right")
    for i in (0, 8, 16, 24, 32, 40, 48, 56, 63):
        label(pos(i), 0.337, str(i), 11.3, GRAY, True, "center")
    label(0.52, 0.107, "ROM address (top six fraction bits)", 11.5, GRAY, ha="center")
    for x, color, text in (
        (0.055, TEAL, "Matches emulator"),
        (0.282, BLUE, "Finite mismatch"),
        (0.506, GOLD, "RTL zero"),
        (0.655, ORANGE, "RTL NaN"),
        (0.807, ROSE, "RTL +∞"),
    ):
        fig.add_artist(
            Rectangle((x, 0.035), 0.015, 0.023, transform=fig.transFigure, color=color, lw=0)
        )
        label(x + 0.021, 0.046, text, 12.2)


if __name__ == "__main__":
    check_sweep(RESULTS)
    fig = plt.figure(figsize=(11.7, 7.45), facecolor="white")
    dot_panel()
    fig.add_artist(
        plt.Line2D([0.037, 0.963], [0.524, 0.524], lw=1, color="#CDD9E2", transform=fig.transFigure)
    )
    recip_panel(check_nyuzi(RESULTS))
    OUT.mkdir(exist_ok=True)
    fig.savefig(OUT / "rtl-comparison.png", dpi=180)
    fig.savefig(OUT / "rtl-comparison.pdf", metadata={"CreationDate": None, "ModDate": None})

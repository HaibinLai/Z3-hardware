"""Build the Vortex / Ventus README figure from the two grids and two sweeps."""

import csv
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

from alignment import RESULTS, bits, check_extension, check_sweep, value
from plot import BLUE, GRAY, INK, OUT, TEAL

W, H = 900, 688
RUST, RED, RULE = "#b04418", "#a32e51", "#d2dfe7"
CONFIGS = ("vortex", "ventus", "vortex29")
LABELS = ("Vortex · 24 bits", "Ventus · FP32", "Vortex · 29 bits")


def make_figure():
    stats = json.loads((RESULTS / "summary.json").read_text())
    assert check_sweep(RESULTS) == stats["permutations"]
    assert check_extension(RESULTS) == stats["extended"]
    outputs = {}
    for filename in ("permutations.csv", "extended.csv"):
        with (RESULTS / filename).open() as f:
            for row in csv.DictReader(f):
                outputs[int(row["p"]), row["order"]] = [row[k] for k in CONFIGS]

    fig = plt.figure(figsize=(W / 72, H / 72), facecolor="white")

    def text(x, y, s, size=13, color=INK, bold=False, ha="left"):
        fig.text(
            x / W,
            1 - y / H,
            s,
            fontsize=size,
            color=color,
            ha=ha,
            va="center",
            weight="bold" if bold else "normal",
        )

    def rect(x, y, w, h, color):
        fig.add_artist(
            Rectangle(
                (x / W, 1 - (y + h) / H),
                w / W,
                h / H,
                transform=fig.transFigure,
                fc=color,
                ec="none",
            )
        )

    def heading(x, y, letter, title):
        text(x, y, letter, 16, TEAL, True)
        text(x + 24, y, title, 16, bold=True)

    rect(0, 0, W, 42, INK)
    text(19, 21, "Vortex and Ventus   /   Dot products", 16, "white", True)
    text(880, 21, "RTL simulation    ·    All multipliers = 1, C = 0", 13, "#cee5f3", ha="right")

    heading(19, 70, "A", "Same four numbers, two input orders")
    text(879, 70, "Exact sum = 2", 14, TEAL, True, "right")
    centers = (387, 568, 761)
    text(30, 105, "Input order", 13, GRAY, True)
    for x, label in zip(centers, LABELS):
        text(x, 105, label, 13, GRAY, True, "center")
    for i, order in enumerate(("A11B", "A1B1")):
        y = 139 + i * 42
        rect(20, y - 19, 255, 38, "#f1f5f8")
        terms = {"A": "2²⁵", "B": "−2²⁵", "1": "1"}
        text(30, y, "[  " + ",   ".join(terms[v] for v in order) + "  ]", 14, bold=True)
        for x, v in zip(centers, outputs[25, order]):
            exact = v == bits(2)
            rect(x - 88, y - 19, 176, 38, "#dcf3ed" if exact else "#fbe7e5")
            text(x, y, f"{value(v):g}", 18, TEAL if exact else RED, True, "center")

    rect(20, 221, 860, 1, RULE)
    heading(19, 249, "B", "How many of the 12 orders return 2?")
    text(
        19,
        277,
        "Each column tests all permutations of [ 2ᵖ, 1, 1, −2ᵖ ]. The bit widths refer to the Vortex alignment window.",
        12.7,
        GRAY,
    )
    text(19, 311, "Exponent p", 12.5, GRAY, True)
    for i, label in enumerate(LABELS):
        text(19, 346 + i * 37, label, 13.4, bold=True)
    for j, p in enumerate(range(19, 34)):
        x = 161 + j * 48
        text(x + 23, 311, str(p), 13, GRAY, True, "center")
        column = [v for (exp, _), v in outputs.items() if exp == p]
        assert len(column) == 12
        for i in range(3):
            n = sum(v[i] == bits(2) for v in column)
            y = 346 + i * 37
            rect(x, y - 17, 46, 34, {0: RED, 4: BLUE, 12: TEAL}[n])
            text(x + 23, y, str(n), 14, "white", True, "center")

    rect(20, 460, 860, 1, RULE)
    rect(448, 482, 1, 185, RULE)
    heading(19, 494, "C", "Different output bits")
    text(19, 522, "All vectors over {−2²⁴, −1, 0, 1, 2²⁴}", 13, GRAY)
    for i, n in enumerate((4, 8)):
        r = stats[f"dot{n}"]
        pct = r["disagreements"] / r["cases"]
        y = 561 + 64 * i
        text(20, y, f"{n} terms", 13, INK, True)
        rect(95, y - 9, 243, 18, "#e9eff4")
        rect(95, y - 9, 243 * pct, 18, RUST)
        text(349, y, f"{pct:.2%}", 14, RUST, True)
        text(95, y + 24, f"{r['disagreements']:,} of {r['cases']:,} inputs", 12.5, GRAY)

    heading(467, 494, "D", "When the exact sum is zero")
    bins = stats["dot8"]["ventus_when_sum_zero"]
    total = sum(bins.values())
    text(467, 522, f"{total:,} eight-term inputs. Vortex returns 0 for all.", 12.4, GRAY)
    for i, k in enumerate(range(-2, 3)):
        x = 467 + 83 * i
        rect(x, 551, 79, 37, TEAL if k == 0 else RUST)
        text(x + 39.5, 570, str(k).replace("-", "−"), 15, "white", True, "center")
        text(x + 39.5, 608, f"{bins[str(float(k))]:,}", 13, INK, True, "center")
    text(467, 649, f"Ventus returns a nonzero value {total - bins['0.0']:,} times.", 13, RUST, True)
    return fig


if __name__ == "__main__":
    figure = make_figure()
    OUT.mkdir(exist_ok=True)
    figure.savefig(OUT / "alignment.png", dpi=192)
    figure.savefig(OUT / "alignment.pdf", metadata={"CreationDate": None, "ModDate": None})

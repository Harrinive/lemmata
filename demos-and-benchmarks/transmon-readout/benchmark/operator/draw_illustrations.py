"""Draw A-07 and replot C-06 from the saved spectrum. Run with the reference Python environment."""

import sys
from math import exp, factorial
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "reference"
sys.path.insert(0, str(ROOT / "scripts"))
from common import amber, blue, h5py, ink, panel


def draw_coherent():
    mean = 10
    counts = range(26)
    weights = [100 * exp(-mean) * mean**m / factorial(m) for m in counts]
    ax = panel(
        "A coherent field with ten photons on average",
        r"Photon count $m$",
        r"Probability $P(M=m)$ (%)",
    )
    colors = ["#86a9bf" if m < mean else amber if m == mean else blue for m in counts]
    ax.bar(counts, weights, width=0.80, color=colors)
    ax.set(xlim=(-0.65, 25.65), ylim=(0, 15.2), xticks=range(0, 26, 5), yticks=range(0, 15, 2))
    ax.annotate(
        f"Exactly ten photons\n{weights[mean]:.1f}% of the probability",
        xy=(mean, weights[mean] + 0.18),
        xytext=(14, 13),
        va="center",
        color=ink,
        arrowprops={"arrowstyle": "->", "color": amber, "lw": 1.6},
    )
    above = 100 - sum(weights[: mean + 1])
    # The key describes the whole tail rather than any single photon count.
    ax.bar([], [], color=blue, label=rf"$P(M>10)={above:.1f}\%$")
    ax.legend(loc="center right", bbox_to_anchor=(0.99, 0.55), handlelength=1.0, fontsize=13)
    target = ROOT / "illustrations" / "coherent.png"
    target.parent.mkdir(exist_ok=True)
    ax.figure.savefig(target, dpi=190, facecolor="white")


def draw_dressing():
    with h5py.File(ROOT / "runs/06_pull.h5") as h:
        step = h["axes/fock_index"][:]
        dressing = h["results/dressing"][:]
        loss = h["results/loss_of_contrast"][:]
    ax = panel(
        "Dressing grows faster than the loss of separation",
        "Photon addition step $s$",
        "Fraction (%)",
    )
    ax.plot(step, 100 * dressing, "o-", color=blue, markersize=4, label=r"Typical dressing $D(s)$")
    ax.plot(
        step, 100 * loss, "s--", color=amber, markersize=3.5, label="Loss of frequency separation"
    )
    ax.set(xlim=(-0.4, 35.4), ylim=(-1, 25))
    ax.legend(loc="upper left")
    ax.figure.savefig(ROOT / "runs/06_pull.png", dpi=190, facecolor="white")


if __name__ == "__main__":
    draw_coherent()
    draw_dressing()

"""Generate the 1D quartic anharmonic oscillator demo workspace and capture Visual Workbench screenshots.

Builds a clean, domain-neutral general-physics workspace using real `lemmata` APIs
(`H = a^dagger a + 1/2 + lambda x^4` in oscillator units hbar = m = omega = 1),
serves its RPC and file APIs via `create_view_server`, renders the built VS Code
extension webview bundle (`standalone=false`), and captures four dark/light PNG
screenshots into `docs/assets/` with fail-fast runtime and KaTeX leak checks.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import tempfile
import threading
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import h5py
import numpy as np
from lemmata_cli.scaffolder import init_physics_project
from lemmata_cli.view_server import create_view_server
from lemmata_core import (
    ArtifactRef,
    BacktrackEntry,
    CardTemplate,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    ConventionLock,
    EdgeKind,
    EpistemicStatus,
    HealthStatus,
    KnowledgeEdge,
    ParameterSplit,
    RegimeCoverage,
    RunCard,
    RunStatus,
    ToleranceCheck,
    VerificationContract,
    append_backtrack,
    hash_python_file,
    save_conventions,
)
from lemmata_kg import KnowledgeGraphEngine
from lemmata_runs import LemmataRunStore
from lemmata_verify import PhysicsVerificationGate
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import ConsoleMessage, Error, Page, Response, Route, sync_playwright
from scipy.linalg import eigh

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT_DIR = REPO_ROOT / "docs" / "assets"
VSCODE_MEDIA_DIR = REPO_ROOT / "vscode-extension" / "media"
VSCODE_WORKBENCH_JS = VSCODE_MEDIA_DIR / "workbench.js"
VSCODE_WORKBENCH_CSS = VSCODE_MEDIA_DIR / "workbench.css"
VIEWPORT_WIDTH = 1440
VIEWPORT_HEIGHT = 860

COUPLINGS: tuple[float, ...] = (0.0, 0.05, 0.1, 0.25, 0.5, 1.0)
FOCK_CUTOFFS: tuple[int, ...] = (10, 20, 40, 80)
CONVERGENCE_LADDER_CUTOFFS: tuple[int, ...] = (8, 10, 12, 16, 20, 24, 30, 36, 40, 48, 56)
CONVERGENCE_TOLERANCE = 1e-8
RUN_HEALTH_TOLERANCE = 1e-5
HDF5_EIGENVALUE_COUNT = 8
HDF5_EIGENSTATE_COUNT = 6

MACOS_CHROME_PATH = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

SOLVER_SOURCE = '''"""Exact Fock-basis eigensolver for the 1D quartic anharmonic oscillator."""
# ASSERT_CONVENTION(hbar == 1)
# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))

from __future__ import annotations

import numpy as np
from scipy.linalg import eigh


def build_hamiltonian(coupling: float, fock_cutoff: int) -> np.ndarray:
    """Build H = a^dagger a + 1/2 + lambda x^4 via exact Galerkin projection onto N Fock states."""
    ext_dim = fock_cutoff + 2
    off_diag = np.sqrt(np.arange(1, ext_dim, dtype=np.float64) / 2.0)
    x_op = np.diag(off_diag, 1) + np.diag(off_diag, -1)
    x2 = x_op @ x_op
    x4 = (x2 @ x2)[:fock_cutoff, :fock_cutoff]
    h0 = np.diag(np.arange(fock_cutoff, dtype=np.float64) + 0.5)
    return h0 + coupling * x4


def solve_spectrum(coupling: float, fock_cutoff: int) -> tuple[np.ndarray, np.ndarray]:
    """Return sorted eigenvalues and orthonormal Fock-basis eigenstates."""
    hamiltonian = build_hamiltonian(coupling, fock_cutoff)
    evals, evecs = eigh(hamiltonian)
    return np.asarray(evals, dtype=np.float64), np.asarray(evecs, dtype=np.float64)
'''

VISIBLE_TEXT_AUDIT_JS = r"""
() => {
  function isSkipped(node) {
    let el = node.parentElement;
    while (el) {
      const tag = el.tagName ? el.tagName.toUpperCase() : '';
      if (
        tag === 'SCRIPT' ||
        tag === 'STYLE' ||
        tag === 'NOSCRIPT' ||
        tag === 'ANNOTATION' ||
        tag === 'TEMPLATE'
      ) {
        return true;
      }
      if (el.classList && (el.classList.contains('katex-mathml') || el.classList.contains('sr-only'))) {
        return true;
      }
      const st = window.getComputedStyle(el);
      if (st.display === 'none' || st.visibility === 'hidden') return true;
      el = el.parentElement;
    }
    return false;
  }

  const visibleTexts = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let cur;
  while ((cur = walker.nextNode())) {
    const val = (cur.nodeValue || '').trim();
    if (!val || isSkipped(cur)) continue;
    visibleTexts.push(val);
  }

  const images = Array.from(document.querySelectorAll('img'))
    .filter((img) => {
      const st = window.getComputedStyle(img);
      return st.display !== 'none' && st.visibility !== 'hidden';
    })
    .map((img) => ({
      src: img.getAttribute('src') || '',
      complete: Boolean(img.complete),
      naturalWidth: img.naturalWidth || 0,
      naturalHeight: img.naturalHeight || 0,
    }));

  const cards = Array.from(document.querySelectorAll('.wb-claim-card'))
    .map((el) => {
      const r = el.getBoundingClientRect();
      return { id: el.getAttribute('data-claim-id') || '', x1: r.left, y1: r.top, x2: r.right, y2: r.bottom };
    })
    .filter((c) => c.x2 - c.x1 > 0 && c.y2 - c.y1 > 0);
  const cardOverlaps = [];
  for (let i = 0; i < cards.length; i++) {
    for (let j = i + 1; j < cards.length; j++) {
      const ox = Math.min(cards[i].x2, cards[j].x2) - Math.max(cards[i].x1, cards[j].x1);
      const oy = Math.min(cards[i].y2, cards[j].y2) - Math.max(cards[i].y1, cards[j].y1);
      if (ox > 3 && oy > 3) {
        cardOverlaps.push({ a: cards[i].id, b: cards[j].id, ox: Math.round(ox), oy: Math.round(oy) });
      }
    }
  }

  const heatmapCells = document.querySelectorAll(
    '[data-heatmap-cell], .wb-heatmap-table td'
  ).length;

  return {
    theme: document.documentElement.getAttribute('data-theme') || '',
    visibleTexts,
    mathCount: document.querySelectorAll('.katex, math, [data-math-rendered="true"]').length,
    navTabsCount: document.querySelectorAll('.wb-nav-tabs').length,
    unseenChangeBadges: document.querySelectorAll('.wb-changes-badge, .wb-unread-dot').length,
    images,
    inspectorVisible: Boolean(document.querySelector('[data-testid="claim-inspector"]')),
    zoomTier: (document.querySelector('[data-zoom-tier]') || {}).getAttribute?.('data-zoom-tier') || '',
    viewportWidth: document.documentElement.clientWidth,
    scrollWidth: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth),
    cardCount: cards.length,
    cardOverlaps,
    heatmapCells,
  };
}
"""


@dataclass(frozen=True)
class OscillatorPoint:
    """Computed spectral observables and error metrics at one `(coupling, fock_cutoff)` grid point."""

    coupling: float
    fock_cutoff: int
    e0: float
    gap_01: float
    e0_pert1: float
    truncation_err: float
    pert_rel_err: float


@dataclass(frozen=True)
class ScreenshotSpec:
    """Declarative specification for one Visual Workbench documentation screenshot."""

    filename: str
    tab: Literal["knowledge", "compute"]
    theme: Literal["dark", "light"]
    select_claim_id: str | None = None
    zoom_tier: Literal["macro", "meso", "micro"] | None = None
    subview: Literal["heatmap", "stepper"] | None = None
    viewport_height: int = VIEWPORT_HEIGHT


@dataclass(frozen=True)
class CaptureResult:
    """Summary of one verified captured screenshot."""

    path: Path
    size_bytes: int
    theme: str
    math_nodes: int
    loaded_images: int
    zoom_tier: str
    card_count: int
    heatmap_cells: int
    nav_tabs: int


SCREENSHOT_SPECS: tuple[ScreenshotSpec, ...] = (
    ScreenshotSpec(
        filename="knowledge-map-dark.png",
        tab="knowledge",
        theme="dark",
        select_claim_id="C-04",
        zoom_tier="meso",
    ),
    ScreenshotSpec(
        filename="knowledge-map-light.png",
        tab="knowledge",
        theme="light",
        select_claim_id="C-04",
        zoom_tier="meso",
    ),
    ScreenshotSpec(
        filename="compute-matrix-dark.png",
        tab="compute",
        theme="dark",
        subview="heatmap",
        viewport_height=560,
    ),
    ScreenshotSpec(
        filename="compute-matrix-light.png",
        tab="compute",
        theme="light",
        subview="heatmap",
        viewport_height=560,
    ),
)


def build_anharmonic_hamiltonian(coupling: float, fock_cutoff: int) -> np.ndarray:
    """Construct exact Fock-space projection of H = a^dagger a + 1/2 + lambda x^4."""
    ext_dim = fock_cutoff + 2
    off_diag = np.sqrt(np.arange(1, ext_dim, dtype=np.float64) / 2.0)
    x_op = np.diag(off_diag, 1) + np.diag(off_diag, -1)
    x2 = x_op @ x_op
    x4 = (x2 @ x2)[:fock_cutoff, :fock_cutoff]
    h0 = np.diag(np.arange(fock_cutoff, dtype=np.float64) + 0.5)
    return np.asarray(h0 + coupling * x4, dtype=np.float64)


def diagonalize_anharmonic(coupling: float, fock_cutoff: int) -> tuple[np.ndarray, np.ndarray]:
    """Diagonalize the 1D quartic anharmonic oscillator Hamiltonian via `scipy.linalg.eigh`."""
    evals, evecs = eigh(build_anharmonic_hamiltonian(coupling, fock_cutoff))
    return np.asarray(evals, dtype=np.float64), np.asarray(evecs, dtype=np.float64)


def solve_anharmonic_grid(
    couplings: Sequence[float] = COUPLINGS,
    fock_cutoffs: Sequence[int] = FOCK_CUTOFFS,
) -> list[OscillatorPoint]:
    """Solve the 2D `(coupling, fock_cutoff)` grid and compute perturbative and truncation errors."""
    ref_cutoff = max(fock_cutoffs)
    ref_e0: dict[float, float] = {}
    for lam in couplings:
        ref_evals, _ = diagonalize_anharmonic(float(lam), ref_cutoff)
        ref_e0[float(lam)] = float(ref_evals[0])

    points: list[OscillatorPoint] = []
    for lam in couplings:
        lam_f = float(lam)
        e0_pert1 = 0.5 + 0.75 * lam_f
        for n_cut in fock_cutoffs:
            evals, _ = diagonalize_anharmonic(lam_f, int(n_cut))
            e0 = float(evals[0])
            gap_01 = float(evals[1] - evals[0])
            trunc_err = abs(e0 - ref_e0[lam_f])
            pert_rel = abs(e0_pert1 - e0) / e0
            points.append(
                OscillatorPoint(
                    coupling=lam_f,
                    fock_cutoff=int(n_cut),
                    e0=e0,
                    gap_01=gap_01,
                    e0_pert1=e0_pert1,
                    truncation_err=trunc_err,
                    pert_rel_err=pert_rel,
                )
            )
    return points


def _write_hdf5_dataset(
    h5_path: Path,
    couplings: Sequence[float],
    fock_cutoffs: Sequence[int],
    conventions_sha: str,
) -> None:
    h5_path.parent.mkdir(parents=True, exist_ok=True)
    ref_cutoff = max(fock_cutoffs)
    eigenvalues = np.zeros((len(couplings), len(fock_cutoffs), HDF5_EIGENVALUE_COUNT), dtype=np.float64)
    ground_states = np.zeros((len(couplings), ref_cutoff), dtype=np.float64)
    eigenstates_ref = np.zeros((len(couplings), ref_cutoff, HDF5_EIGENSTATE_COUNT), dtype=np.float64)

    for i, lam in enumerate(couplings):
        for j, n_cut in enumerate(fock_cutoffs):
            evals, evecs = diagonalize_anharmonic(float(lam), int(n_cut))
            eigenvalues[i, j, :] = evals[:HDF5_EIGENVALUE_COUNT]
            if int(n_cut) == ref_cutoff:
                ground_states[i, :] = evecs[:, 0]
                eigenstates_ref[i, :, :] = evecs[:, :HDF5_EIGENSTATE_COUNT]

    with h5py.File(h5_path, "w") as hf:
        hf.attrs["hamiltonian"] = "H = a^dagger a + 1/2 + lambda x^4"
        hf.attrs["units"] = "dimensionless (hbar = m = omega = 1)"
        hf.attrs["conventions_sha256"] = conventions_sha

        d_lam = hf.create_dataset("couplings", data=np.asarray(couplings, dtype=np.float64))
        d_lam.attrs["symbol"] = "lambda"
        d_cut = hf.create_dataset("fock_cutoffs", data=np.asarray(fock_cutoffs, dtype=np.int64))
        d_cut.attrs["symbol"] = "N_cut"

        d_evals = hf.create_dataset("eigenvalues", data=eigenvalues)
        d_evals.attrs["axes"] = "(coupling, fock_cutoff, level)"
        d_evals.attrs["conventions_sha256"] = conventions_sha

        d_gs = hf.create_dataset("ground_states", data=ground_states)
        d_gs.attrs["basis"] = f"harmonic_fock_N{ref_cutoff}"

        d_vecs = hf.create_dataset("eigenstates_ref", data=eigenstates_ref)
        d_vecs.attrs["axes"] = "(coupling, fock_index, level)"
        d_vecs.attrs["basis"] = f"harmonic_fock_N{ref_cutoff}"


def _render_spectrum_matplotlib(
    out_path: Path,
    sweep_points: Sequence[OscillatorPoint],
) -> bool:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return False

    ref_cutoff = max(p.fock_cutoff for p in sweep_points)
    ref_pts = sorted((p for p in sweep_points if p.fock_cutoff == ref_cutoff), key=lambda p: p.coupling)
    dense_lam = np.linspace(0.0, 1.0, 61)
    dense_e0 = np.empty_like(dense_lam)
    dense_gap = np.empty_like(dense_lam)
    for idx, lam in enumerate(dense_lam):
        evals, _ = diagonalize_anharmonic(float(lam), ref_cutoff)
        dense_e0[idx] = evals[0]
        dense_gap[idx] = evals[1] - evals[0]

    pert_e0 = 0.5 + 0.75 * dense_lam
    pert_gap = 1.0 + 3.0 * dense_lam
    sweep_lam = np.array([p.coupling for p in ref_pts], dtype=np.float64)
    sweep_e0 = np.array([p.e0 for p in ref_pts], dtype=np.float64)
    sweep_gap = np.array([p.gap_01 for p in ref_pts], dtype=np.float64)
    pt_half = next(p for p in ref_pts if math.isclose(p.coupling, 0.5))

    with plt.rc_context(
        {
            "figure.facecolor": "#ffffff",
            "axes.facecolor": "#fcfcfd",
            "axes.edgecolor": "#475569",
            "axes.labelcolor": "#0f172a",
            "xtick.color": "#334155",
            "ytick.color": "#334155",
            "font.size": 10.5,
            "axes.titlesize": 11.5,
            "axes.labelsize": 11,
            "legend.fontsize": 9.5,
        }
    ):
        fig, (ax_e0, ax_gap) = plt.subplots(1, 2, figsize=(9.6, 4.2), dpi=180)

        ax_e0.axvline(0.2, color="#94a3b8", linestyle=":", linewidth=1.2)
        ax_e0.plot(dense_lam, pert_e0, linestyle="--", linewidth=2.0, color="#d97706", label=r"1st-order pert. ($\frac{1}{2} + \frac{3}{4}\lambda$)")
        ax_e0.plot(dense_lam, dense_e0, linewidth=2.4, color="#1d4ed8", label=r"Exact ($N_{\mathrm{cut}} = 80$)")
        ax_e0.scatter(sweep_lam, sweep_e0, s=34, color="#1d4ed8", edgecolor="#ffffff", linewidth=0.9, zorder=4)
        ax_e0.annotate(
            f"+{pt_half.pert_rel_err * 100:.1f}% error\nat $\\lambda = 0.5$",
            xy=(0.5, pt_half.e0_pert1),
            xytext=(0.56, 0.53),
            fontsize=8.6,
            color="#92400e",
            arrowprops={"arrowstyle": "->", "color": "#d97706", "lw": 1.2},
            bbox={"boxstyle": "round,pad=0.28", "facecolor": "#fffbeb", "edgecolor": "#fcd34d", "lw": 0.9},
        )
        ax_e0.set_title(r"Ground-State Energy $E_0(\lambda)$", fontweight="bold", pad=8)
        ax_e0.set_xlabel(r"Quartic coupling $\lambda$")
        ax_e0.set_ylabel(r"$E_0$")
        ax_e0.set_xlim(-0.02, 1.03)
        ax_e0.set_ylim(0.45, 1.32)
        ax_e0.grid(True, linestyle="--", alpha=0.35, color="#94a3b8")
        ax_e0.legend(loc="upper left", frameon=True, facecolor="#ffffff", framealpha=0.95)

        ax_gap.axvline(0.2, color="#94a3b8", linestyle=":", linewidth=1.2)
        ax_gap.plot(dense_lam, pert_gap, linestyle="--", linewidth=2.0, color="#d97706", label=r"1st-order pert. ($1 + 3\lambda$)")
        ax_gap.plot(dense_lam, dense_gap, linewidth=2.4, color="#0f766e", label=r"Exact ($N_{\mathrm{cut}} = 80$)")
        ax_gap.scatter(sweep_lam, sweep_gap, s=34, color="#0f766e", edgecolor="#ffffff", linewidth=0.9, zorder=4)
        gap_at_02 = float(diagonalize_anharmonic(0.2, ref_cutoff)[0][1] - diagonalize_anharmonic(0.2, ref_cutoff)[0][0])
        ax_gap.annotate(
            r"Sublinear onset ($\lambda \approx 0.2$)",
            xy=(0.2, gap_at_02),
            xytext=(0.38, 1.08),
            fontsize=8.6,
            color="#334155",
            arrowprops={"arrowstyle": "->", "color": "#64748b", "lw": 1.1},
            bbox={"boxstyle": "round,pad=0.26", "facecolor": "#f8fafc", "edgecolor": "#cbd5e1", "lw": 0.9},
        )
        ax_gap.set_title(r"Fundamental Spectral Gap $\Delta E_{01}(\lambda)$", fontweight="bold", pad=8)
        ax_gap.set_xlabel(r"Quartic coupling $\lambda$")
        ax_gap.set_ylabel(r"$\Delta E_{01} = E_1 - E_0$")
        ax_gap.set_xlim(-0.02, 1.03)
        ax_gap.set_ylim(0.85, 4.18)
        ax_gap.grid(True, linestyle="--", alpha=0.35, color="#94a3b8")
        ax_gap.legend(loc="upper left", frameon=True, facecolor="#ffffff", framealpha=0.95)

        fig.suptitle(
            r"1D Quartic Anharmonic Oscillator ($H = \hat{a}^\dagger \hat{a} + \frac{1}{2} + \lambda \hat{x}^4$)",
            fontsize=12.2,
            fontweight="bold",
            color="#0f172a",
            y=0.98,
        )
        fig.tight_layout(rect=(0.0, 0.0, 1.0, 0.93))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out_path, dpi=180)
        plt.close(fig)
    return out_path.is_file()


def _render_convergence_matplotlib(out_path: Path) -> bool:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return False

    ref_cutoff = max(FOCK_CUTOFFS)
    series_specs: tuple[tuple[float, str, str], ...] = (
        (0.1, "#0284c7", "o"),
        (0.25, "#0f766e", "s"),
        (0.5, "#d97706", "^"),
        (1.0, "#dc2626", "D"),
    )

    with plt.rc_context(
        {
            "figure.facecolor": "#ffffff",
            "axes.facecolor": "#fcfcfd",
            "axes.edgecolor": "#475569",
            "axes.labelcolor": "#0f172a",
            "xtick.color": "#334155",
            "ytick.color": "#334155",
            "font.size": 10.5,
            "axes.titlesize": 11.5,
            "axes.labelsize": 11,
            "legend.fontsize": 9.3,
        }
    ):
        fig, ax = plt.subplots(figsize=(6.2, 4.6), dpi=180)
        for lam, color, marker in series_specs:
            ref_e0 = float(diagonalize_anharmonic(lam, ref_cutoff)[0][0])
            xs: list[int] = []
            ys: list[float] = []
            for n_cut in CONVERGENCE_LADDER_CUTOFFS:
                err = abs(float(diagonalize_anharmonic(lam, n_cut)[0][0]) - ref_e0)
                if err >= 1e-15:
                    xs.append(n_cut)
                    ys.append(err)
            ax.semilogy(xs, ys, color=color, marker=marker, markersize=5.2, linewidth=2.0, label=rf"$\lambda = {lam:g}$")

        ax.axhline(CONVERGENCE_TOLERANCE, color="#15803d", linestyle="--", linewidth=1.4, label=r"Tolerance $10^{-8}$")
        ax.axvline(40, color="#64748b", linestyle=":", linewidth=1.3)
        ax.text(41.2, 1.8e-4, r"$N_{\mathrm{cut}} = 40$" + "\n" + r"$< 3.3 \times 10^{-9}$", fontsize=8.8, color="#334155")

        ax.set_title(r"Fock-Basis Ground-State Convergence vs $N_{\mathrm{cut}}$", fontweight="bold", pad=10)
        ax.set_xlabel(r"Fock-space cutoff $N_{\mathrm{cut}}$")
        ax.set_ylabel(r"$|E_0(N_{\mathrm{cut}}) - E_0(80)|$")
        ax.set_xlim(6, 58)
        ax.set_ylim(1e-15, 1e-2)
        ax.grid(True, which="major", linestyle="--", alpha=0.35, color="#94a3b8")
        ax.grid(True, which="minor", linestyle=":", alpha=0.18, color="#cbd5e1")
        ax.legend(loc="lower left", frameon=True, facecolor="#ffffff", framealpha=0.95)

        fig.tight_layout()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out_path, dpi=180)
        plt.close(fig)
    return out_path.is_file()


def _render_spectrum_pil(out_path: Path, sweep_points: Sequence[OscillatorPoint]) -> None:
    width, height = 1440, 640
    img = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    font_title = ImageFont.load_default(size=24)
    font_label = ImageFont.load_default(size=18)
    font_tick = ImageFont.load_default(size=15)

    ref_cutoff = max(p.fock_cutoff for p in sweep_points)
    ref_pts = sorted((p for p in sweep_points if p.fock_cutoff == ref_cutoff), key=lambda p: p.coupling)
    draw.text((280, 18), "1D Quartic Anharmonic Oscillator Spectrum (Exact vs 1st-Order Perturbation)", fill=(15, 23, 42), font=font_title)

    panels = [
        (
            "Ground-State Energy E0(lambda)",
            "E0",
            (95, 85, 680, 540),
            (0.45, 1.32),
            [(p.coupling, p.e0) for p in ref_pts],
            [(p.coupling, p.e0_pert1) for p in ref_pts],
            (29, 78, 216),
        ),
        (
            "Fundamental Spectral Gap dE01(lambda)",
            "dE01",
            (795, 85, 1380, 540),
            (0.85, 4.18),
            [(p.coupling, p.gap_01) for p in ref_pts],
            [(p.coupling, 1.0 + 3.0 * p.coupling) for p in ref_pts],
            (15, 118, 110),
        ),
    ]
    for title, ylabel, (x0, y0, x1, y1), (ylo, yhi), exact_xy, pert_xy, exact_rgb in panels:
        draw.rectangle([x0, y0, x1, y1], fill=(252, 252, 253), outline=(71, 85, 105), width=2)
        draw.text((x0 + 110, y0 - 30), title, fill=(15, 23, 42), font=font_label)
        draw.text((x0 - 65, (y0 + y1) // 2 - 10), ylabel, fill=(51, 65, 85), font=font_label)
        draw.text(((x0 + x1) // 2 - 45, y1 + 36), "lambda", fill=(51, 65, 85), font=font_label)

        def _px(xv: float, yv: float, bx0: int = x0, bx1: int = x1, by0: int = y0, by1: int = y1, lo: float = ylo, hi: float = yhi) -> tuple[float, float]:
            px = bx0 + xv * (bx1 - bx0)
            py = by1 - (yv - lo) / (hi - lo) * (by1 - by0)
            return (px, py)

        pert_pts = [_px(xv, yv) for xv, yv in pert_xy]
        exact_pts = [_px(xv, yv) for xv, yv in exact_xy]
        draw.line(pert_pts, fill=(217, 119, 6), width=3)
        draw.line(exact_pts, fill=exact_rgb, width=4)
        for px, py in exact_pts:
            draw.ellipse([px - 5, py - 5, px + 5, py + 5], fill=exact_rgb, outline=(255, 255, 255), width=2)
        for step in range(5):
            frac = step / 4.0
            tx = int(x0 + frac * (x1 - x0))
            draw.text((tx - 14, y1 + 10), f"{frac:.2f}", fill=(51, 65, 85), font=font_tick)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG", dpi=(180, 180))


def _render_convergence_pil(out_path: Path) -> None:
    width, height = 1080, 800
    img = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    font_title = ImageFont.load_default(size=24)
    font_label = ImageFont.load_default(size=18)
    font_tick = ImageFont.load_default(size=15)

    x0, y0, x1, y1 = 120, 90, 1010, 690
    draw.rectangle([x0, y0, x1, y1], fill=(252, 252, 253), outline=(71, 85, 105), width=2)
    draw.text((220, 26), "Fock-Basis Ground-State Convergence |E0(N) - E0(80)|", fill=(15, 23, 42), font=font_title)
    draw.text(((x0 + x1) // 2 - 90, y1 + 48), "Fock cutoff N_cut", fill=(51, 65, 85), font=font_label)
    draw.text((18, (y0 + y1) // 2 - 12), "log10 err", fill=(51, 65, 85), font=font_label)

    ref_cutoff = max(FOCK_CUTOFFS)
    ylo, yhi = -15.0, -2.0
    tol_y = y1 - (-8.0 - ylo) / (yhi - ylo) * (y1 - y0)
    draw.line([(x0, tol_y), (x1, tol_y)], fill=(21, 128, 61), width=2)

    palette: tuple[tuple[float, tuple[int, int, int]], ...] = (
        (0.1, (2, 132, 199)),
        (0.25, (15, 118, 110)),
        (0.5, (217, 119, 6)),
        (1.0, (220, 38, 38)),
    )
    for lam, rgb in palette:
        ref_e0 = float(diagonalize_anharmonic(lam, ref_cutoff)[0][0])
        pts: list[tuple[float, float]] = []
        for n_cut in CONVERGENCE_LADDER_CUTOFFS:
            err = abs(float(diagonalize_anharmonic(lam, n_cut)[0][0]) - ref_e0)
            if err < 1e-15:
                continue
            px = x0 + (n_cut - 6.0) / 52.0 * (x1 - x0)
            py = y1 - (math.log10(err) - ylo) / (yhi - ylo) * (y1 - y0)
            pts.append((px, py))
        if len(pts) >= 2:
            draw.line(pts, fill=rgb, width=3)
        for px, py in pts:
            draw.ellipse([px - 4, py - 4, px + 4, py + 4], fill=rgb)

    for n_tick in (10, 20, 30, 40, 50):
        tx = int(x0 + (n_tick - 6.0) / 52.0 * (x1 - x0))
        draw.text((tx - 12, y1 + 14), str(n_tick), fill=(51, 65, 85), font=font_tick)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG", dpi=(180, 180))


def render_figures(runs_dir: Path, sweep_points: Sequence[OscillatorPoint]) -> tuple[Path, Path]:
    """Generate both anharmonic oscillator figures via matplotlib with PIL fallback."""
    spectrum_path = runs_dir / "anharmonic_spectrum.png"
    convergence_path = runs_dir / "fock_convergence.png"
    if not _render_spectrum_matplotlib(spectrum_path, sweep_points):
        _render_spectrum_pil(spectrum_path, sweep_points)
    if not _render_convergence_matplotlib(convergence_path):
        _render_convergence_pil(convergence_path)
    return spectrum_path, convergence_path


def _find_function_lines(source: str, func_name: str) -> tuple[int, int]:
    lines = source.splitlines()
    start_idx = next(
        idx for idx, line in enumerate(lines, start=1) if line.startswith(f"def {func_name}(")
    )
    end_idx = len(lines)
    for idx in range(start_idx + 1, len(lines) + 1):
        line = lines[idx - 1]
        if line and not line.startswith((" ", "\t")):
            end_idx = idx - 1
            break
    while end_idx > start_idx and not lines[end_idx - 1].strip():
        end_idx -= 1
    return start_idx, end_idx


def build_anharmonic_workspace(target_dir: Path) -> dict[str, Any]:
    """Build the complete 1D quartic anharmonic oscillator example workspace using real lemmata APIs."""
    root = target_dir.expanduser().resolve()
    init_physics_project(
        root,
        name="anharmonic-oscillator",
        domain="general-physics",
        force=True,
        init_git=False,
        sync_env=False,
        lemmata_root=REPO_ROOT,
    )
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    (root / "runs").mkdir(parents=True, exist_ok=True)

    conventions = ConventionLock(
        hbar="1",
        energy_unit="1",
        time_unit="1",
        fourier_sign="exp(-i*omega*t)",
        custom={
            "mass": "1",
            "oscillator_frequency": "1",
            "hamiltonian": "H = a^dagger a + 1/2 + lambda x^4",
        },
        labels={
            "e0": r"$E_0$",
            "gap_01": r"$\Delta E_{01}$",
            "e0_pert1": r"$E_0^{(1)}$",
            "truncation_err": r"$|E_0(N) - E_0(80)|$",
            "pert_rel_err": r"$\delta E_0^{\mathrm{pert}}$",
            "coupling": r"$\lambda$",
            "fock_cutoff": r"$N_{\mathrm{cut}}$",
            "num.fock_cutoff": r"$N_{\mathrm{cut}}$",
            "hbar": r"$\hbar$",
            "omega": r"$\omega$",
        },
    )
    save_conventions(conventions, root / "conventions.yaml")
    conv_sha = conventions.canonical_sha256()

    solver_path = root / "scripts" / "solve_anharmonic.py"
    solver_path.write_text(SOLVER_SOURCE, encoding="utf-8")
    solver_version = hash_python_file(solver_path)
    build_start, build_end = _find_function_lines(SOLVER_SOURCE, "build_hamiltonian")
    solve_start, solve_end = _find_function_lines(SOLVER_SOURCE, "solve_spectrum")

    sweep_points = solve_anharmonic_grid(COUPLINGS, FOCK_CUTOFFS)
    point_by_key = {(p.coupling, p.fock_cutoff): p for p in sweep_points}

    h5_path = root / "runs" / "anharmonic_sweep.h5"
    _write_hdf5_dataset(h5_path, COUPLINGS, FOCK_CUTOFFS, conv_sha)
    spectrum_fig, convergence_fig = render_figures(root / "runs", sweep_points)

    run_store = LemmataRunStore(root)
    observable_labels = {
        "e0": r"$E_0$",
        "gap_01": r"$\Delta E_{01}$",
        "truncation_err": r"$|E_0(N) - E_0(80)|$",
        "pert_rel_err": r"$\delta E_0^{\mathrm{pert}}$",
    }
    parameter_labels = {
        "coupling": r"$\lambda$",
        "fock_cutoff": r"$N_{\mathrm{cut}}$",
        "num.fock_cutoff": r"$N_{\mathrm{cut}}$",
        "hbar": r"$\hbar$",
        "omega": r"$\omega$",
    }

    ref_run_id = ""
    for idx, pt in enumerate(sweep_points, start=1):
        run_id = f"run-anharmonic-{idx:03d}"
        if math.isclose(pt.coupling, 1.0) and pt.fock_cutoff == 80:
            ref_run_id = run_id
        health = HealthStatus.PASS if pt.truncation_err <= RUN_HEALTH_TOLERANCE else HealthStatus.WARN
        card = RunCard(
            run_id=run_id,
            name=f"anharmonic_lam_{pt.coupling:.2f}_ncut_{pt.fock_cutoff}",
            status=RunStatus.SUCCESS,
            scientific_intent=(
                r"Diagonalize $H = \hat{a}^\dagger \hat{a} + \tfrac{1}{2} + \lambda \hat{x}^4$ "
                r"across coupling $\lambda$ and Fock cutoff $N_{\mathrm{cut}}$ to verify basis "
                r"convergence and nonperturbative spectrum bending."
            ),
            claim_ids=["C-03", "C-04", "C-06"],
            logic_hash=solver_version.logic_hash,
            ast_hash=solver_version.ast_hash,
            source_hash=solver_version.source_hash,
            conventions_sha256=conv_sha,
            parameters=ParameterSplit(
                physical={"coupling": pt.coupling, "hbar": 1.0, "omega": 1.0},
                numerical={"fock_cutoff": pt.fock_cutoff},
            ),
            observables={
                "e0": round(pt.e0, 8),
                "gap_01": round(pt.gap_01, 8),
                "truncation_err": pt.truncation_err,
                "pert_rel_err": round(pt.pert_rel_err, 6),
            },
            primary_observable="e0",
            observable_labels=observable_labels,
            parameter_labels=parameter_labels,
            source_files=["scripts/solve_anharmonic.py"],
            health_checks=[
                ToleranceCheck(
                    name="fock_truncation",
                    value=pt.truncation_err,
                    tolerance=RUN_HEALTH_TOLERANCE,
                    status=health,
                    detail=f"|E0({pt.fock_cutoff}) - E0(80)| = {pt.truncation_err:.2e}",
                )
            ],
            overall_health=health,
            coverage=RegimeCoverage(total_points=1, converged_points=1 if health == HealthStatus.PASS else 0),
            figures=["runs/anharmonic_spectrum.png", "runs/fock_convergence.png"],
            hdf5_datasets=[
                "runs/anharmonic_sweep.h5#eigenvalues",
                "runs/anharmonic_sweep.h5#ground_states",
                "runs/anharmonic_sweep.h5#eigenstates_ref",
            ],
            pinned=True,
            tags=[
                r"study:Quartic Oscillator $\lambda \times N_{\mathrm{cut}}$ Sweep",
                "anharmonic-oscillator",
                "2d-sweep",
            ],
            host="local",
            started_at=f"2026-06-01T12:00:{idx:02d}+00:00",
            runtime_seconds=0.12,
        )
        run_store.log_run(card)

    gate = PhysicsVerificationGate(root)
    conv_ladder_lam1 = {n: point_by_key[(1.0, n)].e0 for n in FOCK_CUTOFFS}
    receipt = gate.verify_contract(
        VerificationContract(
            contract_id="anharmonic-fock-convergence",
            title="Quartic Oscillator Fock-Basis Convergence Contract",
            required_invariants=["no_nan_inf", "conventions_match", "hermiticity", "convergence"],
            tolerances={"hermiticity": 1e-12, "convergence": CONVERGENCE_TOLERANCE},
            convergence_axes=["fock_cutoff"],
        ),
        metrics={
            "hamiltonian": build_anharmonic_hamiltonian(1.0, 40),
            "e0_lambda_1": point_by_key[(1.0, 80)].e0,
            "convergence": {"fock_cutoff": conv_ladder_lam1},
        },
        source_files=[solver_path],
        run_id=ref_run_id,
    )
    if not receipt.has_non_vacuous_pass():
        raise RuntimeError(f"Expected passing verification receipt, got: {receipt.model_dump_json()}")

    pt_005 = point_by_key[(0.05, 80)]
    pt_025 = point_by_key[(0.25, 80)]
    pt_050 = point_by_key[(0.5, 80)]
    pt_100 = point_by_key[(1.0, 80)]
    err_40_lam05 = point_by_key[(0.5, 40)].truncation_err
    err_40_lam10 = point_by_key[(1.0, 40)].truncation_err
    max_err_40 = max(point_by_key[(lam, 40)].truncation_err for lam in COUPLINGS)
    pert_err_005_pct = pt_005.pert_rel_err * 100.0
    pert_err_025_pct = pt_025.pert_rel_err * 100.0
    pert_err_050_pct = pt_050.pert_rel_err * 100.0

    append_backtrack(
        root / "knowledge" / "BACKTRACKS.md",
        BacktrackEntry(
            id="BT-001",
            title="First-order perturbation fails above lambda = 0.2",
            regime={"coupling": {"min": 0.2}},
            hypothesis=(
                "Linear Rayleigh-Schrodinger perturbation E0^(1) = 1/2 + 3/4 lambda stays within "
                "5% of exact energies up to lambda = 0.5."
            ),
            reason_ruled_out=(
                f"At lambda = 0.5, E0^(1) = {pt_050.e0_pert1:.4f} overshoots exact "
                f"E0 = {pt_050.e0:.6f} by {pert_err_050_pct:.2f}% "
                f"(and already errs by {pert_err_025_pct:.2f}% at lambda = 0.25)."
            ),
            evidence_refs=["runs/anharmonic_sweep.h5#eigenvalues", "runs/anharmonic_spectrum.png"],
            reconsider_when="Restricting to lambda <= 0.05 or applying Borel-resummed perturbation series.",
        ),
    )

    kg = KnowledgeGraphEngine(root)
    claims: list[ClaimNode] = [
        ClaimNode(
            id="C-01",
            kind=ClaimKind.ASSUMPTION,
            title=r"Dimensionless Quartic Hamiltonian ($H = \hat{a}^\dagger \hat{a} + \tfrac{1}{2} + \lambda \hat{x}^4$)",
            summary=r"In oscillator units ($\hbar = m = \omega = 1$), $H = \hat{a}^\dagger \hat{a} + \tfrac{1}{2} + \lambda \hat{x}^4$ with $\hat{x} = (\hat{a} + \hat{a}^\dagger)/\sqrt{2}$.",
            statement=(
                "We study the 1D quantum anharmonic oscillator in dimensionless units "
                "$\\hbar = m = \\omega = 1$:\n\n"
                "$$H = \\hat{a}^\\dagger \\hat{a} + \\frac{1}{2} + \\lambda \\hat{x}^4, "
                "\\qquad \\hat{x} = \\frac{\\hat{a} + \\hat{a}^\\dagger}{\\sqrt{2}}$$\n\n"
                "Matrix elements of $\\hat{x}^4$ are projected exactly onto the first $N_{\\mathrm{cut}}$ Fock states."
            ),
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.CORE,
            spine_order=1,
            priority_rationale="Fixes the dimensionless quartic Hamiltonian and unit conventions shared across all numerical and analytic claims.",
            regime={"hbar": 1, "omega": 1},
            artifacts=[
                ArtifactRef(file="conventions.yaml", role="canonical", label="Unit & sign conventions"),
                ArtifactRef(
                    file="scripts/solve_anharmonic.py",
                    line_start=build_start,
                    line_end=build_end,
                    role="script",
                    label="Quartic Hamiltonian builder",
                ),
            ],
            tags=["hamiltonian", "conventions"],
            conventions_sha256=conv_sha,
            curated_by="agent",
            cluster="Model & Conventions",
            card_template=CardTemplate.STATEMENT_ONLY,
        ),
        ClaimNode(
            id="C-02",
            kind=ClaimKind.ANALYTIC,
            title=r"First-Order Perturbation Agrees Within $1\%$ for $\lambda \le 0.05$",
            summary=(
                rf"Rayleigh–Schrödinger perturbation $E_0^{{(1)}} = \tfrac{{1}}{{2}} + \tfrac{{3}}{{4}}\lambda$ "
                rf"agrees with exact diagonalization to ${pert_err_005_pct:.2f}\%$ at $\lambda = 0.05$."
            ),
            statement=(
                "Expanding around the harmonic ground state gives the first-order correction:\n\n"
                "$$E_0^{(1)}(\\lambda) = \\frac{1}{2} + \\frac{3}{4}\\lambda$$\n\n"
                f"At $\\lambda = 0.05$, $E_0^{{(1)}} = {pt_005.e0_pert1:.4f}$ matches exact "
                f"$E_0 = {pt_005.e0:.6f}$ within ${pert_err_005_pct:.2f}\\%$ ($< 1\\%$)."
            ),
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.SUPPORTING,
            priority_rationale="Establishes the weak-coupling analytic benchmark against which exact diagonalization is checked.",
            regime={"coupling": [0.0, 0.05]},
            artifacts=[
                ArtifactRef(
                    hdf5_path="runs/anharmonic_sweep.h5#eigenvalues",
                    label="2D sweep eigenvalues",
                )
            ],
            tags=["perturbation", "weak-coupling"],
            conventions_sha256=conv_sha,
            curated_by="agent",
            cluster="Model & Conventions",
            card_template=CardTemplate.STATEMENT_ONLY,
        ),
        ClaimNode(
            id="C-03",
            kind=ClaimKind.NUMERIC,
            title=r"Ground State Converges Below $10^{-8}$ by $N_{\mathrm{cut}} = 40$",
            summary=(
                rf"At $N_{{\mathrm{{cut}}}} = 40$, ground-state truncation error stays below "
                rf"${max_err_40:.2e}$ across $\lambda \le 1.0$, certified by a signed verification receipt."
            ),
            statement=(
                "Comparing $N_{\\mathrm{cut}} = 40$ against the $N_{\\mathrm{cut}} = 80$ reference yields "
                f"$|E_0(40) - E_0(80)| = {err_40_lam05:.2e}$ at $\\lambda = 0.5$ and "
                f"${err_40_lam10:.2e}$ at $\\lambda = 1.0$, confirming $< 10^{{-8}}$ convergence over the full sweep."
            ),
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.CORE,
            spine_order=2,
            priority_rationale="Certifies numerical basis truncation accuracy before interpreting nonperturbative energies.",
            regime={"fock_cutoff": [40, 80], "coupling": [0.0, 1.0]},
            artifacts=[
                ArtifactRef(
                    file="runs/fock_convergence.png",
                    role="figure",
                    label="Fock-basis convergence ladder",
                ),
                ArtifactRef(
                    hdf5_path="runs/anharmonic_sweep.h5#eigenvalues",
                    label="2D sweep eigenvalues",
                ),
                ArtifactRef(
                    file=f".research/receipts/{receipt.receipt_id}.json",
                    role="audit_log",
                    label="Convergence verification receipt",
                ),
                ArtifactRef(run_id=ref_run_id),
            ],
            tags=["convergence", "numerics"],
            conventions_sha256=conv_sha,
            curated_by="agent",
            cluster="Spectrum & Convergence",
            card_template=CardTemplate.FIGURE_SPLIT,
        ),
        ClaimNode(
            id="C-04",
            kind=ClaimKind.NUMERIC,
            title=r"Spectrum Bends Sublinearly Above $\lambda = 0.2$",
            summary=(
                rf"Exact diagonalization gives $E_0 = {pt_050.e0:.4f}$ and $\Delta E_{{01}} = {pt_050.gap_01:.4f}$ "
                rf"at $\lambda = 0.5$, bending strongly below linear perturbation."
            ),
            statement=(
                "Exact diagonalization ($N_{\\mathrm{cut}} = 80$) shows strong sublinear bending of "
                "$E_0(\\lambda)$ and $\\Delta E_{01}(\\lambda)$ above $\\lambda = 0.2$:\n\n"
                f"$$E_0(0.5) = {pt_050.e0:.6f}, \\qquad \\Delta E_{{01}}(0.5) = {pt_050.gap_01:.6f}$$\n\n"
                f"At $\\lambda = 1.0$, $E_0 = {pt_100.e0:.6f}$ and $\\Delta E_{{01}} = {pt_100.gap_01:.6f}$, "
                "far below linear perturbation theory."
            ),
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.CORE,
            spine_order=3,
            priority_rationale="Core benchmark quantifying nonperturbative bending and refuting linear perturbation.",
            regime={"coupling": [0.2, 1.0], "fock_cutoff": 80},
            artifacts=[
                ArtifactRef(
                    file="runs/anharmonic_spectrum.png",
                    role="figure",
                    label="Exact vs perturbative spectrum",
                ),
                ArtifactRef(
                    hdf5_path="runs/anharmonic_sweep.h5#eigenvalues",
                    label="2D sweep eigenvalues",
                ),
                ArtifactRef(
                    file="scripts/solve_anharmonic.py",
                    line_start=solve_start,
                    line_end=solve_end,
                    role="script",
                    label="Exact Fock-basis eigensolver",
                ),
            ],
            tags=["spectrum", "nonperturbative"],
            conventions_sha256=conv_sha,
            curated_by="agent",
            cluster="Spectrum & Convergence",
            card_template=CardTemplate.FIGURE_WIDE,
        ),
        ClaimNode(
            id="C-05",
            kind=ClaimKind.ANALYTIC,
            title=r"Linear Perturbation Stays Within $5\%$ Up to $\lambda = 0.5$",
            summary=(
                rf"Refuted: $E_0^{{(1)}}(0.5) = {pt_050.e0_pert1:.4f}$ overshoots exact "
                rf"$E_0(0.5) = {pt_050.e0:.4f}$ by ${pert_err_050_pct:.2f}\%$."
            ),
            statement=(
                f"Linear extrapolation $E_0^{{(1)}}(\\lambda) = \\tfrac{{1}}{{2}} + \\tfrac{{3}}{{4}}\\lambda$ "
                f"fails well before $\\lambda = 0.5$: relative error reaches ${pert_err_025_pct:.2f}\\%$ at "
                f"$\\lambda = 0.25$ and ${pert_err_050_pct:.2f}\\%$ at $\\lambda = 0.5$."
            ),
            status=EpistemicStatus.REFUTED,
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Ruled-out perturbative accuracy bound preserved as negative-result memory.",
            regime={"coupling": [0.0, 0.5]},
            artifacts=[
                ArtifactRef(
                    file="knowledge/BACKTRACKS.md",
                    role="note",
                    label="Ruled-out perturbative regime",
                )
            ],
            tags=["perturbation", "refuted"],
            conventions_sha256=conv_sha,
            curated_by="agent",
            cluster="Asymptotics & Limits",
            card_template=CardTemplate.STATEMENT_ONLY,
        ),
        ClaimNode(
            id="C-06",
            kind=ClaimKind.NUMERIC,
            title=r"Intermediate-Coupling Gap Scaling ($\lambda \in [0.1, 0.5]$)",
            summary=r"Effective gap fit across $\lambda \in [0.1, 0.5]$ is marked stale pending refit over the extended $\lambda \le 1.0$ sweep.",
            statement=(
                "An earlier intermediate-coupling scaling fit over $\\lambda \\in [0.1, 0.5]$ at "
                "$N_{\\mathrm{cut}} = 40$ must be refreshed against the full $\\lambda \\le 1.0$, "
                "$N_{\\mathrm{cut}} = 80$ eigenvalue table."
            ),
            status=EpistemicStatus.STALE,
            priority=ClaimPriority.SUPPORTING,
            priority_rationale="Intermediate-regime gap scaling summary awaiting refresh after extending the coupling sweep.",
            regime={"coupling": [0.1, 0.5], "fock_cutoff": 40},
            artifacts=[
                ArtifactRef(
                    hdf5_path="runs/anharmonic_sweep.h5#eigenvalues",
                    label="2D sweep eigenvalues",
                )
            ],
            tags=["scaling", "gap"],
            conventions_sha256=conv_sha,
            curated_by="agent",
            cluster="Spectrum & Convergence",
            card_template=CardTemplate.REGIME_SUMMARY,
        ),
        ClaimNode(
            id="C-07",
            kind=ClaimKind.QUESTION,
            title=r"Does Strong-Coupling Scaling Match $E_0(\lambda) \propto \lambda^{1/3}$ for $\lambda \ge 10$?",
            summary=r"Open question: determine the Fock cutoff needed to verify Symanzik $\lambda^{1/3}$ scaling within $1\%$ for $\lambda \ge 10$.",
            statement=(
                "Under Symanzik rescaling, the quartic oscillator approaches "
                "$E_0(\\lambda) \\approx c_0 \\lambda^{1/3}$ at large coupling. Quantify the Fock "
                "dimension $N_{\\mathrm{cut}}$ required to verify $c_0 \\approx 0.66799$ within $1\\%$ for $\\lambda \\ge 10$."
            ),
            status=EpistemicStatus.PROPOSED,
            priority=ClaimPriority.EXPLORATORY,
            priority_rationale="Next strong-coupling asymptotic benchmark extending the current sweep.",
            regime={"coupling": {"min": 10.0}},
            artifacts=[],
            tags=["asymptotics", "question"],
            conventions_sha256=conv_sha,
            curated_by="agent",
            cluster="Asymptotics & Limits",
            card_template=CardTemplate.STATEMENT_ONLY,
        ),
    ]
    for node in claims:
        kg.upsert_node(node, actor="agent")

    edges: list[KnowledgeEdge] = [
        KnowledgeEdge(source="C-02", target="C-01", kind=EdgeKind.DERIVED_FROM, note="first-order expansion"),
        KnowledgeEdge(source="C-03", target="C-01", kind=EdgeKind.DEPENDS_ON, note="quartic Hamiltonian"),
        KnowledgeEdge(source="C-04", target="C-01", kind=EdgeKind.DEPENDS_ON, note="quartic Hamiltonian"),
        KnowledgeEdge(source="C-03", target="C-04", kind=EdgeKind.SUPPORTS, note="N_cut=40 convergence"),
        KnowledgeEdge(source="C-04", target="C-05", kind=EdgeKind.REFUTES, valence=-1.0, note="25.69% error at lambda=0.5"),
        KnowledgeEdge(source="C-05", target="C-02", kind=EdgeKind.DERIVED_FROM, note="extrapolated linear bound"),
        KnowledgeEdge(source="C-06", target="C-03", kind=EdgeKind.DEPENDS_ON, note="N_cut=40 converged gap"),
        KnowledgeEdge(source="C-07", target="C-04", kind=EdgeKind.DEPENDS_ON, note="strong-coupling extension"),
    ]
    for edge in edges:
        kg.add_edge(edge, actor="agent")
    seen_state = kg.mark_changes_seen()
    if int(seen_state.get("unseen_agent_changes", -1)) != 0:
        raise RuntimeError(f"Expected 0 unseen agent changes after mark_changes_seen, got: {seen_state}")

    return {
        "workspace": str(root),
        "figures": {
            "spectrum": str(spectrum_fig),
            "convergence": str(convergence_fig),
        },
        "hdf5_path": str(h5_path),
        "receipt_id": receipt.receipt_id,
        "runs_count": len(sweep_points),
        "claims_count": len(claims),
        "edges_count": len(edges),
        "measurements": {
            "e0_lambda_0_05_n80": pt_005.e0,
            "pert_rel_err_lambda_0_05_pct": pert_err_005_pct,
            "e0_lambda_0_5_n80": pt_050.e0,
            "gap_01_lambda_0_5_n80": pt_050.gap_01,
            "e0_pert1_lambda_0_5": pt_050.e0_pert1,
            "pert_rel_err_lambda_0_5_pct": pert_err_050_pct,
            "e0_lambda_1_0_n80": pt_100.e0,
            "gap_01_lambda_1_0_n80": pt_100.gap_01,
            "convergence_err_n40_vs_n80_lambda_0_5": err_40_lam05,
            "convergence_err_n40_vs_n80_lambda_1_0": err_40_lam10,
            "convergence_err_n40_vs_n80_max": max_err_40,
        },
    }


def resolve_chrome_executable() -> Path | None:
    """Resolve Chrome/Chromium binary via LEMMATA_CHROME_BIN, macOS Chrome, PATH, or None for Playwright bundled."""
    env_bin = os.environ.get("LEMMATA_CHROME_BIN", "").strip()
    if env_bin:
        candidate = Path(env_bin).expanduser()
        if not candidate.is_file():
            raise FileNotFoundError(f"LEMMATA_CHROME_BIN points to missing executable: {candidate}")
        return candidate
    if MACOS_CHROME_PATH.is_file():
        return MACOS_CHROME_PATH
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        found = shutil.which(name)
        if found:
            return Path(found)
    return None


def find_raw_latex_leaks(visible_texts: Sequence[str]) -> list[str]:
    """Return any visible strings containing unrendered `$...$`, `$$...$$`, unclosed `$`, or bare TeX macros."""
    leaks: list[str] = []
    block_re = re.compile(r"\$\$[^$]{2,300}\$\$")
    inline_re = re.compile(r"(?<!\\)\$([^$\n]{1,140})(?<!\\)\$")
    unclosed_re = re.compile(r"(?<!\\)\$\s*(?:\\[A-Za-z]+|[A-Za-z0-9|][_^][{A-Za-z0-9\\])[^$\n]{0,120}")
    bare_macro_re = re.compile(r"\\(?:lambda|Delta|hbar|omega|mathrm|text|tfrac|frac|hat|dagger|le|ge|approx|propto)\b")
    math_hint_re = re.compile(r"(\\[A-Za-z]+|[_^{}=|<>]|^[A-Za-z](?:_[A-Za-z0-9{}]+|\^[A-Za-z0-9{}]+)$)")

    for snippet in visible_texts:
        for match in block_re.finditer(snippet):
            leaks.append(match.group(0)[:100])
        stripped = block_re.sub(" ", snippet)
        for match in inline_re.finditer(stripped):
            inner = match.group(1).strip()
            if re.fullmatch(r"\d+(?:[.,]\d+)?\s*[kKmMbB]?", inner):
                continue
            if math_hint_re.search(inner):
                leaks.append(match.group(0)[:100])
        remainder = inline_re.sub(" ", stripped)
        for match in unclosed_re.finditer(remainder):
            leaks.append(match.group(0)[:100])
        remainder_clean = unclosed_re.sub(" ", remainder)
        for match in bare_macro_re.finditer(remainder_clean):
            start = max(0, match.start() - 12)
            end = min(len(remainder_clean), match.end() + 24)
            leaks.append(remainder_clean[start:end].strip()[:100])
    return leaks


def _attach_page_monitors(page: Page) -> tuple[list[str], list[str], list[str]]:
    console_errs: list[str] = []
    page_errs: list[str] = []
    failed_reqs: list[str] = []

    def _on_console(msg: ConsoleMessage) -> None:
        if msg.type == "error":
            console_errs.append(msg.text)

    def _on_pageerror(err: Error) -> None:
        page_errs.append(str(err))

    def _on_response(resp: Response) -> None:
        if resp.status >= 400:
            failed_reqs.append(f"{resp.status} {resp.url}")

    page.on("console", _on_console)
    page.on("pageerror", _on_pageerror)
    page.on("response", _on_response)
    return console_errs, page_errs, failed_reqs


def _wait_for_render_settled(page: Page) -> None:
    page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")
    page.evaluate(
        """() => Promise.all(
            Array.from(document.querySelectorAll('img')).map((img) => {
                if (img.complete) return Promise.resolve();
                return new Promise((resolve) => {
                    img.addEventListener('load', resolve, { once: true });
                    img.addEventListener('error', resolve, { once: true });
                });
            })
        )"""
    )


def _atomic_screenshot(page: Page, target_path: Path) -> int:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_name(f".{target_path.name}.{os.getpid()}.tmp.png")
    try:
        page.screenshot(path=str(tmp_path), full_page=False)
        os.replace(tmp_path, target_path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
    return target_path.stat().st_size


def _load_vscode_bundles() -> tuple[bytes, bytes]:
    missing = [p for p in (VSCODE_WORKBENCH_JS, VSCODE_WORKBENCH_CSS) if not p.is_file()]
    if missing:
        joined = ", ".join(str(p) for p in missing)
        raise FileNotFoundError(
            f"Missing built VS Code webview bundle(s): {joined}. "
            "Build vscode-extension before capturing documentation screenshots."
        )
    return VSCODE_WORKBENCH_JS.read_bytes(), VSCODE_WORKBENCH_CSS.read_bytes()


def _render_vscode_preview_html(spec: ScreenshotSpec) -> str:
    page_title = "Compute Matrix" if spec.tab == "compute" else "Knowledge Map"
    return (
        "<!doctype html>\n"
        f'<html lang="en" data-theme="{spec.theme}">\n'
        "<head>\n"
        '  <meta charset="utf-8" />\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1" />\n'
        f"  <title>{page_title}</title>\n"
        '  <link rel="stylesheet" href="/assets/workbench.css" />\n'
        "</head>\n"
        "<body>\n"
        f'  <div id="root" data-initial-tab="{spec.tab}" '
        f'data-initial-theme="{spec.theme}" data-host="vscode"></div>\n'
        '  <script src="/assets/workbench.js"></script>\n'
        "</body>\n"
        "</html>\n"
    )


def _capture_one(
    page: Page,
    base_url: str,
    spec: ScreenshotSpec,
    out_dir: Path,
    *,
    workbench_js: bytes,
    workbench_css: bytes,
) -> CaptureResult:
    console_errs, page_errs, failed_reqs = _attach_page_monitors(page)
    preview_html = _render_vscode_preview_html(spec)

    def _fulfill_preview(route: Route) -> None:
        route.fulfill(
            status=200,
            content_type="text/html; charset=utf-8",
            body=preview_html,
        )

    def _fulfill_css(route: Route) -> None:
        route.fulfill(
            status=200,
            content_type="text/css; charset=utf-8",
            body=workbench_css,
        )

    def _fulfill_js(route: Route) -> None:
        route.fulfill(
            status=200,
            content_type="application/javascript; charset=utf-8",
            body=workbench_js,
        )

    page.route(f"{base_url}/vscode-preview", _fulfill_preview)
    page.route(f"{base_url}/assets/workbench.css", _fulfill_css)
    page.route(f"{base_url}/assets/workbench.js", _fulfill_js)
    page.goto(f"{base_url}/vscode-preview", wait_until="networkidle")

    if spec.tab == "knowledge":
        page.locator(".wb-claim-card").first.wait_for(state="visible", timeout=8000)
        if spec.zoom_tier is not None:
            page.locator(f"button[data-zoom-action='{spec.zoom_tier}']").first.click(timeout=2500)
            page.wait_for_timeout(550)
        if spec.select_claim_id is not None:
            page.locator(f"[data-claim-id='{spec.select_claim_id}']").first.click(timeout=3000)
            page.locator("[data-testid='claim-inspector']").wait_for(state="visible", timeout=5000)
            page.wait_for_timeout(500)
            page.locator("button.wb-dock-btn:text-is('Fit')").first.click(timeout=1500)
            page.wait_for_timeout(600)

    if spec.tab == "compute":
        page.locator("[data-study-id]").first.wait_for(state="visible", timeout=8000)
        if spec.subview == "heatmap":
            page.locator("button[role='tab']:has-text('2D Heatmap')").first.click(timeout=2500)
            page.locator("[data-heatmap-cell]").first.wait_for(state="visible", timeout=5000)
        elif spec.subview == "stepper":
            page.locator("button[role='tab']:has-text('1D Stepper')").first.click(timeout=2500)
            page.locator(".wb-stepper-pane").first.wait_for(state="visible", timeout=5000)

    _wait_for_render_settled(page)
    audit = dict(page.evaluate(VISIBLE_TEXT_AUDIT_JS))

    errors: list[str] = []
    if console_errs:
        errors.append(f"console errors: {console_errs}")
    if page_errs:
        errors.append(f"page errors: {page_errs}")
    if failed_reqs:
        errors.append(f"failed requests: {failed_reqs}")
    if audit.get("theme") != spec.theme:
        errors.append(f"expected data-theme={spec.theme!r}, got {audit.get('theme')!r}")
    nav_tabs = int(audit.get("navTabsCount", -1))
    if nav_tabs != 0:
        errors.append(f"expected 0 .wb-nav-tabs elements in VS Code chrome, found {nav_tabs}")
    if int(audit.get("unseenChangeBadges", 0)) != 0:
        errors.append(
            f"expected clean Changes indicator on initial capture, found {audit.get('unseenChangeBadges')} badge(s)"
        )

    visible_texts = [str(t) for t in audit.get("visibleTexts", [])]
    for forbidden_chrome in ("Light theme", "Dark theme"):
        if forbidden_chrome in visible_texts:
            errors.append(f"standalone theme toggle {forbidden_chrome!r} found in visible DOM")
    raw_leaks = find_raw_latex_leaks(visible_texts)
    if raw_leaks:
        errors.append(f"raw LaTeX leaks: {raw_leaks[:5]}")
    if int(audit.get("mathCount", 0)) == 0:
        errors.append("expected rendered KaTeX math nodes, found 0")

    joined_text = "\n".join(visible_texts)
    for forbidden in ("/Users/", "/home/", "/var/folders/"):
        if forbidden in joined_text:
            errors.append(f"host path leak {forbidden!r} in visible DOM")
    if re.search(r"\bKG\b", joined_text):
        errors.append("forbidden uppercase shorthand 'KG' found in visible DOM")

    images = list(audit.get("images", []))
    broken_imgs = [img for img in images if not (img.get("complete") and int(img.get("naturalWidth", 0)) > 0)]
    if broken_imgs:
        errors.append(f"broken images: {broken_imgs}")

    overlaps = list(audit.get("cardOverlaps", []))
    if overlaps:
        errors.append(f"overlapping claim cards: {overlaps[:4]}")

    if spec.select_claim_id is not None:
        if not audit.get("inspectorVisible"):
            errors.append(f"Side Inspector not visible after selecting {spec.select_claim_id}")
        if not images:
            errors.append(f"expected figure image in Side Inspector for {spec.select_claim_id}")

    if spec.subview == "heatmap" and int(audit.get("heatmapCells", 0)) == 0:
        errors.append("2D Heatmap rendered 0 cells")

    if int(audit.get("scrollWidth", 0)) > int(audit.get("viewportWidth", 0)) + 1:
        errors.append(
            f"horizontal overflow: scrollWidth={audit.get('scrollWidth')} > viewportWidth={audit.get('viewportWidth')}"
        )

    if errors:
        raise RuntimeError(f"Screenshot audit failed for {spec.filename}: " + "; ".join(errors))

    dest = out_dir / spec.filename
    size_bytes = _atomic_screenshot(page, dest)
    return CaptureResult(
        path=dest,
        size_bytes=size_bytes,
        theme=str(audit.get("theme", "")),
        math_nodes=int(audit.get("mathCount", 0)),
        loaded_images=len(images),
        zoom_tier=str(audit.get("zoomTier", "")),
        card_count=int(audit.get("cardCount", 0)),
        heatmap_cells=int(audit.get("heatmapCells", 0)),
        nav_tabs=nav_tabs,
    )


def capture_doc_screenshots(
    *,
    out_dir: Path = DEFAULT_OUT_DIR,
    keep_workspace: Path | None = None,
    specs: Sequence[ScreenshotSpec] = SCREENSHOT_SPECS,
) -> dict[str, Any]:
    """Build the demo workspace, start `create_view_server`, and capture all documentation screenshots."""
    workbench_js, workbench_css = _load_vscode_bundles()
    resolved_out = out_dir.expanduser().resolve()
    resolved_out.mkdir(parents=True, exist_ok=True)
    chrome_bin = resolve_chrome_executable()

    def _run_with_workspace(workspace_dir: Path) -> dict[str, Any]:
        ws_info = build_anharmonic_workspace(workspace_dir)
        server = create_view_server(workspace_dir, host="127.0.0.1", port=0)
        port = server.server_address[1]
        base_url = f"http://127.0.0.1:{port}"
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        results: list[CaptureResult] = []
        try:
            launch_kwargs: dict[str, Any] = {"headless": True}
            if chrome_bin is not None:
                launch_kwargs["executable_path"] = str(chrome_bin)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(**launch_kwargs)
                try:
                    for spec in specs:
                        ctx = browser.new_context(
                            viewport={"width": VIEWPORT_WIDTH, "height": spec.viewport_height},
                            device_scale_factor=1,
                        )
                        try:
                            page = ctx.new_page()
                            results.append(
                                _capture_one(
                                    page,
                                    base_url,
                                    spec,
                                    resolved_out,
                                    workbench_js=workbench_js,
                                    workbench_css=workbench_css,
                                )
                            )
                        finally:
                            ctx.close()
                finally:
                    browser.close()
        finally:
            server.shutdown()
            server.server_close()

        return {
            "out_dir": str(resolved_out),
            "workspace": str(workspace_dir) if keep_workspace is not None else "<temporary>",
            "chrome_binary": str(chrome_bin) if chrome_bin is not None else "playwright-chromium",
            "measurements": ws_info["measurements"],
            "receipt_id": ws_info["receipt_id"],
            "screenshots": [
                {
                    "path": str(r.path),
                    "bytes": r.size_bytes,
                    "theme": r.theme,
                    "math_nodes": r.math_nodes,
                    "loaded_images": r.loaded_images,
                    "zoom_tier": r.zoom_tier,
                    "card_count": r.card_count,
                    "heatmap_cells": r.heatmap_cells,
                    "nav_tabs": r.nav_tabs,
                }
                for r in results
            ],
        }

    if keep_workspace is not None:
        ws_path = keep_workspace.expanduser().resolve()
        if ws_path.exists():
            shutil.rmtree(ws_path)
        ws_path.mkdir(parents=True, exist_ok=True)
        return _run_with_workspace(ws_path)

    with tempfile.TemporaryDirectory(prefix="lemmata-doc-demo-") as td:
        return _run_with_workspace(Path(td) / "anharmonic-oscillator")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the 1D quartic anharmonic oscillator demo workspace and capture Visual Workbench screenshots."
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="Destination directory for rendered PNG screenshots (default: docs/assets).",
    )
    parser.add_argument(
        "--keep-workspace",
        type=Path,
        default=None,
        help="Optional directory to persist the generated example workspace instead of a TemporaryDirectory.",
    )
    args = parser.parse_args(argv)
    summary = capture_doc_screenshots(out_dir=args.out_dir, keep_workspace=args.keep_workspace)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

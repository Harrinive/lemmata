"""Generate the 1D quartic anharmonic oscillator demo workspace and capture documentation assets.

Builds a clean, domain-neutral general-physics workspace using real `lemmata` APIs
(`H = a^dagger a + 1/2 + lambda x^4` in oscillator units hbar = m = omega = 1),
serves its RPC and file APIs via `create_view_server`, renders the built VS Code
extension webview bundle (`standalone=false`), and renders dark/light architecture
diagrams using the workbench theme tokens into `docs/assets/` with fail-fast
runtime, layout, and LaTeX leak checks.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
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
    WorkActivity,
    append_backtrack,
    hash_python_file,
    promote_receipt_to_tracked,
    save_conventions,
)
from lemmata_kg import KnowledgeGraphEngine
from lemmata_kg.activity import record_activity, remove_activity
from lemmata_kg.crosscheck import record_crosscheck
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
WORKBENCH_SRC_CSS = REPO_ROOT / "vscode-extension" / "webview" / "src" / "styles" / "workbench.css"
VIEWPORT_WIDTH = 1440
VIEWPORT_HEIGHT = 860
DIAGRAM_SCALE_FACTOR = 2
GIF_VIEWPORT_WIDTH = 960
GIF_VIEWPORT_HEIGHT = 580
GIF_MAX_BYTES = 1200 * 1024
FORBIDDEN_DIAGRAM_JARGON_RE = re.compile(
    r"\b(?:stale_root|ready_core_leaf|ContextPacket|expected_event_seq|VerificationReceipt|KG)\b"
)
FORBIDDEN_DIAGRAM_DASH_RE = re.compile(r"[—–]")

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

DIAGRAM_AUDIT_JS = r"""
() => {
  function isSkipped(node) {
    let el = node.parentElement;
    while (el) {
      const tag = el.tagName ? el.tagName.toUpperCase() : '';
      if (tag === 'SCRIPT' || tag === 'STYLE' || tag === 'NOSCRIPT' || tag === 'TEMPLATE') {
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

  const cardEls = Array.from(document.querySelectorAll('[data-diagram-card]'));
  const cards = cardEls
    .map((el) => {
      const r = el.getBoundingClientRect();
      return {
        el,
        id: el.getAttribute('data-diagram-card') || '',
        x1: r.left,
        y1: r.top,
        x2: r.right,
        y2: r.bottom,
      };
    })
    .filter((c) => c.x2 - c.x1 > 0 && c.y2 - c.y1 > 0);
  const cardOverlaps = [];
  for (let i = 0; i < cards.length; i++) {
    for (let j = i + 1; j < cards.length; j++) {
      if (cards[i].el.contains(cards[j].el) || cards[j].el.contains(cards[i].el)) continue;
      const ox = Math.min(cards[i].x2, cards[j].x2) - Math.max(cards[i].x1, cards[j].x1);
      const oy = Math.min(cards[i].y2, cards[j].y2) - Math.max(cards[i].y1, cards[j].y1);
      if (ox > 2 && oy > 2) {
        cardOverlaps.push({ a: cards[i].id, b: cards[j].id, ox: Math.round(ox), oy: Math.round(oy) });
      }
    }
  }

  const clipped = [];
  for (const el of document.querySelectorAll('[data-no-clip]')) {
    if (el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1) {
      clipped.push({
        text: (el.textContent || '').trim().slice(0, 60),
        sw: el.scrollWidth,
        cw: el.clientWidth,
        sh: el.scrollHeight,
        ch: el.clientHeight,
      });
    }
  }

  const outOfBounds = [];
  for (const card of cards) {
    for (const child of card.el.querySelectorAll('[data-no-clip], [data-diagram-card]')) {
      if (child === card.el) continue;
      const r = child.getBoundingClientRect();
      if (r.width <= 0 || r.height <= 0) continue;
      if (
        r.left < card.x1 - 1 ||
        r.right > card.x2 + 1 ||
        r.top < card.y1 - 1 ||
        r.bottom > card.y2 + 1
      ) {
        outOfBounds.push({
          card: card.id,
          text: (child.textContent || '').trim().slice(0, 50),
          overflowRight: Math.round(r.right - card.x2),
          overflowBottom: Math.round(r.bottom - card.y2),
        });
      }
    }
  }

  return {
    theme: document.documentElement.getAttribute('data-theme') || '',
    visibleTexts,
    viewportWidth: document.documentElement.clientWidth,
    viewportHeight: document.documentElement.clientHeight,
    scrollWidth: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth),
    scrollHeight: Math.max(document.documentElement.scrollHeight, document.body.scrollHeight),
    cardCount: cards.length,
    cardOverlaps,
    clipped,
    outOfBounds,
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
    subview: Literal["overview", "heatmap", "curve", "data", "runs"] | None = None
    data_file: str | None = None
    data_dataset: str | None = None
    complex_mode: Literal["|z|", "Phase", "Re", "Im"] | None = None
    viewport_height: int = VIEWPORT_HEIGHT
    viewport_width: int = VIEWPORT_WIDTH
    scale_factor: int = 1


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


@dataclass(frozen=True)
class DiagramSpec:
    """Declarative specification for one demonstrative documentation diagram."""

    filename: str
    kind: Literal["hero", "how_it_works", "guardrails"]
    theme: Literal["dark", "light"]
    viewport_height: int
    viewport_width: int = 1160
    scale_factor: int = DIAGRAM_SCALE_FACTOR


@dataclass(frozen=True)
class DiagramCaptureResult:
    """Summary of one verified rendered demonstrative diagram."""

    path: Path
    size_bytes: int
    width: int
    height: int
    theme: str
    kind: str


@dataclass(frozen=True)
class GifSpec:
    """Declarative specification for one real-UI animated walkthrough GIF."""

    filename: str
    kind: Literal["knowledge_tour", "compute_tour"]
    theme: Literal["dark", "light"]
    viewport_width: int = GIF_VIEWPORT_WIDTH
    viewport_height: int = GIF_VIEWPORT_HEIGHT


@dataclass(frozen=True)
class GifCaptureResult:
    """Summary of one verified captured animated GIF."""

    path: Path
    size_bytes: int
    width: int
    height: int
    theme: str
    kind: str
    frame_count: int
    duration_ms: int


SCREENSHOT_SPECS: tuple[ScreenshotSpec, ...] = (
    ScreenshotSpec(
        filename="knowledge-map-dark.png",
        tab="knowledge",
        theme="dark",
        select_claim_id="C-04",
        zoom_tier="meso",
        viewport_width=1120,
        viewport_height=560,
        scale_factor=2,
    ),
    ScreenshotSpec(
        filename="knowledge-map-light.png",
        tab="knowledge",
        theme="light",
        select_claim_id="C-04",
        zoom_tier="meso",
        viewport_width=1120,
        viewport_height=560,
        scale_factor=2,
    ),
    ScreenshotSpec(
        filename="compute-matrix-dark.png",
        tab="compute",
        theme="dark",
        subview="heatmap",
        viewport_width=1020,
        viewport_height=456,
        scale_factor=2,
    ),
    ScreenshotSpec(
        filename="compute-matrix-light.png",
        tab="compute",
        theme="light",
        subview="heatmap",
        viewport_width=1020,
        viewport_height=456,
        scale_factor=2,
    ),
    ScreenshotSpec(
        filename="compute-data-dark.png",
        tab="compute",
        theme="dark",
        subview="data",
        data_file="wavefunctions.npz",
        data_dataset="psi_t1",
        complex_mode="Re",
        viewport_width=940,
        viewport_height=724,
        scale_factor=2,
    ),
    ScreenshotSpec(
        filename="compute-data-light.png",
        tab="compute",
        theme="light",
        subview="data",
        data_file="wavefunctions.npz",
        data_dataset="psi_t1",
        complex_mode="Re",
        viewport_width=940,
        viewport_height=724,
        scale_factor=2,
    ),
)

DIAGRAM_SPECS: tuple[DiagramSpec, ...] = (
    DiagramSpec(
        filename="hero-overview-dark.png",
        kind="hero",
        theme="dark",
        viewport_width=1160,
        viewport_height=600,
        scale_factor=2,
    ),
    DiagramSpec(
        filename="hero-overview-light.png",
        kind="hero",
        theme="light",
        viewport_width=1160,
        viewport_height=600,
        scale_factor=2,
    ),
    DiagramSpec(
        filename="how-lemmata-works-dark.png",
        kind="how_it_works",
        theme="dark",
        viewport_width=1160,
        viewport_height=360,
        scale_factor=2,
    ),
    DiagramSpec(
        filename="how-lemmata-works-light.png",
        kind="how_it_works",
        theme="light",
        viewport_width=1160,
        viewport_height=360,
        scale_factor=2,
    ),
    DiagramSpec(
        filename="guardrails-loop-dark.png",
        kind="guardrails",
        theme="dark",
        viewport_width=1160,
        viewport_height=420,
        scale_factor=2,
    ),
    DiagramSpec(
        filename="guardrails-loop-light.png",
        kind="guardrails",
        theme="light",
        viewport_width=1160,
        viewport_height=420,
        scale_factor=2,
    ),
)

GIF_SPECS: tuple[GifSpec, ...] = (
    GifSpec(
        filename="knowledge-map-tour-dark.gif",
        kind="knowledge_tour",
        theme="dark",
        viewport_width=960,
        viewport_height=580,
    ),
    GifSpec(
        filename="knowledge-map-tour-light.gif",
        kind="knowledge_tour",
        theme="light",
        viewport_width=960,
        viewport_height=580,
    ),
    GifSpec(
        filename="compute-monitor-tour-dark.gif",
        kind="compute_tour",
        theme="dark",
        viewport_width=960,
        viewport_height=650,
    ),
    GifSpec(
        filename="compute-monitor-tour-light.gif",
        kind="compute_tour",
        theme="light",
        viewport_width=960,
        viewport_height=650,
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
    save_conventions(conventions, root / "lemmata" / "conventions.yaml")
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
    x_grid = np.linspace(-4.0, 4.0, 128)
    psi_ground = np.exp(-0.5 * x_grid**2) * (1.0 - 0.04 * x_grid**2)
    psi_ground /= np.sqrt(np.trapezoid(np.abs(psi_ground) ** 2, x_grid))
    psi_t1_env = np.exp(-0.34 * (x_grid - 0.72) ** 2) * (1.0 + 0.06 * x_grid**2)
    psi_t1_env /= np.sqrt(np.trapezoid(np.abs(psi_t1_env) ** 2, x_grid))
    psi_t1 = (psi_t1_env * np.exp(1j * (1.25 * x_grid - 0.24 * x_grid**2))).astype(np.complex128)
    np.savez(
        root / "runs" / "wavefunctions.npz",
        psi_t1=psi_t1,
        psi_ground=psi_ground,
        x_grid=x_grid,
    )
    views_dir = root / "lemmata" / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    (views_dir / "perturbation-breakdown.yaml").write_text(
        (
            "id: perturbation-breakdown\n"
            "title: Nonperturbative Error vs Coupling\n"
            "description: Relative error of 1st-order perturbation theory across Fock cutoffs.\n"
            "kind: curve\n"
            "x: coupling\n"
            "y:\n"
            "  - pert_rel_err\n"
            "color_by: num.fock_cutoff\n"
            "x_scale: linear\n"
            "y_scale: log\n"
            "reference_lines:\n"
            "  - axis: y\n"
            "    value: 0.05\n"
            "    label: 5% threshold\n"
            "    style: dashed\n"
        ),
        encoding="utf-8",
    )
    inspectors_dir = root / "inspectors"
    inspectors_dir.mkdir(parents=True, exist_ok=True)
    (inspectors_dir / "convergence_audit.py").write_text(
        (
            '"""Check Fock cutoff convergence margin at strong coupling."""\n\n'
            "LEMMATA_INSPECTOR = {\n"
            '    "id": "convergence-audit",\n'
            '    "name": "Fock Convergence Audit",\n'
            '    "description": "Compare N_cut = 40 against N_cut = 80 across all couplings.",\n'
            '    "params": [{"name": "tol", "label": "Tolerance", "kind": "number", "default": 1e-8}],\n'
            "}\n\n\n"
            "def inspect(ctx):\n"
            '    runs = ctx.get("runs", [])\n'
            "    return {\n"
            '        "cards": [\n'
            "            {\n"
            '                "kind": "metrics",\n'
            '                "title": "Truncation Summary",\n'
            '                "metrics": [\n'
            '                    {"label": "Total runs", "value": str(len(runs))},\n'
            '                    {"label": "Max err (N=40)", "value": "3.24e-9"},\n'
            '                    {"label": "Status", "value": "PASS"},\n'
            "                ],\n"
            "            }\n"
            "        ]\n"
            "    }\n"
        ),
        encoding="utf-8",
    )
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
            claim_ids=["C-03", "C-04"],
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
            data_files=["runs/anharmonic_sweep.h5", "runs/wavefunctions.npz"],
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
    receipt_rel = promote_receipt_to_tracked(root, receipt)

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
        root / "lemmata" / "BACKTRACKS.md",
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

    notes_dir = root / "lemmata" / "notes"
    notes_dir.mkdir(parents=True, exist_ok=True)
    lab_note_path = notes_dir / "quartic_spectrum.md"
    lab_note_path.write_text(
        "# Quartic Oscillator Spectrum and Fock Convergence\n\n"
        "## Setup\n\n"
        "Exact Galerkin diagonalization of $H = \\hat{a}^\\dagger \\hat{a} + \\tfrac{1}{2} + \\lambda \\hat{x}^4$ "
        "in oscillator units ($\\hbar = m = \\omega = 1$) across $\\lambda \\in [0, 1.0]$ and "
        "$N_{\\mathrm{cut}} \\in \\{10, 20, 40, 80\\}$.\n\n"
        "## Findings\n\n"
        f"- Ground-state truncation error drops below ${max_err_40:.2e}$ by $N_{{\\mathrm{{cut}}}} = 40$.\n"
        f"- At $\\lambda = 0.5$, exact $E_0 = {pt_050.e0:.6f}$ and $\\Delta E_{{01}} = {pt_050.gap_01:.6f}$, "
        f"deviating by ${pert_err_050_pct:.2f}\\%$ from first-order perturbation theory.\n",
        encoding="utf-8",
    )

    kg = KnowledgeGraphEngine(root)
    claims: list[ClaimNode] = [
        ClaimNode(
            id="C-01",
            kind=ClaimKind.ASSUMPTION,
            title=r"Quartic oscillator uses $H = \hat{a}^\dagger \hat{a} + \tfrac{1}{2} + \lambda \hat{x}^4$",
            summary=r"In oscillator units ($\hbar = m = \omega = 1$), $H = \hat{a}^\dagger \hat{a} + \tfrac{1}{2} + \lambda \hat{x}^4$ with $\hat{x} = (\hat{a} + \hat{a}^\dagger)/\sqrt{2}$.",
            statement=(
                "We study the 1D quantum anharmonic oscillator in dimensionless units "
                "$\\hbar = m = \\omega = 1$:\n\n"
                "$$H = \\hat{a}^\\dagger \\hat{a} + \\frac{1}{2} + \\lambda \\hat{x}^4, "
                "\\qquad \\hat{x} = \\frac{\\hat{a} + \\hat{a}^\\dagger}{\\sqrt{2}}$$\n\n"
                "Matrix elements of $\\hat{x}^4$ are projected exactly onto the first $N_{\\mathrm{cut}}$ Fock states."
            ),
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            spine_order=1,
            priority_rationale="Fixes the dimensionless quartic Hamiltonian and unit conventions shared across all numerical and analytic claims.",
            regime={"hbar": 1, "omega": 1},
            artifacts=[
                ArtifactRef(file="lemmata/conventions.yaml", role="canonical", label="Unit & sign conventions"),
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
            cluster="Foundations & Convergence",
            card_template=CardTemplate.STATEMENT_ONLY,
        ),
        ClaimNode(
            id="C-02",
            kind=ClaimKind.ANALYTIC,
            title=r"First-order perturbation holds within 5% up to $\lambda = 0.5$",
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
                    file="lemmata/BACKTRACKS.md",
                    role="note",
                    label="Ruled-out perturbative regime",
                )
            ],
            tags=["perturbation", "refuted"],
            conventions_sha256=conv_sha,
            curated_by="agent",
            cluster="Nonperturbative Spectrum",
            card_template=CardTemplate.STATEMENT_ONLY,
        ),
        ClaimNode(
            id="C-03",
            kind=ClaimKind.NUMERIC,
            title=r"Ground state converges below $10^{-8}$ by $N_{\mathrm{cut}} = 40$",
            summary=(
                rf"At $N_{{\mathrm{{cut}}}} = 40$, ground-state truncation error stays below "
                rf"${max_err_40:.2e}$ across $\lambda \le 1.0$, certified by a signed verification receipt."
            ),
            statement=(
                "Comparing $N_{\\mathrm{cut}} = 40$ against the $N_{\\mathrm{cut}} = 80$ reference yields "
                f"$|E_0(40) - E_0(80)| = {err_40_lam05:.2e}$ at $\\lambda = 0.5$ and "
                f"${err_40_lam10:.2e}$ at $\\lambda = 1.0$, confirming $< 10^{{-8}}$ convergence over the full sweep."
            ),
            status=EpistemicStatus.ACCEPTED,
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
                    file=receipt_rel,
                    run_id=ref_run_id,
                    role="verification_receipt",
                    label="Convergence verification receipt",
                ),
                ArtifactRef(run_id=ref_run_id),
            ],
            tags=["convergence", "numerics"],
            conventions_sha256=conv_sha,
            curated_by="agent",
            cluster="Foundations & Convergence",
            card_template=CardTemplate.FIGURE_SPLIT,
        ),
        ClaimNode(
            id="C-04",
            kind=ClaimKind.NUMERIC,
            title=r"Spectrum bends sublinearly above $\lambda = 0.2$",
            summary=(
                rf"Exact diagonalization gives $E_0 = {pt_050.e0:.4f}$ and $\Delta E_{{01}} = {pt_050.gap_01:.4f}$ "
                rf"at $\lambda = 0.5$, bending strongly below linear perturbation."
            ),
            statement=(
                "Exact diagonalization ($N_{\\mathrm{cut}} = 80$) bends strongly below "
                "linear perturbation above $\\lambda = 0.2$:\n\n"
                f"$$E_0(0.5) = {pt_050.e0:.6f}, \\qquad \\Delta E_{{01}}(0.5) = {pt_050.gap_01:.6f}$$"
            ),
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            spine_order=3,
            priority_rationale="Core benchmark quantifying nonperturbative bending and refuting linear perturbation.",
            regime={"coupling": [0.2, 1.0], "fock_cutoff": 80},
            artifacts=[
                ArtifactRef(
                    file="lemmata/notes/quartic_spectrum.md",
                    role="lab_note",
                    label="Quartic spectrum Lab Note",
                ),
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
                ArtifactRef(
                    file=receipt_rel,
                    run_id=ref_run_id,
                    role="verification_receipt",
                    label="Convergence verification receipt",
                ),
            ],
            tags=["spectrum", "nonperturbative"],
            conventions_sha256=conv_sha,
            curated_by="agent",
            cluster="Nonperturbative Spectrum",
            card_template=CardTemplate.FIGURE_WIDE,
        ),
        ClaimNode(
            id="C-05",
            kind=ClaimKind.QUESTION,
            title=r"Does $E_0(\lambda) \propto \lambda^{1/3}$ hold for $\lambda \ge 10$?",
            summary=r"Open question: determine the Fock cutoff needed to verify Symanzik $\lambda^{1/3}$ scaling within $1\%$ for $\lambda \ge 10$.",
            statement=(
                "Under Symanzik rescaling, the quartic oscillator approaches "
                "$E_0(\\lambda) \\approx c_0 \\lambda^{1/3}$ at large coupling. Quantify the Fock "
                "dimension $N_{\\mathrm{cut}}$ required to verify $c_0 \\approx 0.66799$ within $1\\%$ for $\\lambda \\ge 10$."
            ),
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.SUPPORTING,
            priority_rationale="Next strong-coupling asymptotic benchmark extending the current sweep.",
            regime={"coupling": {"min": 10.0}},
            artifacts=[],
            tags=["asymptotics", "question"],
            conventions_sha256=conv_sha,
            curated_by="agent",
            cluster="Nonperturbative Spectrum",
            card_template=CardTemplate.STATEMENT_ONLY,
        ),
    ]
    for node in claims:
        kg.upsert_node(node, actor="researcher")

    edges: list[KnowledgeEdge] = [
        KnowledgeEdge(source="C-04", target="C-01", kind=EdgeKind.DEPENDS_ON, note="quartic Hamiltonian"),
        KnowledgeEdge(source="C-03", target="C-04", kind=EdgeKind.SUPPORTS, note="N_cut=40 convergence"),
        KnowledgeEdge(source="C-04", target="C-02", kind=EdgeKind.REFUTES, valence=-1.0, note="25.69% error at lambda=0.5"),
        KnowledgeEdge(source="C-05", target="C-04", kind=EdgeKind.DEPENDS_ON, note="strong-coupling extension"),
    ]
    for edge in edges:
        kg.add_edge(edge, actor="agent")
    record_crosscheck(
        root,
        "C-03",
        outcome="clean",
        note="Fock truncation stays below 1e-8 by N_cut = 40.",
        actor="acpira",
        engine=kg,
    )
    record_crosscheck(
        root,
        "C-04",
        outcome="clean",
        note="Reproduces E0(0.5) and gap within 1e-8.",
        actor="acpira",
        engine=kg,
    )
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
    page_title = "Compute & Data" if spec.tab == "compute" else "Knowledge Map"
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
        page.locator(".wb-study-title").first.wait_for(state="visible", timeout=8000)
        if spec.subview == "heatmap":
            page.locator("button[role='tab'][data-subview='sweep']").first.click(timeout=2500)
            page.locator("button.wb-segmented-btn:text-is('2D Heatmap')").first.click(timeout=2500)
            page.locator("[data-heatmap-cell]").first.wait_for(state="visible", timeout=5000)
            # Prefer ground-state energy E_0 pill when available so the heatmap shows E_0(lambda, N_cut).
            page.evaluate(
                """() => {
                    const group = document.querySelector("[aria-label='Heatmap observable']");
                    if (!group) return;
                    const buttons = Array.from(group.querySelectorAll('button'));
                    const e0Btn = buttons.find((btn) => {
                        const lbl = (btn.getAttribute('aria-label') || '').replace(/\\s+/g, '');
                        return /^E[_₀]?0$/i.test(lbl);
                    });
                    if (e0Btn && e0Btn.getAttribute('aria-pressed') !== 'true') {
                        e0Btn.click();
                    }
                }"""
            )
        elif spec.subview == "curve":
            page.locator("button[role='tab'][data-subview='sweep']").first.click(timeout=2500)
            page.locator("button.wb-segmented-btn:text-is('1D Curve')").first.click(timeout=2500)
            page.locator(".wb-chart-shell").first.wait_for(state="visible", timeout=5000)
        elif spec.subview == "runs":
            page.locator("button[role='tab'][data-subview='runs']").first.click(timeout=2500)
        elif spec.subview == "data":
            page.locator("button[role='tab'][data-subview='data']").first.click(timeout=2500)
            page.locator(".wb-data-filebar").first.wait_for(state="visible", timeout=5000)
            page.wait_for_timeout(350)
            if spec.data_file:
                page.locator(f".wb-data-filebar button:has-text('{spec.data_file}')").first.click(timeout=3000)
                page.wait_for_timeout(500)
            if spec.data_dataset:
                page.locator("button[data-testid='toggle-datasets-sidebar-btn']").first.click(timeout=3000)
                sidebar = page.locator("[data-testid='datasets-sidebar']").first
                sidebar.wait_for(state="visible", timeout=3000)
                sidebar.locator(f".wb-data-entry-btn:has-text('{spec.data_dataset}')").first.click(timeout=3000)
                sidebar.wait_for(state="hidden", timeout=3000)
                page.wait_for_timeout(450)
            if spec.complex_mode:
                page.locator(f"button.wb-segmented-btn:text-is('{spec.complex_mode}')").first.click(timeout=3000)
                page.wait_for_timeout(500)
            page.locator(".wb-chart-shell").first.wait_for(state="visible", timeout=5000)
        page.evaluate("() => { const el = document.querySelector('.wb-study-main'); if (el) el.scrollTop = 0; }")
        page.mouse.move(0, 0)
        page.wait_for_timeout(350)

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
            errors.append(f"Claim Inspector not visible after selecting {spec.select_claim_id}")
        if not images:
            errors.append(f"expected figure image in Claim Inspector for {spec.select_claim_id}")

    if spec.subview == "heatmap" and int(audit.get("heatmapCells", 0)) == 0:
        errors.append("2D Heatmap rendered 0 cells")
    if spec.subview in ("heatmap", "data"):
        card_selector = ".wb-chart-shell" if spec.subview == "data" else ".wb-heatmap-scroll"
        clearance = page.evaluate(
            """(sel) => {
                const el = document.querySelector(sel);
                const xlabel = document.querySelector('.wb-chart-xlabel');
                return {
                    vh: document.documentElement.clientHeight,
                    cardBottom: el ? el.getBoundingClientRect().bottom : null,
                    xlabelBottom: xlabel ? xlabel.getBoundingClientRect().bottom : null,
                };
            }""",
            card_selector,
        )
        card_bottom = clearance.get("cardBottom")
        vh = int(clearance.get("vh", 0))
        if card_bottom is not None and float(card_bottom) > vh - 12:
            errors.append(f"{card_selector} bottom {card_bottom:.1f}px leaves < 12px clearance in {vh}px viewport")
        xlabel_bottom = clearance.get("xlabelBottom")
        if spec.subview == "data" and (xlabel_bottom is None or float(xlabel_bottom) > vh - 16):
            errors.append(f"Data chart .wb-chart-xlabel clipped or missing (bottom={xlabel_bottom}, vh={vh})")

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


def _load_workbench_tokens_css() -> str:
    if not WORKBENCH_SRC_CSS.is_file():
        raise FileNotFoundError(f"Missing workbench stylesheet source: {WORKBENCH_SRC_CSS}")
    source = WORKBENCH_SRC_CSS.read_text(encoding="utf-8")
    marker = "\n*,\n*::before,"
    cutoff = source.find(marker)
    if cutoff == -1:
        raise RuntimeError(f"Could not locate theme token block end in {WORKBENCH_SRC_CSS}")
    tokens_css = source[:cutoff].strip()
    required_markers = (
        ':root[data-theme="dark"]',
        ':root[data-theme="light"]',
        "--bg-0:",
        "--prio-core-surface:",
        "--ep-verified:",
        "--edge-active:",
    )
    missing = [token for token in required_markers if token not in tokens_css]
    if missing:
        raise RuntimeError(f"Missing expected theme tokens in {WORKBENCH_SRC_CSS}: {missing}")
    return tokens_css


def _svg_arrow_right(width: int, color_var: str) -> str:
    tip_x = width - 4
    shaft_end = width - 11
    return (
        f'<svg width="{width}" height="24" viewBox="0 0 {width} 24" fill="none" aria-hidden="true">'
        f'<line x1="4" y1="12" x2="{shaft_end}" y2="12" stroke="var({color_var})" stroke-width="2" stroke-linecap="round"/>'
        f'<polygon points="{shaft_end - 2},6.5 {tip_x},12 {shaft_end - 2},17.5 {shaft_end + 0.5},12" fill="var({color_var})"/>'
        "</svg>"
    )


def _hero_exact_curve_points() -> tuple[str, str, list[tuple[float, float]]]:
    """Generate smooth analytic E(lambda) curve tangent to Approx at lambda=0."""
    x0, x1 = 28.0, 222.0
    y0, y1 = 98.0, 18.0

    def f_exact(t: float) -> float:
        return (1.0 - math.exp(-1.4 * t)) / 1.4

    n_samples = 40
    pts: list[tuple[float, float]] = []
    for i in range(n_samples + 1):
        t = i / n_samples
        pts.append((x0 + (x1 - x0) * t, y0 - (y0 - y1) * f_exact(t)))

    line_d = "M " + " L ".join(f"{x:.2f} {y:.2f}" for x, y in pts)
    area_d = f"{line_d} L {x1:.2f} 104.00 L {x0:.2f} 104.00 Z"
    markers = [(x0 + (x1 - x0) * t, y0 - (y0 - y1) * f_exact(t)) for t in (0.0, 0.5, 1.0)]
    return line_d, area_d, markers


def _hero_theme_vars(theme: Literal["dark", "light"]) -> dict[str, str]:
    if theme == "dark":
        return {
            "outer_bg": "#181818",
            "card_bg": "#1f1f1f",
            "card_border": "#2f2f2f",
            "stage_bg": "#1a1a1a",
            "stage_border": "#2b2b2b",
            "grid_hairline": "rgba(255, 255, 255, 0.036)",
            "surface": "#252526",
            "surface_2": "#2b2b2d",
            "surface_border": "#3c3c3c",
            "core_surface": "#2e2e30",
            "core_border": "rgba(96, 165, 250, 0.78)",
            "core_accent": "#60a5fa",
            "core_badge_bg": "#60a5fa",
            "core_badge_fg": "#0a1526",
            "eq_bg": "#1c1c1d",
            "eq_border": "#343436",
            "fg": "#ededed",
            "fg_soft": "#cccccc",
            "fg_muted": "#9a9a9a",
            "fg_dim": "#858585",
            "blue": "#60a5fa",
            "blue_fg": "#8cc4ff",
            "blue_bg": "rgba(96, 165, 250, 0.14)",
            "blue_border": "rgba(96, 165, 250, 0.36)",
            "green": "#45c486",
            "green_fg": "#6fe3a9",
            "green_bg": "rgba(69, 196, 134, 0.14)",
            "green_border": "rgba(69, 196, 134, 0.30)",
            "amber": "#e6ac42",
            "amber_fg": "#f3c670",
            "amber_bg": "rgba(230, 172, 66, 0.14)",
            "amber_border": "rgba(230, 172, 66, 0.32)",
            "red": "#e26d6d",
            "red_fg": "#f59b9b",
            "red_bg": "rgba(226, 109, 109, 0.14)",
            "red_border": "rgba(226, 109, 109, 0.34)",
            "refuted_hatch": "repeating-linear-gradient(-45deg, transparent 0 6px, rgba(255, 255, 255, 0.025) 6px 7.5px)",
            "grid_line": "rgba(255, 255, 255, 0.07)",
            "axis_line": "#525252",
            "bar_muted": "#363638",
            "shadow": "none",
            "card_shadow": "0 2px 8px rgba(0, 0, 0, 0.28)",
            "core_shadow": "0 4px 14px rgba(0, 0, 0, 0.44)",
            "chip_bg": "#252526",
            "chip_fg": "#cccccc",
            "chip_border": "#3c3c3c",
            "btn_bg": "#2a2a2c",
            "btn_fg": "#dedede",
            "btn_border": "#424245",
            "btn_primary_bg": "#0078d4",
            "btn_primary_fg": "#ffffff",
            "code_bg": "#1f1f1f",
            "code_fg": "#d4d4d4",
            "code_border": "#383838",
            "hm_0": "#1c356c",
            "hm_1": "#245585",
            "hm_2": "#438ea8",
            "hm_3": "#8ed8ee",
            "hm_seam": "#1f1f1f",
            "hm_warn": "#f59e0b",
            "hm_hatch": "rgba(245, 158, 11, 0.22)",
        }
    return {
        "outer_bg": "#f5f5f5",
        "card_bg": "#ffffff",
        "card_border": "#e2e2e2",
        "stage_bg": "#fafafa",
        "stage_border": "#e6e6e6",
        "grid_hairline": "rgba(17, 17, 17, 0.045)",
        "surface": "#ffffff",
        "surface_2": "#f4f4f4",
        "surface_border": "#d4d4d4",
        "core_surface": "#ffffff",
        "core_border": "#2563eb",
        "core_accent": "#2563eb",
        "core_badge_bg": "#2563eb",
        "core_badge_fg": "#ffffff",
        "eq_bg": "#f8f8f8",
        "eq_border": "#e2e2e2",
        "fg": "#111111",
        "fg_soft": "#333333",
        "fg_muted": "#666666",
        "fg_dim": "#767676",
        "blue": "#2563eb",
        "blue_fg": "#1d4ed8",
        "blue_bg": "rgba(37, 99, 235, 0.08)",
        "blue_border": "rgba(37, 99, 235, 0.28)",
        "green": "#1d8a55",
        "green_fg": "#12613a",
        "green_bg": "rgba(29, 138, 85, 0.10)",
        "green_border": "rgba(29, 138, 85, 0.28)",
        "amber": "#b7770b",
        "amber_fg": "#7f4f00",
        "amber_bg": "rgba(183, 119, 11, 0.11)",
        "amber_border": "rgba(183, 119, 11, 0.30)",
        "red": "#c23b3b",
        "red_fg": "#991f1f",
        "red_bg": "rgba(194, 59, 59, 0.08)",
        "red_border": "rgba(194, 59, 59, 0.30)",
        "refuted_hatch": "repeating-linear-gradient(-45deg, transparent 0 6px, rgba(17, 17, 17, 0.025) 6px 7.5px)",
        "grid_line": "rgba(17, 17, 17, 0.07)",
        "axis_line": "#555555",
        "bar_muted": "#e5e5e5",
        "shadow": "none",
        "card_shadow": "0 1px 3px rgba(17, 17, 17, 0.05)",
        "core_shadow": "0 3px 10px rgba(37, 99, 235, 0.12)",
        "chip_bg": "#ffffff",
        "chip_fg": "#333333",
        "chip_border": "#d4d4d4",
        "btn_bg": "#ffffff",
        "btn_fg": "#333333",
        "btn_border": "#cccccc",
        "btn_primary_bg": "#005fb8",
        "btn_primary_fg": "#ffffff",
        "code_bg": "#f8f8f8",
        "code_fg": "#333333",
        "code_border": "#e0e0e0",
        "hm_0": "#172e5c",
        "hm_1": "#224d78",
        "hm_2": "#3f8aa3",
        "hm_3": "#8bd6ea",
        "hm_seam": "#ffffff",
        "hm_warn": "#d97706",
        "hm_hatch": "rgba(245, 158, 11, 0.22)",
    }


def _render_hero_showcase_html(spec: DiagramSpec) -> str:
    t = _hero_theme_vars(spec.theme)
    line_d, _area_d, markers = _hero_exact_curve_points()
    markers_svg = "\n".join(
        f'              <circle cx="{x:.2f}" cy="{y:.2f}" r="3.2" fill="{t["blue"]}" '
        f'stroke="{t["surface"]}" stroke-width="1.4" />'
        for x, y in markers
    )
    return f"""<!doctype html>
<html lang="en" data-theme="{spec.theme}">
<head>
<meta charset="utf-8" />
<title>Lemmata: Workbench &amp; guardrails for physics research with coding agents</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: {spec.viewport_width}px;
    height: {spec.viewport_height}px;
    overflow: hidden;
    font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", system-ui, sans-serif;
    background: {t['outer_bg']};
    color: {t['fg']};
    padding: 16px 20px 18px;
    -webkit-font-smoothing: antialiased;
  }}
  .serif {{ font-family: "Charter", "Iowan Old Style", "New York", "Palatino Linotype", Georgia, serif; }}
  .mono {{ font-family: ui-monospace, "SF Mono", "JetBrains Mono", Menlo, monospace; font-variant-numeric: tabular-nums; }}
  .math {{ font-family: "Times New Roman", "STIXGeneral", Georgia, serif; font-style: italic; }}
  .top {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 12px;
    padding: 0 2px;
  }}
  .top-left {{ display: flex; align-items: baseline; gap: 10px; }}
  .brand {{
    font-family: "Charter", "Iowan Old Style", "New York", "Palatino Linotype", Georgia, serif;
    font-size: 20px;
    font-weight: 700;
    letter-spacing: -0.02em;
    color: {t['fg']};
  }}
  .div {{ color: {t['surface_border']}; }}
  .tag {{ font-size: 13.5px; color: {t['fg_muted']}; font-weight: 450; }}
  .top-tag {{
    display: inline-flex;
    align-items: center;
    gap: 7px;
    padding: 4px 10px;
    border-radius: 4px;
    font-size: 11.5px;
    font-weight: 500;
    color: {t['fg_soft']};
    background: {t['card_bg']};
    border: 1px solid {t['surface_border']};
  }}
  .top-tag .dot {{ width: 6px; height: 6px; border-radius: 50%; background: {t['blue']}; }}
  .grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    grid-template-rows: 1fr 1fr;
    gap: 12px;
    height: {spec.viewport_height - 70}px;
  }}
  .panel {{
    background: {t['card_bg']};
    border: 1px solid {t['card_border']};
    border-radius: 6px;
    box-shadow: {t['shadow']};
    padding: 12px 14px 13px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }}
  .phead {{ display: flex; align-items: center; gap: 10px; height: 36px; flex: 0 0 36px; }}
  .pnum {{
    width: 22px; height: 22px; border-radius: 4px; flex: 0 0 22px;
    display: flex; align-items: center; justify-content: center;
    font-family: ui-monospace, "SF Mono", Menlo, monospace;
    font-size: 11.5px; font-weight: 700;
    background: {t['blue_bg']};
    color: {t['blue_fg']};
    border: 1px solid {t['blue_border']};
  }}
  .ptitle {{
    font-family: "Charter", "Iowan Old Style", "New York", "Palatino Linotype", Georgia, serif;
    font-size: 15.5px;
    font-weight: 700;
    line-height: 1.18;
    letter-spacing: -0.015em;
    color: {t['fg']};
  }}
  .psub {{ font-size: 12px; color: {t['fg_muted']}; margin-top: 2px; }}
  .stage {{
    flex: 1;
    background: {t['stage_bg']};
    border: 1px solid {t['stage_border']};
    border-radius: 5px;
    position: relative;
    overflow: hidden;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  .stage-grid {{
    background-color: {t['stage_bg']};
    background-image:
      linear-gradient(to right, {t['grid_hairline']} 1px, transparent 1px),
      linear-gradient(to bottom, {t['grid_hairline']} 1px, transparent 1px);
    background-size: 20px 20px;
  }}
  .status-inline {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 11px;
    font-weight: 600;
    line-height: 1.2;
    white-space: nowrap;
  }}
  .sdot {{ width: 6px; height: 6px; border-radius: 50%; flex: 0 0 6px; }}
  .core-badge {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 1.5px 6px;
    border-radius: 3px;
    font-family: ui-monospace, "SF Mono", Menlo, monospace;
    font-size: 10px;
    font-weight: 700;
    background: {t['core_badge_bg']};
    color: {t['core_badge_fg']};
    line-height: 1.3;
    white-space: nowrap;
  }}
  .core-diamond {{
    display: inline-block;
    width: 5px;
    height: 5px;
    background: currentColor;
    transform: rotate(45deg);
    flex: none;
  }}
  .chip {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 11px;
    font-weight: 600;
    padding: 2px 7px;
    border-radius: 3px;
    line-height: 1.3;
    white-space: nowrap;
    background: {t['chip_bg']};
    color: {t['chip_fg']};
    border: 1px solid {t['chip_border']};
  }}
  .sk-line {{ height: 5px; border-radius: 2px; background: {t['bar_muted']}; }}

  /* Panel 1: Knowledge Map (Editorial Monograph cards + architectural grid + ELK elbows) */
  .p1-wrap {{ width: 521px; height: 184px; position: relative; }}
  .p1-svg {{ position: absolute; inset: 0; width: 521px; height: 184px; z-index: 6; pointer-events: none; }}
  .knode {{
    position: absolute;
    z-index: 4;
    background: {t['surface']};
    border: 1px solid {t['surface_border']};
    border-radius: 5px;
    padding: 8px 10px 9px;
    box-shadow: {t['card_shadow']};
    width: 146px;
    height: 78px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}
  .knode.core {{
    background: {t['core_surface']};
    border: 1.5px solid {t['core_border']};
    border-left: 3.5px solid {t['core_accent']};
    box-shadow: {t['core_shadow']};
  }}
  .knode.refuted {{
    background-color: {t['surface']};
    background-image: {t['refuted_hatch']};
    border-color: {t['red_border']};
    border-left: 3px solid {t['red']};
  }}
  .knode-meta {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 4px;
    font-size: 10px;
    color: {t['fg_muted']};
    white-space: nowrap;
  }}
  .knode-id {{ display: inline-flex; align-items: center; gap: 4px; }}
  .knode-title {{
    font-family: "Charter", "Iowan Old Style", "New York", "Palatino Linotype", Georgia, serif;
    font-size: 14.5px;
    font-weight: 700;
    color: {t['fg']};
    letter-spacing: -0.015em;
    line-height: 1.2;
  }}
  .knode.refuted .knode-title {{ color: {t['fg_muted']}; }}
  .p1-legend {{
    position: absolute;
    left: 14px;
    bottom: 7px;
    z-index: 10;
    display: inline-flex;
    align-items: center;
    gap: 12px;
    padding: 3px 9px;
    border-radius: 4px;
    border: 1px solid {t['surface_border']};
    background: {t['surface']};
    font-size: 10px;
    font-weight: 500;
    color: {t['fg_muted']};
  }}
  .p1-leg-item {{ display: inline-flex; align-items: center; gap: 5px; white-space: nowrap; }}

  /* Panel 2: Math, Plots & Code (Inspector + Tufte 1D chart) */
  .p2-card {{
    width: calc(100% - 22px);
    height: calc(100% - 18px);
    background: {t['surface']};
    border: 1px solid {t['surface_border']};
    border-radius: 5px;
    padding: 10px 13px;
    display: grid;
    grid-template-columns: 1.06fr 1.04fr;
    gap: 12px;
    align-items: stretch;
  }}
  .p2-left {{ display: flex; flex-direction: column; justify-content: space-between; gap: 6px; min-width: 0; }}
  .p2-meta-row {{ display: flex; align-items: center; justify-content: space-between; gap: 6px; }}
  .p2-title {{
    font-family: "Charter", "Iowan Old Style", "New York", "Palatino Linotype", Georgia, serif;
    font-size: 15.5px;
    font-weight: 700;
    letter-spacing: -0.015em;
    color: {t['fg']};
  }}
  .p2-eq {{
    background: {t['eq_bg']};
    border: 1px solid {t['eq_border']};
    border-radius: 4px;
    padding: 7px 10px;
    font-size: 17px;
    color: {t['fg']};
    text-align: center;
    letter-spacing: 0.01em;
  }}
  .p2-prov-row {{
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: nowrap;
    min-width: 0;
  }}
  .p2-prov {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 10px;
    color: {t['code_fg']};
    background: {t['code_bg']};
    border: 1px solid {t['code_border']};
    border-radius: 4px;
    padding: 3.5px 6.5px;
    width: fit-content;
    white-space: nowrap;
  }}
  .p2-prov-tag {{
    font-size: 9px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: {t['fg_muted']};
    padding-right: 5px;
    border-right: 1px solid {t['code_border']};
  }}
  .p2-plot {{
    height: 100%;
    padding: 4px 6px 2px 10px;
    border-left: 1px solid {t['card_border']};
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}
  .p2-plot-hdr {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 11.5px;
    color: {t['fg_soft']};
    font-weight: 600;
  }}
  .p2-leg {{ display: flex; gap: 11px; font-size: 10.5px; font-weight: 500; color: {t['fg_muted']}; }}
  .leg-item {{ display: inline-flex; align-items: center; gap: 5px; }}

  /* Panel 3: Compute & Data (Tight hairline-seamed heatmap + hatch/corner warn) */
  .p3-wrap {{
    width: calc(100% - 22px);
    height: calc(100% - 20px);
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    gap: 8px;
  }}
  .p3-top {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; }}
  .p3-left-meta {{ display: flex; align-items: center; gap: 10px; }}
  .p3-fixed-lbl {{
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 0.06em;
    color: {t['fg_muted']};
    text-transform: uppercase;
  }}
  .p3-grid-box {{
    flex: 1;
    background: {t['surface']};
    border: 1px solid {t['surface_border']};
    border-radius: 5px;
    padding: 8px 12px 10px;
    display: flex;
    flex-direction: column;
    justify-content: center;
    gap: 0;
  }}
  .hm-hdr {{
    display: grid;
    grid-template-columns: 56px repeat(4, 1fr);
    align-items: baseline;
    padding-bottom: 6px;
    margin-bottom: 6px;
    border-bottom: 1px solid {t['card_border']};
    font-size: 11px;
    color: {t['fg_muted']};
    text-align: center;
  }}
  .hm-corner-lbl {{
    text-align: left;
    font-size: 11px;
    color: {t['fg_muted']};
    padding-left: 2px;
  }}
  .hm-corner-lbl sub {{ font-size: 8.5px; font-style: normal; vertical-align: -2px; }}
  .hm-body {{
    display: grid;
    grid-template-columns: 56px 1fr;
    gap: 0;
    align-items: stretch;
  }}
  .hm-ylabels {{
    display: grid;
    grid-template-rows: repeat(3, 26px);
    gap: 1px;
    padding-right: 10px;
    border-right: 1px solid {t['card_border']};
    margin-right: 1px;
  }}
  .hm-rlbl {{
    display: flex;
    align-items: center;
    justify-content: flex-end;
    font-size: 11px;
    color: {t['fg_muted']};
  }}
  .hm-matrix {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    grid-template-rows: repeat(3, 26px);
    gap: 1px;
    background: {t['hm_seam']};
    border-radius: 2px;
    overflow: hidden;
  }}
  .hm-cell {{ position: relative; overflow: hidden; }}
  .hm-cell.running {{
    background: {t['blue_bg']};
    box-shadow: inset 0 0 0 1px {t['blue_border']};
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 4px;
    font-size: 9.5px;
    font-weight: 600;
    color: {t['blue_fg']};
    padding-bottom: 2px;
  }}
  .hm-cell.running .sdot {{ width: 5px; height: 5px; flex: 0 0 5px; }}
  .hm-prog {{
    position: absolute;
    left: 0;
    bottom: 0;
    height: 2.5px;
    background: {t['blue']};
  }}
  .hm-cell.queued {{
    background: {t['eq_bg']};
    border: 1px dashed {t['surface_border']};
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 9.5px;
    font-weight: 500;
    color: {t['fg_dim']};
  }}
  .hm-cell.warn {{
    background-image: repeating-linear-gradient(
      -45deg,
      transparent 0 5px,
      {t['hm_hatch']} 5px 6.6px
    );
  }}
  .hm-cell.warn::after {{
    content: "";
    position: absolute;
    top: 0;
    right: 0;
    width: 0;
    height: 0;
    border-style: solid;
    border-width: 0 9px 9px 0;
    border-color: transparent {t['hm_warn']} transparent transparent;
  }}

  /* Panel 4: Human-in-the-Loop (Monograph Core Card -> Native VS Code Proposal Card) */
  .p4-wrap {{
    width: calc(100% - 22px);
    height: calc(100% - 20px);
    display: grid;
    grid-template-columns: 0.72fr 58px 1.28fr;
    align-items: center;
  }}
  .p4-claim {{
    background: {t['core_surface']};
    border: 1.5px solid {t['core_border']};
    border-left: 3.5px solid {t['core_accent']};
    border-radius: 5px;
    padding: 10px 11px;
    box-shadow: {t['core_shadow']};
    display: flex;
    flex-direction: column;
    gap: 7px;
  }}
  .p4-claim-meta {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 4px;
  }}
  .p4-xcheck {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
    width: fit-content;
    padding: 2px 7px;
    border-radius: 3px;
    font-size: 10px;
    font-weight: 600;
    background: {t['green_bg']};
    border: 1px solid {t['green_border']};
    color: {t['green_fg']};
    white-space: nowrap;
  }}
  .p4-arrow {{ display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px; }}
  .p4-agent-lbl {{
    font-size: 10px;
    font-weight: 600;
    color: {t['fg_muted']};
    background: {t['surface']};
    border: 1px solid {t['surface_border']};
    border-radius: 3px;
    padding: 1px 6px;
  }}
  .p4-pr {{
    background: {t['surface']};
    border: 1px solid {t['surface_border']};
    border-radius: 5px;
    padding: 11px 13px;
    box-shadow: {t['card_shadow']};
    display: flex;
    flex-direction: column;
    gap: 9px;
  }}
  .pr-top {{ display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }}
  .pr-title {{
    font-family: "Charter", "Iowan Old Style", "New York", "Palatino Linotype", Georgia, serif;
    font-size: 14.5px;
    font-weight: 700;
    letter-spacing: -0.015em;
    color: {t['fg']};
  }}
  .diff-box {{
    background: {t['eq_bg']};
    border: 1px solid {t['eq_border']};
    border-radius: 4px;
    padding: 6px 8px;
    display: flex;
    flex-direction: column;
    gap: 4px;
    font-size: 11px;
  }}
  .diff-line {{ display: flex; align-items: center; gap: 7px; padding: 3px 6px; border-radius: 3px; font-weight: 500; }}
  .diff-del {{ background: {t['red_bg']}; color: {t['red_fg']}; }}
  .diff-add {{ background: {t['green_bg']}; color: {t['green_fg']}; }}
  .pr-actions {{ display: flex; justify-content: flex-end; gap: 7px; }}
  .btn {{
    font-size: 11.5px;
    font-weight: 600;
    padding: 4.5px 11px;
    border-radius: 4px;
    border: 1px solid {t['btn_border']};
    background: {t['btn_bg']};
    color: {t['btn_fg']};
  }}
  .btn-primary {{ background: {t['btn_primary_bg']}; border-color: {t['btn_primary_bg']}; color: {t['btn_primary_fg']}; }}
</style>
</head>
<body>
  <div class="top">
    <div class="top-left">
      <span class="brand" data-no-clip>Lemmata</span>
      <span class="div">|</span>
      <span class="tag" data-no-clip>Workbench for autonomous research and human learning</span>
    </div>
    <div class="top-tag" data-no-clip><span class="dot"></span>VS Code · Any MCP agent · Plain Git</div>
  </div>

  <div class="grid">
    <div class="panel" data-diagram-card="hero-map">
      <div class="phead">
        <span class="pnum">1</span>
        <div>
          <div class="ptitle" data-no-clip>Knowledge Map</div>
          <div class="psub" data-no-clip>Link findings by logic so stale results surface.</div>
        </div>
      </div>
      <div class="stage stage-grid">
        <div class="p1-wrap">
          <svg class="p1-svg" viewBox="0 0 521 184">
            <defs>
              <marker id="arr-b" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto">
                <path d="M0.5,0.8 L6.2,3.5 L0.5,6.2 z" fill="{t['blue']}" />
              </marker>
              <marker id="arr-r" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto">
                <path d="M0.5,0.8 L6.2,3.5 L0.5,6.2 z" fill="{t['red']}" />
              </marker>
            </defs>
            <path d="M 154 83 L 165 83 Q 170 83 170 78 L 170 64 Q 170 59 175 59 L 182 59" fill="none" stroke="{t['blue']}" stroke-width="1.8" stroke-linecap="round" marker-end="url(#arr-b)" />
            <path d="M 333 59 L 345 59 Q 350 59 350 64 L 350 78 Q 350 83 355 83 L 362 83" fill="none" stroke="{t['red']}" stroke-width="1.8" stroke-dasharray="4.5 3" stroke-linecap="round" marker-end="url(#arr-r)" />
          </svg>
          <div class="knode" style="left: 8px; top: 44px;">
            <div class="knode-meta" data-no-clip>
              <span class="knode-id"><span class="sdot" style="background:{t['green']};"></span><span class="mono">A-01</span> · Assumption</span>
            </div>
            <div class="knode-title" data-no-clip>Claim A</div>
            <div class="sk-line" style="width: 78%;"></div>
          </div>
          <div class="knode core" style="left: 187px; top: 20px;">
            <div class="knode-meta" data-no-clip>
              <span class="knode-id"><span class="sdot" style="background:{t['green']};"></span><span class="mono">C-02</span> · Numeric</span>
              <span class="core-badge"><span class="core-diamond"></span>#1</span>
            </div>
            <div class="knode-title" data-no-clip>Claim B</div>
            <div class="sk-line" style="width: 84%;"></div>
          </div>
          <div class="knode refuted" style="left: 367px; top: 44px;">
            <div class="knode-meta" data-no-clip>
              <span class="knode-id" style="color:{t['red_fg']};"><span class="sdot" style="background:{t['red']};"></span><span class="mono">C-03</span> · Refuted</span>
            </div>
            <div class="knode-title" data-no-clip>Claim C</div>
            <div class="sk-line" style="width: 70%; opacity: 0.65;"></div>
          </div>
          <div class="p1-legend" data-no-clip>
            <span class="p1-leg-item">
              <svg width="16" height="8" viewBox="0 0 16 8" aria-hidden="true">
                <line x1="0" y1="4" x2="11" y2="4" stroke="{t['blue']}" stroke-width="1.6" />
                <polygon points="10,1.6 16,4 10,6.4" fill="{t['blue']}" />
              </svg>
              Dependency
            </span>
            <span class="p1-leg-item">
              <svg width="16" height="8" viewBox="0 0 16 8" aria-hidden="true">
                <line x1="0" y1="4" x2="11" y2="4" stroke="{t['fg_dim']}" stroke-width="1.4" stroke-dasharray="2 2.2" stroke-linecap="round" />
                <polygon points="10,1.6 16,4 10,6.4" fill="{t['fg_dim']}" />
              </svg>
              Supports
            </span>
            <span class="p1-leg-item">
              <svg width="16" height="8" viewBox="0 0 16 8" aria-hidden="true">
                <line x1="0" y1="4" x2="11" y2="4" stroke="{t['red']}" stroke-width="1.6" stroke-dasharray="3.2 2.2" />
                <polygon points="10,1.6 16,4 10,6.4" fill="{t['red']}" />
              </svg>
              Refutes
            </span>
          </div>
        </div>
      </div>
    </div>

    <div class="panel" data-diagram-card="hero-math">
      <div class="phead">
        <span class="pnum">2</span>
        <div>
          <div class="ptitle" data-no-clip>Math, Plots &amp; Notes</div>
          <div class="psub" data-no-clip>Bind equations, plots, Lab Notes, and code to claims.</div>
        </div>
      </div>
      <div class="stage">
        <div class="p2-card">
          <div class="p2-left">
            <div class="p2-meta-row" data-no-clip>
              <span class="status-inline" style="color:{t['green_fg']};"><span class="sdot" style="background:{t['green']};"></span><span class="mono" style="color:{t['fg']};">C-02</span> · Accepted</span>
              <span class="core-badge"><span class="core-diamond"></span>#1 Core</span>
            </div>
            <div class="p2-title" data-no-clip>Claim B</div>
            <div class="p2-eq" data-no-clip>
              <span class="math">H&#x03C8;</span> = <span class="math">E</span>(<span class="math">&#x03BB;</span>)<span class="math">&#x03C8;</span>
            </div>
            <div class="p2-prov-row">
              <div class="p2-prov mono" data-no-clip>
                <span class="p2-prov-tag">Note</span><span>notes.md</span>
              </div>
              <div class="p2-prov mono" data-no-clip>
                <span class="p2-prov-tag">Code</span><span>solver.py:12-28</span>
              </div>
            </div>
          </div>
          <div class="p2-plot">
            <div class="p2-plot-hdr">
              <span><span class="math">E</span>(<span class="math">&#x03BB;</span>)</span>
              <div class="p2-leg">
                <span class="leg-item" style="color:{t['fg_soft']};">
                  <svg width="14" height="6" viewBox="0 0 14 6" aria-hidden="true">
                    <line x1="1" y1="3" x2="13" y2="3" stroke="{t['blue']}" stroke-width="2.2" stroke-linecap="round" />
                  </svg>
                  Exact
                </span>
                <span class="leg-item" style="color:{t['fg_muted']};">
                  <svg width="14" height="6" viewBox="0 0 14 6" aria-hidden="true">
                    <line x1="1" y1="3" x2="13" y2="3" stroke="{t['amber']}" stroke-width="2" stroke-dasharray="3.5 2.5" stroke-linecap="round" />
                  </svg>
                  Approx
                </span>
              </div>
            </div>
            <svg width="100%" height="114" viewBox="0 0 240 122">
              <line x1="18" y1="24" x2="228" y2="24" stroke="{t['grid_line']}" stroke-width="1" />
              <line x1="18" y1="54" x2="228" y2="54" stroke="{t['grid_line']}" stroke-width="1" />
              <line x1="18" y1="84" x2="228" y2="84" stroke="{t['grid_line']}" stroke-width="1" />
              <line x1="18" y1="104" x2="228" y2="104" stroke="{t['axis_line']}" stroke-width="1.2" />
              <path d="M 28 98 L 222 18" fill="none" stroke="{t['amber']}" stroke-width="1.9" stroke-dasharray="4.5 3.5" stroke-linecap="round" />
              <path d="{line_d}" fill="none" stroke="{t['blue']}" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round" />
{markers_svg}
              <text x="123" y="118" text-anchor="middle" font-size="11.5" font-style="italic" font-family="Georgia, serif" fill="{t['fg_muted']}">&#x03BB;</text>
            </svg>
          </div>
        </div>
      </div>
    </div>

    <div class="panel" data-diagram-card="hero-matrix">
      <div class="phead">
        <span class="pnum">3</span>
        <div>
          <div class="ptitle" data-no-clip>Compute &amp; Data</div>
          <div class="psub" data-no-clip>Monitor live local &amp; Slurm sweeps, progress, and convergence.</div>
        </div>
      </div>
      <div class="stage">
        <div class="p3-wrap">
          <div class="p3-top">
            <div class="p3-left-meta">
              <span class="status-inline" style="color:{t['blue_fg']};" data-no-clip><span class="sdot" style="background:{t['blue']};"></span>Running · 10/12</span>
              <span class="status-inline" style="color:{t['amber_fg']};" data-no-clip><span class="sdot" style="background:{t['hm_warn']};"></span>2 unconverged</span>
            </div>
            <span class="chip mono" style="font-size:10.5px; color:{t['fg_muted']};" data-no-clip>Local · Slurm</span>
          </div>
          <div class="p3-grid-box">
            <div class="hm-hdr">
              <div class="hm-corner-lbl"><span class="math">N</span><sub>cut</sub> / <span class="math">&#x03BB;</span></div>
              <div class="mono">0.10</div>
              <div class="mono">0.30</div>
              <div class="mono">0.60</div>
              <div class="mono">1.00</div>
            </div>
            <div class="hm-body">
              <div class="hm-ylabels mono">
                <div class="hm-rlbl">80</div>
                <div class="hm-rlbl">40</div>
                <div class="hm-rlbl">10</div>
              </div>
              <div class="hm-matrix">
                <div class="hm-cell" style="background:{t['hm_0']};"></div>
                <div class="hm-cell" style="background:{t['hm_1']};"></div>
                <div class="hm-cell running mono" data-no-clip><span class="sdot" style="background:{t['blue']};"></span>Running<span class="hm-prog" style="width:64%;"></span></div>
                <div class="hm-cell queued mono" data-no-clip>Queued</div>
                <div class="hm-cell" style="background:{t['hm_0']};"></div>
                <div class="hm-cell" style="background:{t['hm_1']};"></div>
                <div class="hm-cell" style="background:{t['hm_2']};"></div>
                <div class="hm-cell" style="background:{t['hm_3']};"></div>
                <div class="hm-cell" style="background:{t['hm_0']};"></div>
                <div class="hm-cell" style="background:{t['hm_1']};"></div>
                <div class="hm-cell warn" style="background-color:{t['hm_2']};"></div>
                <div class="hm-cell warn" style="background-color:{t['hm_3']};"></div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div class="panel" data-diagram-card="hero-hitl">
      <div class="phead">
        <span class="pnum">4</span>
        <div>
          <div class="ptitle" data-no-clip>Human-in-the-Loop</div>
          <div class="psub" data-no-clip>Approve Proposed Changes interactively with one-click undo.</div>
        </div>
      </div>
      <div class="stage">
        <div class="p4-wrap">
          <div class="p4-claim">
            <div class="p4-claim-meta" data-no-clip>
              <span class="status-inline" style="color:{t['green_fg']}; font-size:10.5px;"><span class="sdot" style="background:{t['green']};"></span>Accepted</span>
              <span class="core-badge"><span class="core-diamond"></span>#1</span>
            </div>
            <div class="knode-title" data-no-clip>Claim B</div>
            <div class="p4-xcheck" data-no-clip><span>Cross-checked &#x2713;</span></div>
            <div class="sk-line" style="width: 82%;"></div>
          </div>
          <div class="p4-arrow">
            <span class="p4-agent-lbl" data-no-clip>Agent</span>
            <svg width="34" height="14" viewBox="0 0 34 14" aria-hidden="true">
              <path d="M2 7 H28 M23.5 2.8 L29 7 L23.5 11.2" fill="none" stroke="{t['blue']}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
          </div>
          <div class="p4-pr">
            <div class="pr-top">
              <span class="pr-title" data-no-clip>Update Claim B</span>
              <span class="status-inline" style="color:{t['amber_fg']}; font-size:10.5px;" data-no-clip><span class="sdot" style="background:{t['hm_warn']};"></span>Human review</span>
            </div>
            <div class="diff-box mono">
              <div class="diff-line diff-del" data-no-clip><span>−</span><span>cutoff N = 10</span></div>
              <div class="diff-line diff-add" data-no-clip><span>+</span><span>cutoff N = 40 (converged)</span></div>
            </div>
            <div class="pr-actions">
              <span class="btn" data-no-clip>Dismiss</span>
              <span class="btn btn-primary" data-no-clip>Approve</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</body>
</html>
"""


def _render_guardrails_loop_html(spec: DiagramSpec, tokens_css: str) -> str:
    t = _hero_theme_vars(spec.theme)
    arrow_quiet = _svg_arrow_right(22, "--edge-quiet")
    arrow_active = _svg_arrow_right(22, "--edge-active")
    icon_steps = (
        '<svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" '
        'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M3 12h3V9h3V6h4"/></svg>'
    )
    icon_clock = (
        '<svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" '
        'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
        '<circle cx="8" cy="8" r="5.8"/><polyline points="8 4.8 8 8.2 10.4 9.6"/></svg>'
    )
    icon_stop = (
        '<svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" '
        'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
        '<circle cx="8" cy="8" r="5.8"/><path d="M6 6l4 4M10 6l-4 4"/></svg>'
    )
    icon_cluster = (
        '<svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" '
        'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
        '<rect x="2.2" y="2.8" width="11.6" height="4" rx="1"/>'
        '<rect x="2.2" y="9.2" width="11.6" height="4" rx="1"/></svg>'
    )
    icon_lock = (
        '<svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" '
        'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
        '<rect x="3.2" y="7.2" width="9.6" height="6.6" rx="1.5"/>'
        '<path d="M5.4 7.2V5.3a2.6 2.6 0 1 1 5.2 0v1.9"/></svg>'
    )
    mini_map_svg = (
        '<svg width="194" height="58" viewBox="0 0 194 58" fill="none" aria-hidden="true">'
        f'<path d="M22 29 L68 15 L118 15" stroke="{t["blue"]}" stroke-width="1.6" stroke-linecap="round"/>'
        f'<path d="M22 29 L68 43 L118 43" stroke="{t["fg_dim"]}" stroke-width="1.4" stroke-linecap="round"/>'
        f'<path d="M118 15 L170 29" stroke="{t["fg_dim"]}" stroke-width="1.4" stroke-dasharray="3.5 3" stroke-linecap="round"/>'
        f'<circle cx="22" cy="29" r="6" fill="{t["green_bg"]}" stroke="{t["green"]}" stroke-width="1.7"/>'
        f'<circle cx="68" cy="15" r="6" fill="{t["green_bg"]}" stroke="{t["green"]}" stroke-width="1.7"/>'
        f'<circle cx="118" cy="15" r="6" fill="{t["green_bg"]}" stroke="{t["green"]}" stroke-width="1.7"/>'
        f'<circle cx="68" cy="43" r="6" fill="{t["green_bg"]}" stroke="{t["green"]}" stroke-width="1.7"/>'
        f'<circle cx="118" cy="43" r="6.3" fill="{t["amber_bg"]}" stroke="{t["amber"]}" stroke-width="1.8"/>'
        f'<circle cx="170" cy="29" r="6.3" fill="{t["blue_bg"]}" stroke="{t["blue"]}" stroke-width="1.8"/>'
        "</svg>"
    )
    loop_return_svg = (
        '<svg viewBox="0 0 1120 22" fill="none" preserveAspectRatio="none" aria-hidden="true">'
        '<path d="M 995 0 L 995 9 Q 995 14 988 14 L 122 14 Q 115 14 115 9 L 115 4" '
        f'stroke="{t["fg_dim"]}" stroke-width="1.5" stroke-dasharray="4 3.5" stroke-linecap="round"/>'
        f'<polygon points="110.5,7.5 115,0.5 119.5,7.5 115,5.8" fill="{t["fg_dim"]}"/>'
        "</svg>"
    )
    return f"""<!doctype html>
<html lang="en" data-theme="{spec.theme}">
<head>
<meta charset="utf-8" />
<title>Guardrails &amp; bounded research loops</title>
<style>
{tokens_css}
*, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body {{
  width: {spec.viewport_width}px;
  height: {spec.viewport_height}px;
  overflow: hidden;
  background: {t['outer_bg']};
  color: {t['fg']};
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", system-ui, sans-serif;
  -webkit-font-smoothing: antialiased;
}}
.mono {{ font-family: ui-monospace, "SF Mono", "JetBrains Mono", Menlo, monospace; font-variant-numeric: tabular-nums; }}
sup {{ font-size: 0.72em; line-height: 0; vertical-align: baseline; position: relative; top: -0.36em; }}
.gl-canvas {{
  width: 100%;
  height: 100%;
  padding: 15px 20px 15px;
  display: flex;
  flex-direction: column;
  gap: 9px;
}}
.gl-header {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  flex: none;
  padding: 0 2px;
}}
.gl-header-left {{ display: flex; align-items: baseline; gap: 10px; min-width: 0; }}
.gl-title {{
  font-family: "Charter", "Iowan Old Style", "New York", "Palatino Linotype", Georgia, serif;
  font-size: 19px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: {t['fg']};
  white-space: nowrap;
}}
.gl-div {{ color: {t['surface_border']}; }}
.gl-sub {{ font-size: 13px; color: {t['fg_muted']}; white-space: nowrap; }}
.gl-header-tag {{
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 3.5px 10px;
  border-radius: 4px;
  background: {t['card_bg']};
  border: 1px solid {t['surface_border']};
  color: {t['fg_soft']};
  font-size: 11.5px;
  font-weight: 500;
  white-space: nowrap;
}}
.gl-tag-dot {{ width: 6px; height: 6px; border-radius: 50%; background: {t['blue']}; flex: none; }}

.gl-top-band {{
  flex: 1;
  display: grid;
  grid-template-columns: 230px 22px 268px 22px 306px 22px 250px;
  align-items: stretch;
  min-height: 0;
}}
.gl-conn {{ display: flex; align-items: center; justify-content: center; }}
.gl-stage {{
  background: {t['card_bg']};
  border: 1px solid {t['card_border']};
  border-radius: 6px;
  padding: 11px 13px 12px;
  display: flex;
  flex-direction: column;
  gap: 9px;
  min-width: 0;
}}
.gl-stage-core {{
  background: linear-gradient(180deg, color-mix(in srgb, {t['blue_bg']} 70%, {t['card_bg']}) 0%, {t['card_bg']} 44%);
  border: 1.5px solid {t['core_border']};
  box-shadow: {t['core_shadow']};
}}
.gl-head {{ display: flex; align-items: center; gap: 8px; flex: none; }}
.gl-num {{
  width: 21px;
  height: 21px;
  border-radius: 4px;
  flex: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-family: ui-monospace, "SF Mono", Menlo, monospace;
  font-size: 11px;
  font-weight: 700;
  background: {t['blue_bg']};
  color: {t['blue_fg']};
  border: 1px solid {t['blue_border']};
}}
.gl-stage-title {{
  font-family: "Charter", "Iowan Old Style", "New York", "Palatino Linotype", Georgia, serif;
  font-size: 14.5px;
  font-weight: 700;
  letter-spacing: -0.015em;
  color: {t['fg']};
  white-space: nowrap;
}}
.gl-stage-cmd {{
  font-family: ui-monospace, "SF Mono", "JetBrains Mono", Menlo, monospace;
  font-size: 12.8px;
  font-weight: 700;
  color: {t['fg']};
  white-space: nowrap;
}}
.gl-cmd-sep {{ color: {t['fg_dim']}; font-weight: 500; margin: 0 2px; }}
.gl-body {{
  flex: 1;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 7px;
  min-height: 0;
}}
.gl-mini-map {{
  border-radius: 5px;
  background: {t['stage_bg']};
  border: 1px solid {t['stage_border']};
  padding: 5px 6px;
  display: flex;
  align-items: center;
  justify-content: center;
}}
.gl-status-stack {{ display: flex; flex-direction: column; gap: 5px; }}
.gl-status-row {{
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 4px 8px;
  border-radius: 4px;
  font-size: 11.2px;
  font-weight: 600;
  white-space: nowrap;
}}
.gl-dot {{ width: 6px; height: 6px; border-radius: 50%; flex: none; }}
.gl-dot-g {{ background: {t['green']}; }}
.gl-dot-a {{ background: {t['amber']}; }}
.gl-dot-b {{ background: {t['blue']}; }}
.gl-pill-g {{ background: {t['green_bg']}; border: 1px solid {t['green_border']}; color: {t['green_fg']}; }}
.gl-pill-a {{ background: {t['amber_bg']}; border: 1px solid {t['amber_border']}; color: {t['amber_fg']}; }}
.gl-pill-b {{ background: {t['blue_bg']}; border: 1px solid {t['blue_border']}; color: {t['blue_fg']}; }}

.gl-badge-row {{ display: flex; align-items: center; gap: 8px; }}
.gl-zero-badge {{
  display: inline-flex;
  align-items: center;
  padding: 2.5px 8px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
  background: {t['green_bg']};
  border: 1px solid {t['green_border']};
  color: {t['green_fg']};
  white-space: nowrap;
}}
.gl-muted-lbl {{ font-size: 11.5px; color: {t['fg_muted']}; font-weight: 500; white-space: nowrap; }}
.gl-eyebrow {{
  font-size: 9.5px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: {t['fg_dim']};
}}
.gl-q-list {{ display: flex; flex-direction: column; gap: 6px; }}
.gl-q-item {{
  border-radius: 5px;
  background: {t['surface']};
  border: 1px solid {t['surface_border']};
  padding: 7px 9px;
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 11.5px;
  font-weight: 500;
  color: {t['fg_soft']};
  white-space: nowrap;
}}
.gl-q-item-stale {{ border-color: {t['amber_border']}; }}

.gl-goal-row {{ display: flex; align-items: center; gap: 6px; }}
.gl-goal-pill {{
  flex: 1;
  padding: 5px 6px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 600;
  text-align: center;
  white-space: nowrap;
}}
.gl-goal-primary {{ background: {t['blue_bg']}; border: 1px solid {t['blue_border']}; color: {t['blue_fg']}; }}
.gl-goal-secondary {{ background: {t['surface']}; border: 1px solid {t['surface_border']}; color: {t['fg_soft']}; }}
.gl-or {{ font-size: 9.5px; font-weight: 700; letter-spacing: 0.05em; color: {t['fg_dim']}; flex: none; }}
.gl-cap-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }}
.gl-cap {{
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 8px;
  border-radius: 4px;
  background: {t['surface']};
  border: 1px solid {t['surface_border']};
  font-size: 11.2px;
  font-weight: 600;
  color: {t['fg_soft']};
  white-space: nowrap;
}}
.gl-cap svg {{ flex: none; color: {t['blue']}; }}
.gl-lock-strip {{
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 8px;
  border-radius: 4px;
  background: {t['eq_bg']};
  border: 1px solid {t['eq_border']};
  font-size: 11px;
  font-weight: 500;
  color: {t['fg_muted']};
  white-space: nowrap;
}}
.gl-lock-strip svg {{ flex: none; color: {t['green']}; }}

.gl-check-note {{
  font-size: 11.2px;
  line-height: 1.35;
  color: {t['fg_muted']};
  font-style: italic;
}}
.gl-outcomes {{ display: flex; flex-direction: column; gap: 6px; }}
.gl-outcome {{
  border-radius: 5px;
  padding: 7px 9px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}}
.gl-outcome-ok {{ background: {t['green_bg']}; border: 1px solid {t['green_border']}; }}
.gl-outcome-warn {{ background: {t['amber_bg']}; border: 1px solid {t['amber_border']}; }}
.gl-outcome-t {{ font-size: 11.4px; font-weight: 700; white-space: nowrap; }}
.gl-outcome-ok .gl-outcome-t {{ color: {t['green_fg']}; }}
.gl-outcome-warn .gl-outcome-t {{ color: {t['amber_fg']}; }}
.gl-outcome-s {{ font-size: 10.6px; color: {t['fg_muted']}; white-space: nowrap; }}

.gl-loop-track {{
  position: relative;
  height: 22px;
  flex: none;
  display: flex;
  align-items: center;
  justify-content: center;
}}
.gl-loop-track svg {{ position: absolute; inset: 0; width: 100%; height: 100%; }}
.gl-loop-label {{
  position: relative;
  z-index: 1;
  background: {t['outer_bg']};
  padding: 1.5px 11px;
  font-size: 10.8px;
  font-weight: 500;
  color: {t['fg_muted']};
  border-radius: 999px;
  border: 1px solid {t['surface_border']};
  white-space: nowrap;
}}

.gl-rail {{
  flex: none;
  background: {t['card_bg']};
  border: 1px solid {t['card_border']};
  border-radius: 6px;
  padding: 8px 12px 10px;
  display: flex;
  flex-direction: column;
  gap: 7px;
}}
.gl-rail-head {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}}
.gl-rail-title {{
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: {t['fg_muted']};
  white-space: nowrap;
}}
.gl-rail-sub {{
  font-size: 10.8px;
  color: {t['fg_dim']};
  white-space: nowrap;
}}
.gl-rail-grid {{
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 9px;
}}
.gl-chip {{
  background: {t['surface']};
  border: 1px solid {t['surface_border']};
  border-radius: 5px;
  padding: 7px 10px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}}
.gl-chip-top {{
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11.8px;
  font-weight: 650;
  color: {t['fg']};
  white-space: nowrap;
}}
.gl-chip-sub {{
  font-size: 10.8px;
  color: {t['fg_muted']};
  padding-left: 12px;
  white-space: nowrap;
}}
</style>
</head>
<body>
  <div class="gl-canvas">
    <header class="gl-header">
      <div class="gl-header-left">
        <span class="gl-title" data-no-clip>Guardrails &amp; bounded research loops</span>
        <span class="gl-div">|</span>
        <span class="gl-sub" data-no-clip>Automatic session checks, zero-token triage, and independent verification</span>
      </div>
      <span class="gl-header-tag" data-no-clip><span class="gl-tag-dot"></span>Plain text · Hard limits</span>
    </header>

    <main class="gl-top-band">
      <section class="gl-stage" data-diagram-card="stage-map">
        <div class="gl-head">
          <span class="gl-num">1</span>
          <span class="gl-stage-title" data-no-clip>Knowledge Map</span>
        </div>
        <div class="gl-body">
          <div class="gl-mini-map">{mini_map_svg}</div>
          <div class="gl-status-stack">
            <div class="gl-status-row gl-pill-g" data-no-clip><span class="gl-dot gl-dot-g"></span>4 Accepted</div>
            <div class="gl-status-row gl-pill-a" data-no-clip><span class="gl-dot gl-dot-a"></span>1 Stale · Waiting on</div>
            <div class="gl-status-row gl-pill-b" data-no-clip><span class="gl-dot gl-dot-b"></span>1 Open Question</div>
          </div>
        </div>
      </section>

      <div class="gl-conn">{arrow_quiet}</div>

      <section class="gl-stage" data-diagram-card="stage-frontier">
        <div class="gl-head">
          <span class="gl-num">2</span>
          <span class="gl-stage-cmd" data-no-clip>lemmata frontier</span>
        </div>
        <div class="gl-body">
          <div class="gl-badge-row">
            <span class="gl-zero-badge" data-no-clip>0 tokens</span>
            <span class="gl-muted-lbl" data-no-clip>Next priority work</span>
          </div>
          <p class="gl-check-note">Deterministic priority from graph state on disk.</p>
          <div class="gl-q-list">
            <span class="gl-eyebrow" data-no-clip>Queued from disk</span>
            <div class="gl-q-item gl-q-item-stale" data-no-clip>
              <span class="gl-dot gl-dot-a"></span>
              <span>Re-check stale gap scaling</span>
            </div>
            <div class="gl-q-item" data-no-clip>
              <span class="gl-dot gl-dot-b"></span>
              <span>Test &#x03BB;<sup>1/3</sup> strong coupling</span>
            </div>
          </div>
        </div>
      </section>

      <div class="gl-conn">{arrow_active}</div>

      <section class="gl-stage gl-stage-core" data-diagram-card="stage-run">
        <div class="gl-head">
          <span class="gl-num">3</span>
          <span class="gl-stage-cmd" data-no-clip>lemmata step<span class="gl-cmd-sep">/</span>run</span>
        </div>
        <div class="gl-body">
          <div class="gl-goal-row">
            <span class="gl-goal-pill gl-goal-primary" data-no-clip>Verify core claims</span>
            <span class="gl-or">OR</span>
            <span class="gl-goal-pill gl-goal-secondary" data-no-clip>Explore question</span>
          </div>
          <div class="gl-cap-grid">
            <div class="gl-cap" data-no-clip>{icon_steps}<span>Max steps</span></div>
            <div class="gl-cap" data-no-clip>{icon_clock}<span>Max time</span></div>
            <div class="gl-cap" data-no-clip>{icon_stop}<span>Max failures</span></div>
            <div class="gl-cap" data-no-clip>{icon_cluster}<span>Max Slurm jobs</span></div>
          </div>
          <div class="gl-lock-strip" data-no-clip>
            {icon_lock}
            <span>Stops automatically on any budget limit</span>
          </div>
        </div>
      </section>

      <div class="gl-conn">{arrow_active}</div>

      <section class="gl-stage" data-diagram-card="stage-check">
        <div class="gl-head">
          <span class="gl-num">4</span>
          <span class="gl-stage-title" data-no-clip>Fresh Read-Only Check</span>
        </div>
        <div class="gl-body">
          <p class="gl-check-note">Reads workspace files only. Never sees worker chat.</p>
          <div class="gl-outcomes">
            <div class="gl-outcome gl-outcome-ok" data-diagram-card="outcome-verified">
              <span class="gl-outcome-t" data-no-clip>Accepted · Cross-check clean &#x2713;</span>
              <span class="gl-outcome-s" data-no-clip>Files back up claim</span>
            </div>
            <div class="gl-outcome gl-outcome-warn" data-diagram-card="outcome-draft">
              <span class="gl-outcome-t" data-no-clip>Draft claim / Proposed Change</span>
              <span class="gl-outcome-s" data-no-clip>Missing checks or protected note</span>
            </div>
          </div>
        </div>
      </section>
    </main>

    <div class="gl-loop-track">
      {loop_return_svg}
      <span class="gl-loop-label" data-no-clip>Updates Knowledge Map for next bounded step</span>
    </div>

    <footer class="gl-rail" data-diagram-card="guardrails-rail">
      <div class="gl-rail-head">
        <span class="gl-rail-title" data-no-clip>Always-on guardrails</span>
        <span class="gl-rail-sub" data-no-clip>Active in every interactive &amp; unattended session</span>
      </div>
      <div class="gl-rail-grid">
        <div class="gl-chip" data-diagram-card="rail-units">
          <span class="gl-chip-top" data-no-clip><span class="gl-dot gl-dot-g"></span>Units &amp; dead ends</span>
          <span class="gl-chip-sub" data-no-clip>Checked pre-run</span>
        </div>
        <div class="gl-chip" data-diagram-card="rail-numerics">
          <span class="gl-chip-top" data-no-clip><span class="gl-dot gl-dot-g"></span>Numerical checks</span>
          <span class="gl-chip-sub" data-no-clip>NaN, Hermiticity, cutoffs</span>
        </div>
        <div class="gl-chip" data-diagram-card="rail-locks">
          <span class="gl-chip-top" data-no-clip><span class="gl-dot gl-dot-b"></span>Contract &amp; data locks</span>
          <span class="gl-chip-sub" data-no-clip>Read-only contracts, safe .h5</span>
        </div>
        <div class="gl-chip" data-diagram-card="rail-ownership">
          <span class="gl-chip-top" data-no-clip><span class="gl-dot gl-dot-a"></span>Human ownership</span>
          <span class="gl-chip-sub" data-no-clip>Draft direct · Proposed Change</span>
        </div>
      </div>
    </footer>
  </div>
</body>
</html>
"""


def _render_how_it_works_html(spec: DiagramSpec, tokens_css: str) -> str:
    t = _hero_theme_vars(spec.theme)
    arrow_active = _svg_arrow_right(26, "--edge-active")
    arrow_quiet = _svg_arrow_right(26, "--edge-quiet")
    return f"""<!doctype html>
<html lang="en" data-theme="{spec.theme}">
<head>
<meta charset="utf-8" />
<title>How Lemmata works</title>
<style>
{tokens_css}
*, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body {{
  width: {spec.viewport_width}px;
  height: {spec.viewport_height}px;
  overflow: hidden;
  background: {t['outer_bg']};
  color: {t['fg']};
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", system-ui, sans-serif;
  -webkit-font-smoothing: antialiased;
}}
.mono {{ font-family: ui-monospace, "SF Mono", "JetBrains Mono", Menlo, monospace; font-variant-numeric: tabular-nums; }}
.hw-canvas {{
  width: 100%;
  height: 100%;
  padding: 16px 20px 15px;
  display: flex;
  flex-direction: column;
  gap: 11px;
}}
.hw-header {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  flex: none;
  padding: 0 2px;
}}
.hw-header-left {{ display: flex; align-items: baseline; gap: 10px; min-width: 0; }}
.hw-title {{
  font-family: "Charter", "Iowan Old Style", "New York", "Palatino Linotype", Georgia, serif;
  font-size: 19px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: {t['fg']};
  white-space: nowrap;
}}
.hw-div {{ color: {t['surface_border']}; }}
.hw-sub {{ font-size: 13px; color: {t['fg_muted']}; white-space: nowrap; }}
.hw-header-tag {{
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 3.5px 10px;
  border-radius: 4px;
  background: {t['card_bg']};
  border: 1px solid {t['surface_border']};
  color: {t['fg_soft']};
  font-size: 11.5px;
  font-weight: 500;
  white-space: nowrap;
}}
.hw-tag-dot {{ width: 6px; height: 6px; border-radius: 50%; background: {t['blue']}; flex: none; }}

.hw-flow {{
  flex: 1;
  display: grid;
  grid-template-columns: 1fr 28px 1.06fr 28px 1fr;
  align-items: stretch;
  min-height: 0;
}}
.hw-conn {{ display: flex; align-items: center; justify-content: center; }}
.hw-card {{
  background: {t['card_bg']};
  border: 1px solid {t['card_border']};
  border-radius: 6px;
  padding: 13px 15px 13px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 10px;
  min-width: 0;
}}
.hw-card-core {{
  background: linear-gradient(180deg, color-mix(in srgb, {t['blue_bg']} 70%, {t['card_bg']}) 0%, {t['card_bg']} 44%);
  border: 1.5px solid {t['core_border']};
  box-shadow: {t['core_shadow']};
}}
.hw-head {{ display: flex; align-items: flex-start; gap: 9px; }}
.hw-num {{
  width: 22px;
  height: 22px;
  border-radius: 4px;
  flex: none;
  margin-top: 1px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-family: ui-monospace, "SF Mono", Menlo, monospace;
  font-size: 11.2px;
  font-weight: 700;
  background: {t['blue_bg']};
  color: {t['blue_fg']};
  border: 1px solid {t['blue_border']};
}}
.hw-head-text {{ display: flex; flex-direction: column; gap: 2px; min-width: 0; }}
.hw-card-title {{
  font-family: "Charter", "Iowan Old Style", "New York", "Palatino Linotype", Georgia, serif;
  font-size: 15.5px;
  font-weight: 700;
  letter-spacing: -0.015em;
  color: {t['fg']};
  white-space: nowrap;
}}
.hw-card-sub {{
  font-size: 11.5px;
  color: {t['fg_muted']};
  white-space: nowrap;
}}
.hw-items {{
  display: flex;
  flex-direction: column;
  gap: 6px;
}}
.hw-item {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 6px 9px;
  border-radius: 5px;
  background: {t['surface']};
  border: 1px solid {t['surface_border']};
  font-size: 11.5px;
  color: {t['fg_soft']};
  min-width: 0;
}}
.hw-item-left {{
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-weight: 600;
  color: {t['fg']};
  white-space: nowrap;
}}
.hw-item-right {{
  font-size: 10.6px;
  color: {t['fg_muted']};
  white-space: nowrap;
}}
.hw-dot {{ width: 6px; height: 6px; border-radius: 50%; flex: none; }}
.hw-dot-b {{ background: {t['blue']}; }}
.hw-dot-g {{ background: {t['green']}; }}
.hw-dot-a {{ background: {t['amber']}; }}
.hw-foot-row {{
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: nowrap;
}}
.hw-pill {{
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 8px;
  border-radius: 4px;
  font-size: 10.8px;
  font-weight: 600;
  white-space: nowrap;
}}
.hw-pill-b {{ background: {t['blue_bg']}; border: 1px solid {t['blue_border']}; color: {t['blue_fg']}; }}
.hw-pill-g {{ background: {t['green_bg']}; border: 1px solid {t['green_border']}; color: {t['green_fg']}; }}
.hw-pill-a {{ background: {t['amber_bg']}; border: 1px solid {t['amber_border']}; color: {t['amber_fg']}; }}
.hw-pill-n {{ background: {t['eq_bg']}; border: 1px solid {t['eq_border']}; color: {t['fg_muted']}; }}

.hw-strip {{
  flex: none;
  background: {t['card_bg']};
  border: 1px solid {t['card_border']};
  border-radius: 6px;
  padding: 8px 14px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}}
.hw-strip-group {{
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 11.5px;
  color: {t['fg_soft']};
  white-space: nowrap;
}}
.hw-strip-badge {{
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2.5px 8px;
  border-radius: 4px;
  font-size: 10.8px;
  font-weight: 700;
  background: {t['blue_bg']};
  border: 1px solid {t['blue_border']};
  color: {t['blue_fg']};
  white-space: nowrap;
}}
.hw-strip-badge-muted {{
  background: {t['surface']};
  border: 1px solid {t['surface_border']};
  color: {t['fg_muted']};
}}
</style>
</head>
<body>
  <div class="hw-canvas">
    <header class="hw-header">
      <div class="hw-header-left">
        <span class="hw-title" data-no-clip>How Lemmata works</span>
        <span class="hw-div">|</span>
        <span class="hw-sub" data-no-clip>Research stays in physics while background curation builds the Knowledge Map</span>
      </div>
      <span class="hw-header-tag" data-no-clip><span class="hw-tag-dot"></span>Plain Git · Human sign-off</span>
    </header>

    <main class="hw-flow">
      <section class="hw-card" data-diagram-card="hw-researcher">
        <div class="hw-head">
          <span class="hw-num">1</span>
          <div class="hw-head-text">
            <span class="hw-card-title" data-no-clip>Researcher</span>
            <span class="hw-card-sub" data-no-clip>Focused on physics, code, and checks</span>
          </div>
        </div>
        <div class="hw-items">
          <div class="hw-item" data-no-clip>
            <span class="hw-item-left"><span class="hw-dot hw-dot-b"></span>Tracked runs &amp; checks</span>
            <span class="hw-item-right mono">lemmata track</span>
          </div>
          <div class="hw-item" data-no-clip>
            <span class="hw-item-left"><span class="hw-dot hw-dot-g"></span>Free-form Lab Notes</span>
            <span class="hw-item-right mono">lemmata/notes/</span>
          </div>
          <div class="hw-item" data-no-clip>
            <span class="hw-item-left"><span class="hw-dot hw-dot-a"></span>Ruled-out regimes</span>
            <span class="hw-item-right mono">BACKTRACKS.md</span>
          </div>
        </div>
        <div class="hw-foot-row">
          <span class="hw-pill hw-pill-n" data-no-clip>No inline graph bookkeeping</span>
        </div>
      </section>

      <div class="hw-conn">{arrow_active}</div>

      <section class="hw-card hw-card-core" data-diagram-card="hw-curator">
        <div class="hw-head">
          <span class="hw-num">2</span>
          <div class="hw-head-text">
            <span class="hw-card-title" data-no-clip>Background Curator</span>
            <span class="hw-card-sub" data-no-clip>Non-blocking · Read-only on code &amp; data</span>
          </div>
        </div>
        <div class="hw-items">
          <div class="hw-item" data-no-clip>
            <span class="hw-item-left"><span class="hw-dot hw-dot-b"></span>Reads notes, runs &amp; receipts</span>
            <span class="hw-item-right">At milestones</span>
          </div>
          <div class="hw-item" data-no-clip>
            <span class="hw-item-left"><span class="hw-dot hw-dot-g"></span>Writes Knowledge Map slides</span>
            <span class="hw-item-right mono">lemmata/claims/</span>
          </div>
          <div class="hw-item" data-no-clip>
            <span class="hw-item-left"><span class="hw-dot hw-dot-a"></span>Protects accepted claims</span>
            <span class="hw-item-right">Proposed Change</span>
          </div>
        </div>
        <div class="hw-foot-row">
          <span class="hw-pill hw-pill-b" data-no-clip>Atomic slides &amp; causal links</span>
          <span class="hw-pill hw-pill-n" data-no-clip>Zero solver edits</span>
        </div>
      </section>

      <div class="hw-conn">{arrow_quiet}</div>

      <section class="hw-card" data-diagram-card="hw-human">
        <div class="hw-head">
          <span class="hw-num">3</span>
          <div class="hw-head-text">
            <span class="hw-card-title" data-no-clip>Human Review</span>
            <span class="hw-card-sub" data-no-clip>Read, cross-check, and steer</span>
          </div>
        </div>
        <div class="hw-items">
          <div class="hw-item" data-no-clip>
            <span class="hw-item-left"><span class="hw-dot hw-dot-b"></span>Inspect slides &amp; Lab Notes</span>
            <span class="hw-item-right">VS Code · Browser</span>
          </div>
          <div class="hw-item" data-no-clip>
            <span class="hw-item-left"><span class="hw-dot hw-dot-g"></span>Run fresh read-only checks</span>
            <span class="hw-item-right">Clean / Discrepancy</span>
          </div>
          <div class="hw-item" data-no-clip>
            <span class="hw-item-left"><span class="hw-dot hw-dot-a"></span>Approve or revert updates</span>
            <span class="hw-item-right">One-click undo</span>
          </div>
        </div>
        <div class="hw-foot-row">
          <span class="hw-pill hw-pill-g" data-no-clip>Accepted &#x2713;</span>
          <span class="hw-pill hw-pill-a" data-no-clip>Proposed Change</span>
        </div>
      </section>
    </main>

    <footer class="hw-strip" data-diagram-card="hw-plugins-strip">
      <div class="hw-strip-group" data-no-clip>
        <span class="hw-strip-badge">Acpira &amp; Antigravity plugins</span>
        <span>Automatic safety checks, Lab-Note memory, and background curation</span>
      </div>
      <div class="hw-strip-group" data-no-clip>
        <span class="hw-strip-badge hw-strip-badge-muted">Any MCP client</span>
        <span>Claude Code, Codex, Cursor, OpenCode</span>
      </div>
    </footer>
  </div>
</body>
</html>
"""


def _render_diagram_html(spec: DiagramSpec, tokens_css: str) -> str:
    if spec.kind == "hero":
        return _render_hero_showcase_html(spec)
    if spec.kind == "how_it_works":
        return _render_how_it_works_html(spec, tokens_css)
    return _render_guardrails_loop_html(spec, tokens_css)


def _capture_diagram(
    page: Page,
    spec: DiagramSpec,
    out_dir: Path,
    *,
    tokens_css: str,
) -> DiagramCaptureResult:
    console_errs, page_errs, failed_reqs = _attach_page_monitors(page)
    page.set_content(_render_diagram_html(spec, tokens_css), wait_until="load")
    _wait_for_render_settled(page)
    audit = dict(page.evaluate(DIAGRAM_AUDIT_JS))

    errors: list[str] = []
    if console_errs:
        errors.append(f"console errors: {console_errs}")
    if page_errs:
        errors.append(f"page errors: {page_errs}")
    if failed_reqs:
        errors.append(f"failed requests: {failed_reqs}")
    if audit.get("theme") != spec.theme:
        errors.append(f"expected data-theme={spec.theme!r}, got {audit.get('theme')!r}")

    visible_texts = [str(t) for t in audit.get("visibleTexts", [])]
    raw_leaks = find_raw_latex_leaks(visible_texts)
    if raw_leaks:
        errors.append(f"raw LaTeX leaks: {raw_leaks[:5]}")

    joined_text = "\n".join(visible_texts)
    for forbidden in ("/Users/", "/home/", "/var/folders/"):
        if forbidden in joined_text:
            errors.append(f"host path leak {forbidden!r} in diagram DOM")
    jargon_hits = sorted(set(FORBIDDEN_DIAGRAM_JARGON_RE.findall(joined_text)))
    if jargon_hits:
        errors.append(f"forbidden internal jargon in diagram DOM: {jargon_hits}")
    if spec.kind in {"guardrails", "how_it_works"}:
        if FORBIDDEN_DIAGRAM_DASH_RE.search(joined_text):
            errors.append(f"forbidden em/en dash found in {spec.kind} diagram DOM")
        if ":" in joined_text:
            errors.append(f"forbidden colon found in {spec.kind} diagram DOM")

    overlaps = list(audit.get("cardOverlaps", []))
    if overlaps:
        errors.append(f"overlapping diagram cards: {overlaps[:4]}")

    clipped = list(audit.get("clipped", []))
    if clipped:
        errors.append(f"clipped diagram elements: {clipped[:4]}")

    out_of_bounds = list(audit.get("outOfBounds", []))
    if out_of_bounds:
        errors.append(f"elements overflowing parent card: {out_of_bounds[:4]}")

    if int(audit.get("scrollWidth", 0)) > int(audit.get("viewportWidth", 0)) + 1:
        errors.append(
            f"horizontal overflow: scrollWidth={audit.get('scrollWidth')} > viewportWidth={audit.get('viewportWidth')}"
        )
    if int(audit.get("scrollHeight", 0)) > int(audit.get("viewportHeight", 0)) + 1:
        errors.append(
            f"vertical overflow: scrollHeight={audit.get('scrollHeight')} > viewportHeight={audit.get('viewportHeight')}"
        )

    if errors:
        raise RuntimeError(f"Diagram audit failed for {spec.filename}: " + "; ".join(errors))

    dest = out_dir / spec.filename
    size_bytes = _atomic_screenshot(page, dest)
    with Image.open(dest) as img:
        width, height = img.size
    return DiagramCaptureResult(
        path=dest,
        size_bytes=size_bytes,
        width=width,
        height=height,
        theme=str(audit.get("theme", "")),
        kind=spec.kind,
    )


def _inject_demo_cursor(page: Page, theme: Literal["dark", "light"]) -> None:
    fill = "#f8fafc" if theme == "dark" else "#0f172a"
    stroke = "#0f172a" if theme == "dark" else "#ffffff"
    ring = "#60a5fa" if theme == "dark" else "#2563eb"
    banner_bg = "#16191f" if theme == "dark" else "#f6f8fb"
    banner_border = "#2d333f" if theme == "dark" else "#d8e0ea"
    banner_fg = "#e6ebf3" if theme == "dark" else "#16202e"
    banner_muted = "#94a3b8" if theme == "dark" else "#64748b"
    pill_bg = "rgba(96, 165, 250, 0.16)" if theme == "dark" else "rgba(37, 99, 235, 0.10)"
    pill_border = "rgba(96, 165, 250, 0.40)" if theme == "dark" else "rgba(37, 99, 235, 0.28)"
    pill_fg = "#93c5fd" if theme == "dark" else "#1d4ed8"
    page.evaluate(
        """({ fill, stroke, ring, bannerBg, bannerBorder, bannerFg, bannerMuted, pillBg, pillBorder, pillFg }) => {
            let style = document.getElementById('lemmata-demo-layout-style');
            if (style) style.remove();
            style = document.createElement('style');
            style.id = 'lemmata-demo-layout-style';
            style.textContent = `
                html, body {
                    margin: 0 !important;
                    padding: 0 !important;
                    overflow: hidden !important;
                }
                #root {
                    height: calc(100vh - 38px) !important;
                    max-height: calc(100vh - 38px) !important;
                    overflow: hidden !important;
                }
            `;
            document.head.appendChild(style);

            for (const id of ['lemmata-demo-spotlight', 'lemmata-demo-banner', 'lemmata-demo-cursor']) {
                const old = document.getElementById(id);
                if (old) old.remove();
            }

            const spot = document.createElement('div');
            spot.id = 'lemmata-demo-spotlight';
            spot.style.cssText = `
                position: fixed;
                left: 0px;
                top: 0px;
                width: 0px;
                height: 0px;
                border-radius: 8px;
                border: 2px solid ${ring};
                box-shadow: 0 0 0 4px ${ring}2b;
                pointer-events: none;
                z-index: 2147483645;
                display: none;
                box-sizing: border-box;
            `;
            document.body.appendChild(spot);

            const banner = document.createElement('div');
            banner.id = 'lemmata-demo-banner';
            banner.style.cssText = `
                position: fixed;
                left: 0;
                right: 0;
                bottom: 0;
                height: 38px;
                background: ${bannerBg};
                border-top: 1px solid ${bannerBorder};
                display: flex;
                align-items: center;
                justify-content: space-between;
                padding: 0 16px;
                box-sizing: border-box;
                z-index: 2147483646;
                pointer-events: none;
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            `;
            banner.innerHTML = `
                <div id="lemmata-demo-progress" style="
                    position: absolute;
                    left: 0;
                    top: -1px;
                    height: 2px;
                    width: 0%;
                    background: ${ring};
                "></div>
                <div style="display:flex; align-items:center; gap:10px; min-width:0;">
                    <span id="lemmata-demo-step-pill" style="
                        display: inline-flex;
                        align-items: center;
                        padding: 2px 8px;
                        border-radius: 4px;
                        font-size: 11px;
                        font-weight: 600;
                        letter-spacing: 0.04em;
                        background: ${pillBg};
                        border: 1px solid ${pillBorder};
                        color: ${pillFg};
                        white-space: nowrap;
                    ">STEP 1 / 3</span>
                    <span id="lemmata-demo-step-text" style="
                        font-size: 13px;
                        font-weight: 500;
                        color: ${bannerFg};
                        white-space: nowrap;
                        overflow: hidden;
                        text-overflow: ellipsis;
                    "></span>
                </div>
                <div id="lemmata-demo-dots" style="display:flex; align-items:center; gap:6px; flex-shrink:0;">
                    <span data-dot="1" style="width:7px; height:7px; border-radius:50%; background:${ring};"></span>
                    <span data-dot="2" style="width:7px; height:7px; border-radius:50%; background:${bannerMuted}; opacity:0.35;"></span>
                    <span data-dot="3" style="width:7px; height:7px; border-radius:50%; background:${bannerMuted}; opacity:0.35;"></span>
                </div>
            `;
            document.body.appendChild(banner);

            const root = document.createElement('div');
            root.id = 'lemmata-demo-cursor';
            root.style.position = 'fixed';
            root.style.left = '0px';
            root.style.top = '0px';
            root.style.zIndex = '2147483647';
            root.style.pointerEvents = 'none';
            root.style.display = 'none';
            root.innerHTML = `
                <div id="lemmata-demo-ripple" style="
                    position: absolute;
                    left: -13px;
                    top: -13px;
                    width: 26px;
                    height: 26px;
                    border-radius: 50%;
                    border: 2.5px solid ${ring};
                    background: ${ring}30;
                    display: none;
                "></div>
                <div id="lemmata-demo-ripple-outer" style="
                    position: absolute;
                    left: -18px;
                    top: -18px;
                    width: 36px;
                    height: 36px;
                    border-radius: 50%;
                    border: 2px solid ${ring};
                    background: transparent;
                    display: none;
                "></div>
                <svg id="lemmata-demo-arrow" width="21" height="25" viewBox="0 0 18 22" style="
                    position: absolute;
                    left: -2px;
                    top: -2px;
                    transform-origin: 2px 2px;
                    filter: drop-shadow(0 2px 3.5px rgba(0, 0, 0, 0.42));
                " aria-hidden="true">
                    <path d="M2 1.5 L2 17.5 L6.2 13.6 L9.3 20 L11.8 18.8 L8.7 12.4 L14.8 12.4 Z"
                          fill="${fill}" stroke="${stroke}" stroke-width="1.4" stroke-linejoin="round" />
                </svg>
            `;
            document.body.appendChild(root);
        }""",
        {
            "fill": fill,
            "stroke": stroke,
            "ring": ring,
            "bannerBg": banner_bg,
            "bannerBorder": banner_border,
            "bannerFg": banner_fg,
            "bannerMuted": banner_muted,
            "pillBg": pill_bg,
            "pillBorder": pill_border,
            "pillFg": pill_fg,
        },
    )


def _set_demo_step(
    page: Page,
    step: int,
    total: int,
    caption: str,
    *,
    progress: float = 0.0,
    theme: Literal["dark", "light"] = "light",
) -> None:
    ring = "#60a5fa" if theme == "dark" else "#2563eb"
    muted = "#94a3b8" if theme == "dark" else "#64748b"
    pct = max(0.0, min(100.0, progress * 100.0))
    page.evaluate(
        """({ step, total, caption, pct, ring, muted }) => {
            const pill = document.getElementById('lemmata-demo-step-pill');
            if (pill) pill.textContent = `STEP ${step} / ${total}`;
            const txt = document.getElementById('lemmata-demo-step-text');
            if (txt) txt.textContent = caption;
            const prog = document.getElementById('lemmata-demo-progress');
            if (prog) prog.style.width = `${pct.toFixed(1)}%`;
            const dotsHost = document.getElementById('lemmata-demo-dots');
            if (dotsHost) {
                dotsHost.innerHTML = '';
                for (let idx = 1; idx <= total; idx += 1) {
                    const dot = document.createElement('span');
                    const active = idx === step;
                    dot.setAttribute('data-dot', String(idx));
                    dot.style.cssText = `
                        display: inline-block;
                        height: 7px;
                        width: ${active ? '18px' : '7px'};
                        border-radius: 999px;
                        background: ${active ? ring : muted};
                        opacity: ${active ? '1' : '0.32'};
                    `;
                    dotsHost.appendChild(dot);
                }
            }
        }""",
        {"step": step, "total": total, "caption": caption, "pct": pct, "ring": ring, "muted": muted},
    )


def _set_demo_spotlight(
    page: Page,
    box: dict[str, float] | None = None,
    *,
    pad: float = 4.0,
    radius: float = 8.0,
) -> None:
    page.evaluate(
        """({ box, pad, radius }) => {
            const spot = document.getElementById('lemmata-demo-spotlight');
            if (!spot) return;
            if (!box) {
                spot.style.display = 'none';
                return;
            }
            spot.style.display = 'block';
            spot.style.left = `${Math.round(box.x - pad)}px`;
            spot.style.top = `${Math.round(box.y - pad)}px`;
            spot.style.width = `${Math.round(box.width + pad * 2)}px`;
            spot.style.height = `${Math.round(box.height + pad * 2)}px`;
            spot.style.borderRadius = `${radius}px`;
        }""",
        {"box": box, "pad": pad, "radius": radius},
    )


def _set_demo_cursor(
    page: Page,
    x: float = 0.0,
    y: float = 0.0,
    *,
    visible: bool,
    ripple_scale: float = 0.0,
    pressed: bool = False,
    opacity: float = 1.0,
) -> None:
    page.evaluate(
        """({ x, y, visible, rippleScale, pressed, opacity }) => {
            const root = document.getElementById('lemmata-demo-cursor');
            if (!root) return;
            root.style.display = visible ? 'block' : 'none';
            if (visible) {
                root.style.transform = `translate(${Math.round(x)}px, ${Math.round(y)}px)`;
                root.style.opacity = String(opacity);
            }
            const arrow = document.getElementById('lemmata-demo-arrow');
            if (arrow) {
                arrow.style.transform = pressed ? 'scale(0.84)' : 'scale(1)';
            }
            const ring = document.getElementById('lemmata-demo-ripple');
            const outer = document.getElementById('lemmata-demo-ripple-outer');
            if (ring) {
                if (visible && rippleScale > 0) {
                    const size = Math.round(24 * rippleScale);
                    const half = Math.round(size / 2);
                    ring.style.display = 'block';
                    ring.style.width = `${size}px`;
                    ring.style.height = `${size}px`;
                    ring.style.left = `${-half}px`;
                    ring.style.top = `${-half}px`;
                    ring.style.opacity = String(Math.max(0.18, 1.15 - 0.50 * rippleScale));
                } else {
                    ring.style.display = 'none';
                }
            }
            if (outer) {
                if (visible && rippleScale >= 1.0) {
                    const oSize = Math.round(34 * rippleScale);
                    const oHalf = Math.round(oSize / 2);
                    outer.style.display = 'block';
                    outer.style.width = `${oSize}px`;
                    outer.style.height = `${oSize}px`;
                    outer.style.left = `${-oHalf}px`;
                    outer.style.top = `${-oHalf}px`;
                    outer.style.opacity = String(Math.max(0.12, 1.05 - 0.52 * rippleScale));
                } else {
                    outer.style.display = 'none';
                }
            }
        }""",
        {
            "x": x,
            "y": y,
            "visible": visible,
            "rippleScale": ripple_scale,
            "pressed": pressed,
            "opacity": opacity,
        },
    )


def _locator_box(page: Page, selector: str, *, use_last: bool = False) -> dict[str, float]:
    loc = page.locator(selector).last if use_last else page.locator(selector).first
    box = loc.bounding_box(timeout=5000)
    if box is None:
        raise RuntimeError(f"Could not determine bounding box for selector: {selector}")
    return {
        "x": float(box["x"]),
        "y": float(box["y"]),
        "width": float(box["width"]),
        "height": float(box["height"]),
    }


def _box_center(box: dict[str, float]) -> tuple[float, float]:
    return (box["x"] + box["width"] / 2.0, box["y"] + box["height"] / 2.0)


def _ease_in_out_cubic(t: float) -> float:
    return 4 * t * t * t if t < 0.5 else 1 - ((-2 * t + 2) ** 3) / 2


def _glide_demo_cursor(
    page: Page,
    snap_fn: Callable[[int, str | None], None],
    start: tuple[float, float],
    end: tuple[float, float],
    *,
    steps: int = 9,
    frame_ms: int = 50,
    arc_px: float = -16.0,
) -> tuple[float, float]:
    sx, sy = start
    ex, ey = end
    for i in range(1, steps + 1):
        t = _ease_in_out_cubic(i / steps)
        arc = math.sin(math.pi * (i / steps)) * arc_px
        cx = sx + (ex - sx) * t
        cy = sy + (ey - sy) * t + arc
        _set_demo_cursor(page, cx, cy, visible=True)
        snap_fn(frame_ms, None)
    return end


def _click_ripple_frames(
    page: Page,
    snap_fn: Callable[[int, str | None], None],
    pos: tuple[float, float],
    target_box: dict[str, float] | None = None,
    *,
    dwell_ms: int = 260,
) -> None:
    if target_box is not None:
        _set_demo_spotlight(page, target_box)
    _set_demo_cursor(page, pos[0], pos[1], visible=True, ripple_scale=0.0, pressed=False)
    snap_fn(dwell_ms, None)
    # Physical click press + bold expanding double concentric ripple so every transition reads unmistakably as a click.
    for scale, is_pressed in ((0.72, True), (1.15, True), (1.55, False), (1.92, False)):
        _set_demo_cursor(page, pos[0], pos[1], visible=True, ripple_scale=scale, pressed=is_pressed)
        snap_fn(65, None)
    _set_demo_spotlight(page, None)
    _set_demo_cursor(page, pos[0], pos[1], visible=True, ripple_scale=0.0, pressed=False)


def _smooth_scroll(
    page: Page,
    snap_fn: Callable[[int, str | None], None],
    selector: str,
    target_scroll_top: float,
    *,
    steps: int = 6,
    frame_ms: int = 55,
) -> None:
    start_top = float(
        page.evaluate(
            "(sel) => { const el = document.querySelector(sel); return el ? el.scrollTop : 0; }",
            selector,
        )
    )
    if abs(target_scroll_top - start_top) < 2.0:
        return
    for i in range(1, steps + 1):
        t = _ease_in_out_cubic(i / steps)
        val = start_top + (target_scroll_top - start_top) * t
        page.evaluate(
            "({ sel, top }) => { const el = document.querySelector(sel); if (el) el.scrollTop = top; }",
            {"sel": selector, "top": val},
        )
        page.wait_for_timeout(15)
        snap_fn(frame_ms, None)


def _audit_gif_beat(
    page: Page,
    beat_label: str,
    theme: str,
    console_errs: list[str],
    page_errs: list[str],
    failed_reqs: list[str],
) -> None:
    _wait_for_render_settled(page)
    audit = dict(page.evaluate(VISIBLE_TEXT_AUDIT_JS))
    errors: list[str] = []
    if console_errs:
        errors.append(f"console errors: {console_errs}")
    if page_errs:
        errors.append(f"page errors: {page_errs}")
    if failed_reqs:
        errors.append(f"failed requests: {failed_reqs}")
    if audit.get("theme") != theme:
        errors.append(f"expected theme={theme!r}, got {audit.get('theme')!r}")
    if int(audit.get("navTabsCount", -1)) != 0:
        errors.append(f"unexpected standalone nav tabs: {audit.get('navTabsCount')}")
    visible_texts = [str(t) for t in audit.get("visibleTexts", [])]
    raw_leaks = find_raw_latex_leaks(visible_texts)
    if raw_leaks:
        errors.append(f"raw LaTeX leaks: {raw_leaks[:4]}")
    joined = "\n".join(visible_texts)
    for forbidden in ("/Users/", "/home/", "/var/folders/"):
        if forbidden in joined:
            errors.append(f"host path leak {forbidden!r}")
    if re.search(r"\bKG\b", joined):
        errors.append("forbidden uppercase 'KG' in visible DOM")
    images = list(audit.get("images", []))
    broken = [img for img in images if not (img.get("complete") and int(img.get("naturalWidth", 0)) > 0)]
    if broken:
        errors.append(f"broken images: {broken}")
    overlaps = list(audit.get("cardOverlaps", []))
    if overlaps:
        errors.append(f"overlapping claim cards: {overlaps[:3]}")
    if errors:
        raise RuntimeError(f"GIF beat audit failed ({beat_label}): " + "; ".join(errors))


def _encode_gif_ffmpeg(
    frames: Sequence[tuple[Path, int]],
    out_path: Path,
) -> tuple[int, int, int]:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise FileNotFoundError("ffmpeg executable is required to encode documentation GIFs.")
    if not frames:
        raise ValueError("Cannot encode GIF from empty frame list.")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="lemmata-gif-enc-") as td:
        work = Path(td)
        concat_path = work / "frames.txt"
        palette_path = work / "palette.png"
        tmp_gif = out_path.with_name(f".{out_path.name}.{os.getpid()}.tmp.gif")

        lines: list[str] = []
        for frame_path, dur_ms in frames:
            escaped = str(frame_path.resolve()).replace("'", "'\\''")
            lines.append(f"file '{escaped}'")
            lines.append(f"duration {dur_ms / 1000.0:.3f}")
        last_escaped = str(frames[-1][0].resolve()).replace("'", "'\\''")
        lines.append(f"file '{last_escaped}'")
        concat_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        try:
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    str(concat_path),
                    "-vf",
                    "palettegen=max_colors=128:stats_mode=diff",
                    str(palette_path),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    str(concat_path),
                    "-i",
                    str(palette_path),
                    "-lavfi",
                    "paletteuse=dither=sierra2_4a:diff_mode=rectangle",
                    "-loop",
                    "0",
                    str(tmp_gif),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            os.replace(tmp_gif, out_path)
        finally:
            if tmp_gif.exists():
                tmp_gif.unlink(missing_ok=True)

    size_bytes = out_path.stat().st_size
    if size_bytes > GIF_MAX_BYTES:
        raise RuntimeError(
            f"Encoded GIF {out_path.name} is {size_bytes:,} bytes, exceeding {GIF_MAX_BYTES:,} byte budget."
        )
    with Image.open(out_path) as img:
        width, height = img.size
    return size_bytes, width, height


def _mount_vscode_preview(
    page: Page,
    base_url: str,
    *,
    tab: Literal["knowledge", "compute"],
    theme: Literal["dark", "light"],
    workbench_js: bytes,
    workbench_css: bytes,
) -> tuple[list[str], list[str], list[str]]:
    console_errs, page_errs, failed_reqs = _attach_page_monitors(page)
    preview_html = _render_vscode_preview_html(
        ScreenshotSpec(filename="gif.png", tab=tab, theme=theme)
    )

    page.route(
        f"{base_url}/vscode-preview",
        lambda route: route.fulfill(
            status=200, content_type="text/html; charset=utf-8", body=preview_html
        ),
    )
    page.route(
        f"{base_url}/assets/workbench.css",
        lambda route: route.fulfill(
            status=200, content_type="text/css; charset=utf-8", body=workbench_css
        ),
    )
    page.route(
        f"{base_url}/assets/workbench.js",
        lambda route: route.fulfill(
            status=200, content_type="application/javascript; charset=utf-8", body=workbench_js
        ),
    )
    page.goto(f"{base_url}/vscode-preview", wait_until="networkidle")
    _inject_demo_cursor(page, theme)
    return console_errs, page_errs, failed_reqs


def _capture_knowledge_map_gif(
    page: Page,
    base_url: str,
    workspace_dir: Path,
    spec: GifSpec,
    out_dir: Path,
    *,
    workbench_js: bytes,
    workbench_css: bytes,
    keyframes_dir: Path | None = None,
) -> GifCaptureResult:
    console_errs, page_errs, failed_reqs = _mount_vscode_preview(
        page,
        base_url,
        tab="knowledge",
        theme=spec.theme,
        workbench_js=workbench_js,
        workbench_css=workbench_css,
    )

    demo_activity_id = f"act-demo-crosscheck-{spec.theme}"

    def _fulfill_crosscheck(route: Route) -> None:
        record_activity(
            workspace_dir,
            WorkActivity(
                id=demo_activity_id,
                kind="agent",
                role="verify",
                state="running",
                claim_ids=["C-04"],
                title="Cross-checking C-04",
                summary="Checking spectrum bending against Fock diagonalization",
                source="acpira",
                session_id="demo-acpira-session",
            ),
            replace_claims=True,
        )
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(
                {
                    "ok": True,
                    "result": {
                        "delivered": True,
                        "session_id": "demo-acpira-session",
                    },
                }
            ),
        )

    page.route(f"{base_url}/api/rpc/acpira.crosscheck", _fulfill_crosscheck)
    page.route(f"{base_url}/api/rpc/acpira.verify", _fulfill_crosscheck)

    page.locator(".wb-claim-card").first.wait_for(state="visible", timeout=8000)
    page.locator("button[data-zoom-action='macro']").first.click(timeout=2500)
    page.wait_for_timeout(550)

    home_pos = (165.0, 420.0)
    frames: list[tuple[Path, int]] = []
    try:
        with tempfile.TemporaryDirectory(prefix="lemmata-km-gif-") as td:
            frame_dir = Path(td)

            def snap(dur_ms: int, key_tag: str | None = None) -> None:
                idx = len(frames)
                f_path = frame_dir / f"frame_{idx:03d}.png"
                page.screenshot(path=str(f_path), full_page=False)
                frames.append((f_path, dur_ms))
                if key_tag and keyframes_dir is not None:
                    keyframes_dir.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f_path, keyframes_dir / f"{Path(spec.filename).stem}_{key_tag}.png")

            # Frame 0 (Step 1 / 3): Macro section overview (exact match to final frame for seamless loop).
            _set_demo_step(
                page,
                1,
                3,
                "Zoom across Macro sections, Meso claims, and Micro slides",
                progress=0.33,
                theme=spec.theme,
            )
            _set_demo_spotlight(page, None)
            _set_demo_cursor(page, home_pos[0], home_pos[1], visible=True)
            _audit_gif_beat(page, f"{spec.filename}:step1-macro", spec.theme, console_errs, page_errs, failed_reqs)
            snap(1450, "step1_macro")

            # Click 1: Macro -> Meso
            meso_box = _locator_box(page, "button[data-zoom-action='meso']")
            cursor_pos = _glide_demo_cursor(page, snap, home_pos, _box_center(meso_box), steps=8, frame_ms=50, arc_px=12.0)
            _click_ripple_frames(page, snap, cursor_pos, meso_box, dwell_ms=220)

            page.locator("button[data-zoom-action='meso']").first.click(timeout=2500)
            page.locator(".wb-claim-card").first.wait_for(state="visible", timeout=5000)
            page.wait_for_timeout(600)
            _set_demo_cursor(page, cursor_pos[0], cursor_pos[1], visible=True)
            _audit_gif_beat(page, f"{spec.filename}:step1-meso", spec.theme, console_errs, page_errs, failed_reqs)
            snap(1650, "step1_meso")

            # Click 2: Meso -> Micro
            micro_box = _locator_box(page, "button[data-zoom-action='micro']")
            cursor_pos = _glide_demo_cursor(page, snap, cursor_pos, _box_center(micro_box), steps=6, frame_ms=50, arc_px=-8.0)
            _click_ripple_frames(page, snap, cursor_pos, micro_box, dwell_ms=220)

            page.locator("button[data-zoom-action='micro']").first.click(timeout=2500)
            page.wait_for_timeout(650)
            _set_demo_cursor(page, cursor_pos[0], cursor_pos[1], visible=True)
            _audit_gif_beat(page, f"{spec.filename}:step1-micro", spec.theme, console_errs, page_errs, failed_reqs)
            snap(2050, "step1_micro")

            # Click 3 (Step 2 / 3): Click C-04's header/title directly in Micro to open Claim Inspector (no Meso backtrack).
            _set_demo_step(
                page,
                2,
                3,
                "Click a claim directly to inspect proof and notes",
                progress=0.66,
                theme=spec.theme,
            )
            c4_card_box = _locator_box(page, "[data-claim-id='C-04']")
            # Click the top title band of the Micro card (clicking the center figure opens Expanded Slide).
            c4_click_pos = (c4_card_box["x"] + c4_card_box["width"] * 0.45, c4_card_box["y"] + 26.0)
            cursor_pos = _glide_demo_cursor(page, snap, cursor_pos, c4_click_pos, steps=9, frame_ms=50, arc_px=-18.0)
            _click_ripple_frames(page, snap, cursor_pos, c4_card_box, dwell_ms=240)

            page.mouse.click(c4_click_pos[0], c4_click_pos[1])
            page.locator("[data-testid='claim-inspector']").wait_for(state="visible", timeout=5000)
            page.wait_for_timeout(450)
            _set_demo_cursor(page, cursor_pos[0], cursor_pos[1], visible=True)
            _audit_gif_beat(page, f"{spec.filename}:step2-inspector", spec.theme, console_errs, page_errs, failed_reqs)
            snap(1900, "step2_inspector")

            # Click 4 (Step 3 / 3): Click Cross-check in Acpira -> shows live Running state.
            _set_demo_step(
                page,
                3,
                3,
                "Launch a live cross-check in Acpira",
                progress=1.0,
                theme=spec.theme,
            )
            cc_btn_sel = "[data-testid='inspector-crosscheck'] button.wb-crosscheck-btn"
            cc_box = _locator_box(page, cc_btn_sel)
            cursor_pos = _glide_demo_cursor(page, snap, cursor_pos, _box_center(cc_box), steps=9, frame_ms=50, arc_px=-16.0)
            _click_ripple_frames(page, snap, cursor_pos, cc_box, dwell_ms=260)

            page.locator(cc_btn_sel).first.click(timeout=3000)
            page.wait_for_timeout(200)
            page.locator("button.wb-refresh-btn").first.click(timeout=2500)
            page.locator("[data-testid='inspector-crosscheck'][data-crosscheck-state='running']").wait_for(
                state="visible", timeout=5000
            )
            page.wait_for_timeout(250)
            _set_demo_cursor(page, cursor_pos[0], cursor_pos[1], visible=True)
            running_box = _locator_box(page, "[data-testid='inspector-crosscheck']")
            _set_demo_spotlight(page, running_box, pad=3.0, radius=8.0)
            _audit_gif_beat(page, f"{spec.filename}:step3-running", spec.theme, console_errs, page_errs, failed_reqs)
            snap(520, "step3_running_spot")
            _set_demo_spotlight(page, None)
            snap(2150, "step3_running")

            # Seamless Loop Closure: Unlink running activity -> Close Inspector -> Macro -> glide to home_pos.
            unlink_sel = "[data-testid='inspector-crosscheck'] button[aria-label='Unlink from claim']"
            unlink_box = _locator_box(page, unlink_sel)
            cursor_pos = _glide_demo_cursor(page, snap, cursor_pos, _box_center(unlink_box), steps=6, frame_ms=50, arc_px=-8.0)
            _click_ripple_frames(page, snap, cursor_pos, unlink_box, dwell_ms=200)

            page.locator(unlink_sel).first.click(timeout=2500)
            page.locator("[data-testid='inspector-crosscheck'][data-crosscheck-state='clean']").wait_for(
                state="visible", timeout=5000
            )
            page.wait_for_timeout(220)
            _set_demo_cursor(page, cursor_pos[0], cursor_pos[1], visible=True)
            snap(260)

            close_box = _locator_box(page, "button[aria-label='Close inspector']")
            cursor_pos = _glide_demo_cursor(page, snap, cursor_pos, _box_center(close_box), steps=7, frame_ms=50, arc_px=-10.0)
            _click_ripple_frames(page, snap, cursor_pos, close_box, dwell_ms=200)

            page.locator("button[aria-label='Close inspector']").first.click(timeout=2500)
            page.locator("[data-testid='claim-inspector']").wait_for(state="hidden", timeout=3000)
            page.wait_for_timeout(320)
            _set_demo_cursor(page, cursor_pos[0], cursor_pos[1], visible=True)
            snap(280)

            macro_box = _locator_box(page, "button[data-zoom-action='macro']")
            cursor_pos = _glide_demo_cursor(page, snap, cursor_pos, _box_center(macro_box), steps=10, frame_ms=50, arc_px=16.0)
            _click_ripple_frames(page, snap, cursor_pos, macro_box, dwell_ms=200)

            page.locator("button[data-zoom-action='macro']").first.click(timeout=2500)
            page.wait_for_timeout(550)
            _set_demo_step(
                page,
                1,
                3,
                "Zoom across Macro sections, Meso claims, and Micro slides",
                progress=0.33,
                theme=spec.theme,
            )
            _glide_demo_cursor(page, snap, cursor_pos, home_pos, steps=7, frame_ms=50, arc_px=-10.0)

            dest = out_dir / spec.filename
            size_bytes, width, height = _encode_gif_ffmpeg(frames, dest)
            total_ms = sum(d for _, d in frames)
    finally:
        remove_activity(workspace_dir, demo_activity_id)

    return GifCaptureResult(
        path=dest,
        size_bytes=size_bytes,
        width=width,
        height=height,
        theme=spec.theme,
        kind=spec.kind,
        frame_count=len(frames),
        duration_ms=total_ms,
    )


def _seed_extra_demo_studies(workspace_dir: Path) -> None:
    """Add one active running study and one finished green study for the Compute & Data GIF Studies drawer."""
    marker = workspace_dir / ".lemmata" / ".extra_demo_studies_seeded"
    if marker.exists():
        return
    run_store = LemmataRunStore(workspace_dir)
    now_iso = datetime.now(UTC).isoformat(timespec="seconds")
    solver_path = workspace_dir / "scripts" / "solve_anharmonic.py"
    solver_version = hash_python_file(solver_path)
    existing_runs = run_store.list_runs(limit=1)
    conv_sha = existing_runs[0].conventions_sha256 if existing_runs else ""

    # Study A: Running strong-coupling sweep (2 finished + 1 live running on Slurm with progress bar)
    for idx, (lam, status, e0_val) in enumerate(
        (
            (10.0, RunStatus.SUCCESS, 1.50497),
            (20.0, RunStatus.SUCCESS, 1.86569),
            (50.0, RunStatus.RUNNING, None),
        ),
        start=1,
    ):
        rid = f"run-strong-{idx:02d}"
        is_running = status == RunStatus.RUNNING
        run_store.log_run(
            RunCard(
                run_id=rid,
                name=f"strong_coupling_lam_{int(lam)}",
                status=status,
                scientific_intent=r"Test Symanzik $\lambda^{1/3}$ ground-state scaling for $\lambda \ge 10$.",
                claim_ids=["C-05"],
                logic_hash=solver_version.logic_hash,
                ast_hash=solver_version.ast_hash,
                source_hash=solver_version.source_hash,
                conventions_sha256=conv_sha,
                parameters=ParameterSplit(
                    physical={"coupling": lam, "hbar": 1.0, "omega": 1.0},
                    numerical={"fock_cutoff": 160},
                ),
                observables={} if is_running else {"e0": e0_val},
                primary_observable="e0",
                source_files=["scripts/solve_anharmonic.py"],
                health_checks=[],
                overall_health=HealthStatus.UNVERIFIED if is_running else HealthStatus.PASS,
                coverage=RegimeCoverage(total_points=1, converged_points=0 if is_running else 1),
                tags=[r"study:Strong-Coupling Asymptotics ($\lambda \ge 10$)", "strong-coupling"],
                host="slurm:quest" if is_running else "local",
                started_at=now_iso if is_running else f"2026-06-02T09:00:{idx:02d}+00:00",
                runtime_seconds=None if is_running else 1.4,
            )
        )

    prog_dir = workspace_dir / ".lemmata" / "progress"
    prog_dir.mkdir(parents=True, exist_ok=True)
    (prog_dir / "run-strong-03.json").write_text(
        json.dumps(
            {
                "run_id": "run-strong-03",
                "state": "running",
                "pct": 64.0,
                "step": 64,
                "total": 100,
                "message": "Diagonalizing N_cut = 160",
                "pid": os.getpid(),
                "updated_at": now_iso,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    # Study B: Finished green perturbative benchmark (all converged)
    for idx, lam in enumerate((0.01, 0.02, 0.05, 0.10), start=1):
        run_store.log_run(
            RunCard(
                run_id=f"run-pert-{idx:02d}",
                name=f"pert_bench_lam_{lam:.2f}",
                status=RunStatus.SUCCESS,
                scientific_intent=r"Verify linear perturbation accuracy in the weak-coupling regime $\lambda \le 0.1$.",
                claim_ids=["C-01"],
                logic_hash=solver_version.logic_hash,
                ast_hash=solver_version.ast_hash,
                source_hash=solver_version.source_hash,
                conventions_sha256=conv_sha,
                parameters=ParameterSplit(
                    physical={"coupling": lam, "hbar": 1.0, "omega": 1.0},
                    numerical={"fock_cutoff": 60},
                ),
                observables={"e0": round(0.5 + 0.75 * lam, 6)},
                primary_observable="e0",
                source_files=["scripts/solve_anharmonic.py"],
                health_checks=[],
                overall_health=HealthStatus.PASS,
                coverage=RegimeCoverage(total_points=1, converged_points=1),
                tags=[r"study:Weak-Coupling Benchmark ($\lambda \le 0.1$)", "benchmark"],
                host="local",
                started_at=f"2026-06-01T10:00:{idx:02d}+00:00",
                runtime_seconds=0.08,
            )
        )

    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text("seeded\n", encoding="utf-8")


def _capture_compute_monitor_gif(
    page: Page,
    base_url: str,
    workspace_dir: Path,
    spec: GifSpec,
    out_dir: Path,
    *,
    workbench_js: bytes,
    workbench_css: bytes,
    keyframes_dir: Path | None = None,
) -> GifCaptureResult:
    _seed_extra_demo_studies(workspace_dir)
    console_errs, page_errs, failed_reqs = _mount_vscode_preview(
        page,
        base_url,
        tab="compute",
        theme=spec.theme,
        workbench_js=workbench_js,
        workbench_css=workbench_css,
    )
    page.locator(".wb-study-title").first.wait_for(state="visible", timeout=8000)

    # Ensure the Quartic Oscillator 2D sweep study is selected as our starting Frame 0 study.
    studies_btn_sel = "button[title='Browse Studies'], button[title='Close Studies panel']"
    if "Quartic Oscillator" not in (page.locator(".wb-study-title").first.inner_text() or ""):
        page.locator(studies_btn_sel).first.click(timeout=3000)
        page.locator(".wb-study-list").first.wait_for(state="visible", timeout=4000)
        page.locator(".wb-study-list button:has-text('Quartic Oscillator')").first.click(timeout=3000)
        page.wait_for_timeout(350)
        if page.locator("button[title='Close Studies panel']").count() > 0:
            page.locator("button[title='Close Studies panel']").first.click(timeout=2500)
            page.wait_for_timeout(250)

    page.locator("button[role='tab'][data-subview='sweep']").first.click(timeout=2500)
    page.locator("button.wb-segmented-btn:text-is('2D Heatmap')").first.click(timeout=2500)
    page.locator("[data-heatmap-cell]").first.wait_for(state="visible", timeout=5000)
    page.evaluate("() => { const el = document.querySelector('.wb-study-main'); if (el) el.scrollTop = 0; }")
    page.mouse.move(0, 0)
    page.wait_for_timeout(350)

    home_pos = (450.0, 155.0)
    frames: list[tuple[Path, int]] = []
    with tempfile.TemporaryDirectory(prefix="lemmata-cm-gif-") as td:
        frame_dir = Path(td)

        def snap(dur_ms: int, key_tag: str | None = None) -> None:
            idx = len(frames)
            f_path = frame_dir / f"frame_{idx:03d}.png"
            page.screenshot(path=str(f_path), full_page=False)
            frames.append((f_path, dur_ms))
            if key_tag and keyframes_dir is not None:
                keyframes_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f_path, keyframes_dir / f"{Path(spec.filename).stem}_{key_tag}.png")

        # Frame 0 (Step 1 / 2): Monitor running and finished studies + sweeps (matches final frame seamlessly).
        _set_demo_step(
            page,
            1,
            2,
            "Monitor running and finished studies across parameter sweeps",
            progress=0.50,
            theme=spec.theme,
        )
        _set_demo_spotlight(page, None)
        _set_demo_cursor(page, home_pos[0], home_pos[1], visible=True)
        _audit_gif_beat(page, f"{spec.filename}:step1-heatmap", spec.theme, console_errs, page_errs, failed_reqs)
        snap(1200, "step1_heatmap")

        # Click 1: Open Studies panel to show live Running + Finished studies side by side.
        studies_box = _locator_box(page, studies_btn_sel)
        cursor_pos = _glide_demo_cursor(page, snap, home_pos, _box_center(studies_box), steps=8, frame_ms=50, arc_px=-12.0)
        _click_ripple_frames(page, snap, cursor_pos, studies_box, dwell_ms=220)

        page.locator(studies_btn_sel).first.click(timeout=3000)
        page.locator(".wb-study-list").first.wait_for(state="visible", timeout=4000)
        page.wait_for_timeout(320)
        _set_demo_cursor(page, cursor_pos[0], cursor_pos[1], visible=True)
        _audit_gif_beat(page, f"{spec.filename}:step1-studies", spec.theme, console_errs, page_errs, failed_reqs)
        snap(2350, "step1_studies")

        # Click 2: Close Studies panel cleanly before inspecting an unconverged cell.
        studies_close_box = _locator_box(page, studies_btn_sel)
        _click_ripple_frames(page, snap, cursor_pos, studies_close_box, dwell_ms=180)
        page.locator(studies_btn_sel).first.click(timeout=3000)
        page.wait_for_timeout(280)
        _set_demo_cursor(page, cursor_pos[0], cursor_pos[1], visible=True)
        snap(320)

        # Click 3: Glide -> unconverged cell -> hover live readout -> strong click -> Run Details opens.
        warn_sel = "[data-heatmap-cell='true'][data-cell-health='warn']"
        warn_box = _locator_box(page, warn_sel, use_last=True)
        cursor_pos = _glide_demo_cursor(page, snap, cursor_pos, _box_center(warn_box), steps=10, frame_ms=50, arc_px=16.0)
        page.locator(warn_sel).last.hover(timeout=3000)
        page.wait_for_timeout(150)
        _click_ripple_frames(page, snap, cursor_pos, warn_box, dwell_ms=260)

        page.locator(warn_sel).last.click(timeout=3000)
        page.locator("[data-testid='run-inspector']").wait_for(state="visible", timeout=4000)
        page.wait_for_timeout(320)
        _set_demo_cursor(page, cursor_pos[0], cursor_pos[1], visible=True)
        _audit_gif_beat(page, f"{spec.filename}:step1-drawer", spec.theme, console_errs, page_errs, failed_reqs)
        snap(2300, "step1_drawer")

        # Click 4: Close Run Details cleanly.
        close_box = _locator_box(page, "button[aria-label='Close run details']")
        cursor_pos = _glide_demo_cursor(page, snap, cursor_pos, _box_center(close_box), steps=9, frame_ms=50, arc_px=-16.0)
        _click_ripple_frames(page, snap, cursor_pos, close_box, dwell_ms=200)

        page.locator("button[aria-label='Close run details']").first.click(timeout=2500)
        page.locator("[data-testid='run-inspector']").wait_for(state="hidden", timeout=3000)
        page.wait_for_timeout(250)
        _set_demo_cursor(page, cursor_pos[0], cursor_pos[1], visible=True)
        snap(320)

        # Click 5 (Step 2 / 2): Explore Data — click Data tab -> shows anharmonic_sweep.h5 3D array with zero scroll.
        _set_demo_step(
            page,
            2,
            2,
            "Explore and slice raw HDF5 arrays in place",
            progress=1.0,
            theme=spec.theme,
        )
        data_box = _locator_box(page, "button[role='tab'][data-subview='data']")
        cursor_pos = _glide_demo_cursor(page, snap, cursor_pos, _box_center(data_box), steps=9, frame_ms=50, arc_px=-12.0)
        _click_ripple_frames(page, snap, cursor_pos, data_box, dwell_ms=220)

        page.locator("button[role='tab'][data-subview='data']").first.click(timeout=2500)
        page.locator(".wb-data-filebar").first.wait_for(state="visible", timeout=5000)
        page.wait_for_timeout(400)
        _set_demo_cursor(page, cursor_pos[0], cursor_pos[1], visible=True)
        _audit_gif_beat(page, f"{spec.filename}:step2-data-h5", spec.theme, console_errs, page_errs, failed_reqs)
        snap(1400, "step2_data_h5")

        # Click 6: One clean slice click — switch FOCK CUTOFFS slice from 10 -> 80.
        cut80_sel = "button:text-is('80')"
        cut80_box = _locator_box(page, cut80_sel)
        cursor_pos = _glide_demo_cursor(page, snap, cursor_pos, _box_center(cut80_box), steps=8, frame_ms=50, arc_px=12.0)
        _click_ripple_frames(page, snap, cursor_pos, cut80_box, dwell_ms=220)

        page.locator(cut80_sel).first.click(timeout=3000)
        page.wait_for_timeout(350)
        _set_demo_cursor(page, cursor_pos[0], cursor_pos[1], visible=True)
        _audit_gif_beat(page, f"{spec.filename}:step2-data-slice80", spec.theme, console_errs, page_errs, failed_reqs)
        snap(2300, "step2_data_slice80")

        # Seamless Loop Closure: Click Sweep tab -> returns straight to Sweep 2D Heatmap -> glide back to home_pos.
        sweep_box = _locator_box(page, "button[role='tab'][data-subview='sweep']")
        cursor_pos = _glide_demo_cursor(page, snap, cursor_pos, _box_center(sweep_box), steps=9, frame_ms=50, arc_px=-14.0)
        _click_ripple_frames(page, snap, cursor_pos, sweep_box, dwell_ms=200)

        page.locator("button[role='tab'][data-subview='sweep']").first.click(timeout=2500)
        page.locator("[data-heatmap-cell]").first.wait_for(state="visible", timeout=5000)
        page.mouse.move(0, 0)
        page.wait_for_timeout(320)
        _set_demo_step(
            page,
            1,
            2,
            "Monitor running and finished studies across parameter sweeps",
            progress=0.50,
            theme=spec.theme,
        )
        _glide_demo_cursor(page, snap, cursor_pos, home_pos, steps=7, frame_ms=50, arc_px=-8.0)

        dest = out_dir / spec.filename
        size_bytes, width, height = _encode_gif_ffmpeg(frames, dest)
        total_ms = sum(d for _, d in frames)

    return GifCaptureResult(
        path=dest,
        size_bytes=size_bytes,
        width=width,
        height=height,
        theme=spec.theme,
        kind=spec.kind,
        frame_count=len(frames),
        duration_ms=total_ms,
    )


def capture_doc_screenshots(
    *,
    out_dir: Path = DEFAULT_OUT_DIR,
    keep_workspace: Path | None = None,
    specs: Sequence[ScreenshotSpec] = SCREENSHOT_SPECS,
    diagram_specs: Sequence[DiagramSpec] = DIAGRAM_SPECS,
    gif_specs: Sequence[GifSpec] = GIF_SPECS,
    keyframes_dir: Path | None = None,
) -> dict[str, Any]:
    """Build the demo workspace, start `create_view_server`, and capture all documentation assets."""
    workbench_js, workbench_css = _load_vscode_bundles()
    tokens_css = _load_workbench_tokens_css()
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
        diagram_results: list[DiagramCaptureResult] = []
        gif_results: list[GifCaptureResult] = []
        try:
            launch_kwargs: dict[str, Any] = {"headless": True}
            if chrome_bin is not None:
                launch_kwargs["executable_path"] = str(chrome_bin)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(**launch_kwargs)
                try:
                    for spec in specs:
                        ctx = browser.new_context(
                            viewport={"width": spec.viewport_width, "height": spec.viewport_height},
                            device_scale_factor=spec.scale_factor,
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
                    for diagram_spec in diagram_specs:
                        ctx = browser.new_context(
                            viewport={
                                "width": diagram_spec.viewport_width,
                                "height": diagram_spec.viewport_height,
                            },
                            device_scale_factor=diagram_spec.scale_factor,
                        )
                        try:
                            page = ctx.new_page()
                            diagram_results.append(
                                _capture_diagram(
                                    page,
                                    diagram_spec,
                                    resolved_out,
                                    tokens_css=tokens_css,
                                )
                            )
                        finally:
                            ctx.close()
                    for gif_spec in gif_specs:
                        ctx = browser.new_context(
                            viewport={
                                "width": gif_spec.viewport_width,
                                "height": gif_spec.viewport_height,
                            },
                            device_scale_factor=1,
                        )
                        try:
                            page = ctx.new_page()
                            if gif_spec.kind == "knowledge_tour":
                                gif_results.append(
                                    _capture_knowledge_map_gif(
                                        page,
                                        base_url,
                                        workspace_dir,
                                        gif_spec,
                                        resolved_out,
                                        workbench_js=workbench_js,
                                        workbench_css=workbench_css,
                                        keyframes_dir=keyframes_dir,
                                    )
                                )
                            else:
                                gif_results.append(
                                    _capture_compute_monitor_gif(
                                        page,
                                        base_url,
                                        workspace_dir,
                                        gif_spec,
                                        resolved_out,
                                        workbench_js=workbench_js,
                                        workbench_css=workbench_css,
                                        keyframes_dir=keyframes_dir,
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
            "diagrams": [
                {
                    "path": str(d.path),
                    "bytes": d.size_bytes,
                    "width": d.width,
                    "height": d.height,
                    "theme": d.theme,
                    "kind": d.kind,
                }
                for d in diagram_results
            ],
            "gifs": [
                {
                    "path": str(g.path),
                    "bytes": g.size_bytes,
                    "width": g.width,
                    "height": g.height,
                    "theme": g.theme,
                    "kind": g.kind,
                    "frames": g.frame_count,
                    "duration_ms": g.duration_ms,
                }
                for g in gif_results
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
        description="Build the 1D quartic anharmonic oscillator demo workspace and capture documentation assets."
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="Destination directory for rendered PNG screenshots and GIFs (default: docs/assets).",
    )
    parser.add_argument(
        "--keep-workspace",
        type=Path,
        default=None,
        help="Optional directory to persist the generated example workspace instead of a TemporaryDirectory.",
    )
    parser.add_argument(
        "--only",
        choices=("all", "screenshots", "diagrams", "gifs"),
        default="all",
        help="Optional subset of asset groups to capture (default: all).",
    )
    parser.add_argument(
        "--keyframes-dir",
        type=Path,
        default=None,
        help="Optional directory where settled GIF beat keyframes are copied for visual inspection.",
    )
    args = parser.parse_args(argv)
    summary = capture_doc_screenshots(
        out_dir=args.out_dir,
        keep_workspace=args.keep_workspace,
        specs=SCREENSHOT_SPECS if args.only in ("all", "screenshots") else (),
        diagram_specs=DIAGRAM_SPECS if args.only in ("all", "diagrams") else (),
        gif_specs=GIF_SPECS if args.only in ("all", "gifs") else (),
        keyframes_dir=args.keyframes_dir,
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

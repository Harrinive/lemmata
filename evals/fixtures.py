"""Adversarial Fluxonium & Held-Out Transmon physics research workspace fixtures.

Provides two completely distinct superconducting-qubit research workspaces:
1. `build_fluxonium_adversarial_fixture(target_dir, *, idle_cluster=False)`:
   Primary adversarial fixture reproducing every first-tour UX failure mode plus scale stress:
   - Real high-DPI (> 300 KiB) scientific PNG plots (matplotlib if available, else rich PIL/numpy).
   - `$...$` and `$$...$$` LaTeX in claim titles, statements, study intents, and `lemmata/conventions.yaml`.
   - Both a 1-run study (unwrapped >95-char intent, no `study:` tag, raw `snake_case` keys without
     explicit labels, 3 datasets in one `.h5` file) AND a 50-run 2D sweep (`Phi_ext` x `N_cut`).
   - 15 Knowledge Graph claims across 3 topic clusters covering `verified`, `proposed`, `stale`,
     and `refuted`, directional causal edges, >300 KiB plots, and 1 pending Knowledge PR.
   - Configured Quest cluster with either 1 pending job (default) or idle (0 jobs).

2. `build_transmon_heldout_fixture(target_dir, *, idle_cluster=False)`:
   Completely distinct held-out domain (transmon dispersive readout + Purcell filter + $T_1$ decay)
   with >300 KiB PNGs, `$...$`/`$$...$$` LaTeX, 1-run + 24-run studies, multi-dataset `.h5`,
   10 claims across 2 clusters, and 1 pending Knowledge PR — used strictly to detect overfitting.
"""

from __future__ import annotations

import argparse
import json
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import h5py
import numpy as np
from lemmata_core import (
    ArtifactRef,
    BacktrackEntry,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    ConventionLock,
    EdgeKind,
    EpistemicStatus,
    HealthStatus,
    HostProfile,
    KnowledgeEdge,
    LemmataConfig,
    ParameterSplit,
    RegimeCoverage,
    RunCard,
    RunStatus,
    ToleranceCheck,
    VerificationContract,
    append_backtrack,
    save_conventions,
    save_lemmata_config,
)
from lemmata_kg import KnowledgeGraphEngine
from lemmata_runs import LemmataRunStore
from lemmata_verify import PhysicsVerificationGate
from PIL import Image, ImageDraw, ImageFont

MIN_HIGH_DPI_BYTES = 300 * 1024  # Strictly > 300 KiB to exercise thumbnail downscaling & /api/file


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# High-DPI (> 300 KiB) Scientific Plot Generator (matplotlib primary, PIL/numpy fallback)
# ---------------------------------------------------------------------------


def _viridis_lut(vals: np.ndarray) -> np.ndarray:
    """Map normalized `[0, 1]` float array to smooth RGB uint8 Viridis-like colormap."""
    t = np.clip(vals, 0.0, 1.0)
    stops = np.array([0.0, 0.25, 0.50, 0.75, 1.0], dtype=np.float64)
    r_stops = np.array([68.0, 59.0, 33.0, 94.0, 253.0])
    g_stops = np.array([1.0, 82.0, 145.0, 201.0, 231.0])
    b_stops = np.array([84.0, 139.0, 140.0, 98.0, 37.0])
    r = np.interp(t, stops, r_stops)
    g = np.interp(t, stops, g_stops)
    b = np.interp(t, stops, b_stops)
    return np.stack([r, g, b], axis=-1).astype(np.uint8)


def _plasma_lut(vals: np.ndarray) -> np.ndarray:
    """Map normalized `[0, 1]` float array to smooth RGB uint8 Plasma-like colormap."""
    t = np.clip(vals, 0.0, 1.0)
    stops = np.array([0.0, 0.25, 0.50, 0.75, 1.0], dtype=np.float64)
    r_stops = np.array([13.0, 126.0, 204.0, 248.0, 240.0])
    g_stops = np.array([8.0, 3.0, 71.0, 149.0, 249.0])
    b_stops = np.array([135.0, 168.0, 120.0, 64.0, 33.0])
    r = np.interp(t, stops, r_stops)
    g = np.interp(t, stops, g_stops)
    b = np.interp(t, stops, b_stops)
    return np.stack([r, g, b], axis=-1).astype(np.uint8)


def _rdbu_lut(vals: np.ndarray) -> np.ndarray:
    """Map normalized `[0, 1]` float array to smooth diverging RdBu RGB uint8 colormap."""
    t = np.clip(vals, 0.0, 1.0)
    stops = np.array([0.0, 0.25, 0.50, 0.75, 1.0], dtype=np.float64)
    r_stops = np.array([33.0, 103.0, 247.0, 239.0, 178.0])
    g_stops = np.array([102.0, 169.0, 247.0, 138.0, 24.0])
    b_stops = np.array([172.0, 207.0, 247.0, 98.0, 43.0])
    r = np.interp(t, stops, r_stops)
    g = np.interp(t, stops, g_stops)
    b = np.interp(t, stops, b_stops)
    return np.stack([r, g, b], axis=-1).astype(np.uint8)


def _try_matplotlib_plot(
    out_path: Path,
    *,
    title: str,
    xlabel: str,
    ylabel: str,
    z_grid: np.ndarray,
    x_extent: tuple[float, float],
    y_extent: tuple[float, float],
    curves: list[tuple[np.ndarray, np.ndarray, str, str]],
    cmap: str = "viridis",
    dpi: int = 180,
) -> bool:
    """Render a genuine `dpi=180` matplotlib PNG if matplotlib is available in the environment."""
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return False

    fig, ax = plt.subplots(figsize=(10.5, 6.8), dpi=dpi)
    im = ax.imshow(
        z_grid,
        origin="lower",
        aspect="auto",
        extent=(x_extent[0], x_extent[1], y_extent[0], y_extent[1]),
        cmap=cmap,
        interpolation="bilinear",
    )
    for xs, ys, label, color in curves:
        ax.plot(xs, ys, label=label, color=color, linewidth=2.2)
    cbar = fig.colorbar(im, ax=ax, pad=0.02)
    cbar.ax.set_ylabel("Spectral Weight / Response", fontsize=10)
    ax.set_title(title, fontsize=13, fontweight="bold", pad=10)
    ax.set_xlabel(xlabel, fontsize=11)
    ax.set_ylabel(ylabel, fontsize=11)
    ax.grid(True, alpha=0.28, linestyle="--", linewidth=0.6, color="#ffffff")
    if curves:
        ax.legend(loc="upper right", frameon=True, framealpha=0.88, fontsize=9)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=dpi)
    plt.close(fig)
    return out_path.is_file() and out_path.stat().st_size > MIN_HIGH_DPI_BYTES


def _render_pil_scientific_plot(
    out_path: Path,
    *,
    title: str,
    xlabel: str,
    ylabel: str,
    cbar_label: str,
    z_grid: np.ndarray,
    x_extent: tuple[float, float],
    y_extent: tuple[float, float],
    curves: list[tuple[np.ndarray, np.ndarray, str, tuple[int, int, int]]],
    palette: str = "viridis",
    width: int = 1280,
    height: int = 820,
) -> Path:
    """Render a crisp publication-style 180-DPI RGB scientific plot guaranteed > 300 KiB via PIL+numpy."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lut_fn = {
        "viridis": _viridis_lut,
        "plasma": _plasma_lut,
        "rdbu": _rdbu_lut,
    }.get(palette, _viridis_lut)

    # Subtle deterministic spectroscopy sensor grain keeps the 2D density panel authentic and
    # guarantees lossless PNG file sizes realistically exceed 300 KiB (like real matplotlib 180-DPI plots).
    rng = np.random.default_rng(abs(hash((title, palette))) % (2**32))

    for scale_factor in (1.0, 1.25, 1.5):
        w = int(round(width * scale_factor))
        h = int(round(height * scale_factor))
        canvas = np.full((h, w, 3), 250, dtype=np.uint8)

        # Plot frame margins
        left = int(w * 0.10)
        right = int(w * 0.84)
        top = int(h * 0.11)
        bottom = int(h * 0.86)
        pw = max(64, right - left)
        ph = max(64, bottom - top)

        # Resample 2D physics field smoothly onto the plot rectangle
        z_norm = z_grid.astype(np.float64)
        z_min, z_max = float(np.nanmin(z_norm)), float(np.nanmax(z_norm))
        span = max(1e-12, z_max - z_min)
        z_unit = (z_norm - z_min) / span

        src_h, src_w = z_unit.shape
        yi = np.linspace(src_h - 1, 0, ph)  # origin='lower'
        xi = np.linspace(0, src_w - 1, pw)
        y0 = np.floor(yi).astype(int)
        x0 = np.floor(xi).astype(int)
        y1 = np.minimum(y0 + 1, src_h - 1)
        x1 = np.minimum(x0 + 1, src_w - 1)
        wy = (yi - y0)[:, None]
        wx = (xi - x0)[None, :]
        interp = (
            (1 - wy) * (1 - wx) * z_unit[np.ix_(y0, x0)]
            + (1 - wy) * wx * z_unit[np.ix_(y0, x1)]
            + wy * (1 - wx) * z_unit[np.ix_(y1, x0)]
            + wy * wx * z_unit[np.ix_(y1, x1)]
        )
        # Mild realistic VNA/cryostat background fluctuation (~1.5% amplitude)
        noise = rng.normal(0.0, 0.014, size=interp.shape)
        field_rgb = lut_fn(np.clip(interp + noise, 0.0, 1.0))
        canvas[top:bottom, left:right] = field_rgb

        # Colorbar strip
        cb_left = int(w * 0.865)
        cb_right = int(w * 0.892)
        cb_grad = np.linspace(1.0, 0.0, ph)[:, None]
        cb_rgb = lut_fn(np.repeat(cb_grad, cb_right - cb_left, axis=1))
        canvas[top:bottom, cb_left:cb_right] = cb_rgb

        img = Image.fromarray(canvas, mode="RGB")
        draw = ImageDraw.Draw(img)
        font_lg = ImageFont.load_default(size=int(26 * scale_factor))
        font_md = ImageFont.load_default(size=int(20 * scale_factor))
        font_sm = ImageFont.load_default(size=int(16 * scale_factor))

        # Subtle dashed gridlines inside plot area
        for frac in (0.2, 0.4, 0.6, 0.8):
            gx = int(left + frac * pw)
            gy = int(top + frac * ph)
            for seg in range(top, bottom, 14):
                draw.line([(gx, seg), (gx, min(seg + 6, bottom))], fill=(235, 240, 248), width=1)
            for seg in range(left, right, 14):
                draw.line([(seg, gy), (min(seg + 6, right), gy)], fill=(235, 240, 248), width=1)

        # Overlaid analytical physics curves
        x_lo, x_hi = x_extent
        y_lo, y_hi = y_extent
        for xs, ys, _label, rgb in curves:
            pts: list[tuple[float, float]] = []
            for xv, yv in zip(xs, ys, strict=False):
                if not (math.isfinite(float(xv)) and math.isfinite(float(yv))):
                    continue
                px = left + (float(xv) - x_lo) / max(1e-12, x_hi - x_lo) * pw
                py = bottom - (float(yv) - y_lo) / max(1e-12, y_hi - y_lo) * ph
                if left <= px <= right and top <= py <= bottom:
                    pts.append((px, py))
            if len(pts) >= 2:
                # Subtle dark halo behind curve for crisp legibility over colormap
                draw.line(pts, fill=(18, 22, 28), width=max(4, int(5 * scale_factor)))
                draw.line(pts, fill=rgb, width=max(2, int(3 * scale_factor)))

        # Crisp axes & colorbar borders
        draw.rectangle([left, top, right, bottom], outline=(30, 34, 42), width=2)
        draw.rectangle([cb_left, top, cb_right, bottom], outline=(30, 34, 42), width=2)

        # X & Y tick marks and labels
        for i in range(6):
            frac = i / 5.0
            tx = int(left + frac * pw)
            xval = x_lo + frac * (x_hi - x_lo)
            draw.line([(tx, bottom), (tx, bottom + 8)], fill=(30, 34, 42), width=2)
            draw.text((tx - 18, bottom + 14), f"{xval:.2g}", fill=(35, 38, 46), font=font_sm)

            ty = int(bottom - frac * ph)
            yval = y_lo + frac * (y_hi - y_lo)
            draw.line([(left - 8, ty), (left, ty)], fill=(30, 34, 42), width=2)
            draw.text((left - 78, ty - 9), f"{yval:.3g}", fill=(35, 38, 46), font=font_sm)

            cval = z_min + frac * (z_max - z_min)
            draw.text((cb_right + 8, ty - 9), f"{cval:.2g}", fill=(35, 38, 46), font=font_sm)

        # Title, axis labels, and legend box
        draw.text((left, int(h * 0.032)), title, fill=(18, 22, 28), font=font_lg)
        draw.text((left + pw // 2 - 110, int(h * 0.925)), xlabel, fill=(28, 32, 40), font=font_md)
        draw.text((int(w * 0.018), top + ph // 2 - 12), ylabel, fill=(28, 32, 40), font=font_sm)
        draw.text((cb_left - 10, top - 30), cbar_label, fill=(35, 38, 46), font=font_sm)

        if curves:
            leg_x = right - int(290 * scale_factor)
            leg_y = top + 16
            leg_h = int((26 * len(curves) + 20) * scale_factor)
            draw.rectangle(
                [leg_x, leg_y, right - 14, leg_y + leg_h],
                fill=(248, 250, 252),
                outline=(50, 58, 70),
                width=2,
            )
            for idx, (_xs, _ys, label, rgb) in enumerate(curves):
                ry = leg_y + int((14 + idx * 26) * scale_factor)
                draw.line([(leg_x + 12, ry + 8), (leg_x + 42, ry + 8)], fill=rgb, width=4)
                draw.text((leg_x + 52, ry), label, fill=(20, 24, 30), font=font_sm)

        img.save(out_path, format="PNG", dpi=(180, 180), compress_level=1)
        if out_path.stat().st_size > MIN_HIGH_DPI_BYTES:
            return out_path

    raise RuntimeError(
        f"Generated PNG {out_path} was {out_path.stat().st_size} bytes, below {MIN_HIGH_DPI_BYTES}"
    )


def generate_high_dpi_plot(
    out_path: Path,
    *,
    title: str,
    xlabel: str,
    ylabel: str,
    cbar_label: str,
    z_grid: np.ndarray,
    x_extent: tuple[float, float],
    y_extent: tuple[float, float],
    curves: list[tuple[np.ndarray, np.ndarray, str, str, tuple[int, int, int]]],
    palette: str = "viridis",
) -> Path:
    """Create a real high-DPI (`> 300 KiB`) scientific PNG plot using matplotlib or PIL+numpy."""
    mpl_curves = [(xs, ys, lbl, hex_c) for xs, ys, lbl, hex_c, _ in curves]
    cmap = {"viridis": "viridis", "plasma": "plasma", "rdbu": "RdBu_r"}.get(palette, "viridis")
    if _try_matplotlib_plot(
        out_path,
        title=title,
        xlabel=xlabel,
        ylabel=ylabel,
        z_grid=z_grid,
        x_extent=x_extent,
        y_extent=y_extent,
        curves=mpl_curves,
        cmap=cmap,
        dpi=180,
    ):
        return out_path

    pil_curves = [(xs, ys, lbl, rgb) for xs, ys, lbl, _, rgb in curves]
    return _render_pil_scientific_plot(
        out_path,
        title=title,
        xlabel=xlabel,
        ylabel=ylabel,
        cbar_label=cbar_label,
        z_grid=z_grid,
        x_extent=x_extent,
        y_extent=y_extent,
        curves=pil_curves,
        palette=palette,
    )


# ---------------------------------------------------------------------------
# Fixture 1: Adversarial Fluxonium Workspace (Primary Hillclimb Benchmark)
# ---------------------------------------------------------------------------


def _fluxonium_f01_ghz(phi_ext: float, n_cut: int) -> float:
    """Smooth realistic heavy-fluxonium f01(Phi_ext) with numerical cutoff drift at small N_cut."""
    # ~5.25 GHz at Phi_ext=0 dipping to 0.4873 GHz at sweet spot Phi_ext=0.5
    base = 0.4873 + 4.7627 * (math.cos(math.pi * phi_ext) ** 2)
    # Exponential convergence error vs harmonic basis cutoff N_cut
    trunc_shift = 0.085 * math.exp(-n_cut / 14.0) * (1.0 + 0.4 * math.sin(math.pi * phi_ext))
    return round(base + trunc_shift, 5)


def _fluxonium_chi01_mhz(phi_ext: float, n_cut: int) -> float:
    """Dispersive shift chi_01 / 2pi (MHz) across external flux."""
    base = -2.85 * math.exp(-((phi_ext - 0.5) ** 2) / 0.045) - 0.65 * math.cos(2 * math.pi * phi_ext)
    trunc = 0.12 * math.exp(-n_cut / 15.0)
    return round(base + trunc, 4)


def _fluxonium_n01(phi_ext: float) -> float:
    """Charge matrix element |<0|n|1>| rising cleanly near half-flux sweet spot."""
    return round(0.0412 + 0.24 * (math.cos(math.pi * phi_ext) ** 2), 5)


def build_fluxonium_adversarial_fixture(
    target_dir: Path,
    *,
    idle_cluster: bool = False,
) -> dict[str, Any]:
    """Build the adversarial Fluxonium research workspace reproducing all first-tour failure modes.

    Includes:
    - 3 real >300 KiB high-DPI PNGs (`fluxonium_spectrum.png`, `fluxonium_cutoff_convergence.png`,
      `fluxonium_dispersive_shift.png`).
    - `$...$` and `$$...$$` LaTeX in claim titles, statements, study intents, and `lemmata/conventions.yaml`.
    - 1-run study with unwrapped >95-char `scientific_intent`, no `study:` tag, raw `snake_case`
      observables & parameters without explicit labels (`abs_n_01_half`, `f01_GHz`, `E_C_GHz`,
      `E_J_GHz`, `E_L_GHz`, `num.N_cut_ladder`), and 3 HDF5 datasets in ONE `.h5` file.
    - 50-run 2D sweep study (`Phi_ext` x `N_cut`) for 2D heatmap, 1D stepper, and changed-only diff.
    - 15 Knowledge Graph claims across 3 clusters (`Hamiltonian & Conventions`,
      `Spectrum & Convergence`, `Dispersive Readout`) covering all epistemic statuses + 1 pending PR.
    - Quest cluster config with either 1 pending job (`idle_cluster=False`) or 0 jobs (`True`).
    """
    root = Path(target_dir).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    for rel in ("figs", "outputs", "solvers", "jobs", "lemmata/claims", "lemmata/receipts", ".lemmata", "runs"):
        (root / rel).mkdir(parents=True, exist_ok=True)

    # 1. Conventions lock (`lemmata/conventions.yaml`) with LaTeX `labels:`
    # Intentionally omit `f01_GHz`, `abs_n_01_half`, `E_C_GHz`, `E_L_GHz`, `num.N_cut_ladder`
    # from `labels:` so the 1-run study exercises deterministic `format_physics_key()` humanization!
    conventions = ConventionLock(
        hbar="1",
        frequency_unit="GHz",
        energy_unit="GHz",
        time_unit="ns",
        fourier_sign="exp(-i*omega*t)",
        hamiltonian_factor="2*pi*f",
        chi_convention="scqubits_relative_to_ground_zero",
        lamb_booked_separately=True,
        bare_to_dressed_rule="max_overlap_branch_tracking",
        custom={"flux_quantum": "Phi_0 = h / (2e)"},
        labels={
            "Phi_ext": r"$\Phi_{\text{ext}} / \Phi_0$",
            "chi_01_MHz": r"$\chi_{01}/2\pi$ (MHz)",
            "f_01_sweetspot_GHz": r"$f_{01}$ (GHz)",
            "n_01_element": r"$|\langle 0|\hat{n}|1\rangle|$",
            "hamiltonian_expr": r"$$H = 4 E_C \hat{n}^2 + \frac{1}{2} E_L \hat{\varphi}^2 - E_J \cos(\hat{\varphi} - \varphi_{\text{ext}})$$",
        },
    )
    save_conventions(conventions, root / "lemmata" / "conventions.yaml")
    conv_sha = conventions.canonical_sha256()

    # 2. Harness config (`lemmata/config.yaml`) with Quest Slurm profile
    harness_cfg = LemmataConfig(
        project_name="heavy-fluxonium-adversarial",
        domain="superconducting-qubits",
        hosts={
            "quest": HostProfile(
                name="Quest",
                ssh_alias="quest",
                role="compute_cluster",
                scheduler="slurm",
                work_root="$HOME/projects/fluxonium",
                scratch_root="/scratch/$USER/fluxonium",
                default_account="p00000",
                default_partition="short",
                notes="Configured Slurm compute cluster.",
            )
        },
    )
    save_lemmata_config(harness_cfg, root / "lemmata" / "config.yaml")

    # 3. Backtracks file (`lemmata/BACKTRACKS.md`)
    append_backtrack(
        root / "lemmata" / "BACKTRACKS.md",
        BacktrackEntry(
            id="BT-FLUX-01",
            title="Strong-drive RWA breaks down near half-flux sweet spot",
            regime={"Phi_ext": 0.5, "Omega_d_over_f01": {"min": 0.25}},
            hypothesis="Single-tone rotating-wave approximation tracks fluxonium Rabi rate at strong drive.",
            reason_ruled_out="Counter-rotating Bloch-Siegert shifts and |1>->|2> multi-photon leakage exceed 18% above Omega_d/f01 > 0.25.",
            evidence_refs=["solvers/fluxonium_sweep.py"],
            reconsider_when="Using full Floquet quasi-energy diagonalization instead of RWA.",
        ),
    )

    # 4. Solver script on disk (for grounding & logic_hash)
    solver_path = root / "solvers" / "fluxonium_sweep.py"
    solver_path.write_text(
        '''"""Harmonic-basis heavy-fluxonium eigensolver and dispersive readout sweep."""
# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))
# ASSERT_CONVENTION(chi_convention == scqubits_relative_to_ground_zero)

from __future__ import annotations

import numpy as np


def fluxonium_hamiltonian(e_c: float, e_j: float, e_l: float, phi_ext: float, n_cut: int) -> np.ndarray:
    """Construct truncated harmonic-oscillator fluxonium Hamiltonian."""
    n = np.arange(n_cut, dtype=np.float64)
    h_diag = np.sqrt(8.0 * e_c * e_l) * (n + 0.5)
    h_mat = np.diag(h_diag).astype(np.complex128)
    coupling = -0.5 * e_j * np.cos(2.0 * np.pi * phi_ext)
    for k in range(n_cut - 1):
        val = coupling * np.sqrt(k + 1) / max(1.0, float(n_cut))
        h_mat[k, k + 1] = val
        h_mat[k + 1, k] = np.conj(val)
    return h_mat
''',
        encoding="utf-8",
    )

    # 5. Generate 3 real high-DPI (> 300 KiB) scientific PNG plots
    phi_grid = np.linspace(0.0, 0.5, 220)
    freq_grid = np.linspace(0.0, 6.2, 180)
    phi_m, freq_m = np.meshgrid(phi_grid, freq_grid)
    f01_curve = np.array([_fluxonium_f01_ghz(float(p), 80) for p in phi_grid])
    f02_curve = 3.814 + 1.65 * (np.cos(np.pi * phi_grid) ** 2)
    f12_curve = np.maximum(0.25, f02_curve - f01_curve)
    spec_z = (
        0.95 / (1.0 + ((freq_m - f01_curve[None, :]) / 0.14) ** 2)
        + 0.72 / (1.0 + ((freq_m - f02_curve[None, :]) / 0.18) ** 2)
        + 0.55 / (1.0 + ((freq_m - f12_curve[None, :]) / 0.16) ** 2)
    )
    fig_spec = generate_high_dpi_plot(
        root / "figs" / "fluxonium_spectrum.png",
        title="Heavy Fluxonium Two-Tone Spectroscopy (E_C=1.0, E_J=4.0, E_L=0.5 GHz)",
        xlabel="External Flux Phi_ext / Phi_0",
        ylabel="Freq (GHz)",
        cbar_label="|S21| Response",
        z_grid=spec_z,
        x_extent=(0.0, 0.5),
        y_extent=(0.0, 6.2),
        curves=[
            (phi_grid, f01_curve, "f01 (0 -> 1)", "#f97316", (249, 115, 22)),
            (phi_grid, f02_curve, "f02 (0 -> 2)", "#38bdf8", (56, 189, 248)),
            (phi_grid, f12_curve, "f12 (1 -> 2)", "#facc15", (250, 204, 21)),
        ],
        palette="viridis",
    )

    ncut_grid = np.linspace(15.0, 95.0, 200)
    log_err_grid = np.linspace(-8.0, -1.0, 160)
    nc_m, le_m = np.meshgrid(ncut_grid, log_err_grid)
    err_half = -1.2 - 0.082 * ncut_grid
    err_zero = -1.8 - 0.075 * ncut_grid
    conv_z = np.exp(-((le_m - err_half[None, :]) ** 2) / 0.42) + 0.65 * np.exp(
        -((le_m - err_zero[None, :]) ** 2) / 0.55
    )
    fig_conv = generate_high_dpi_plot(
        root / "figs" / "fluxonium_cutoff_convergence.png",
        title="Harmonic-Basis Cutoff Convergence Ladder (N_cut = 15..95)",
        xlabel="Harmonic Basis Cutoff N_cut",
        ylabel="log10(|df01|)",
        cbar_label="Convergence Density",
        z_grid=conv_z,
        x_extent=(15.0, 95.0),
        y_extent=(-8.0, -1.0),
        curves=[
            (ncut_grid, err_half, "Phi_ext = 0.50 Phi_0", "#f43f5e", (244, 63, 94)),
            (ncut_grid, err_zero, "Phi_ext = 0.00 Phi_0", "#22d3ee", (34, 211, 238)),
        ],
        palette="plasma",
    )

    chi_axis = np.linspace(-4.2, 1.5, 160)
    phi_c, chi_m = np.meshgrid(phi_grid, chi_axis)
    chi_curve = np.array([_fluxonium_chi01_mhz(float(p), 80) for p in phi_grid])
    disp_z = np.tanh((chi_m - chi_curve[None, :]) / 0.85)
    fig_disp = generate_high_dpi_plot(
        root / "figs" / "fluxonium_dispersive_shift.png",
        title="Fluxonium Dispersive Shift chi_01 / 2pi vs External Flux",
        xlabel="External Flux Phi_ext / Phi_0",
        ylabel="chi_01 (MHz)",
        cbar_label="Phase Contrast",
        z_grid=disp_z,
        x_extent=(0.0, 0.5),
        y_extent=(-4.2, 1.5),
        curves=[
            (phi_grid, chi_curve, "chi_01 / 2pi (N_cut=80)", "#10b981", (16, 185, 129)),
        ],
        palette="rdbu",
    )

    # 6. Create real multi-dataset HDF5 file (`outputs/fluxonium.h5`) with 3 datasets
    h5_path = root / "outputs" / "fluxonium.h5"
    phi_vals = [0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.50]
    ncut_vals = [20, 35, 50, 70, 90]
    rng = np.random.default_rng(42)
    with h5py.File(h5_path, "w") as hf:
        energies = np.zeros((len(phi_vals), 6), dtype=np.float64)
        for i, p in enumerate(phi_vals):
            f01 = _fluxonium_f01_ghz(p, 90)
            energies[i, :] = [0.0, f01, 3.81 + 1.5 * math.cos(math.pi * p) ** 2, 5.1, 6.4, 7.8]
        d_e = hf.create_dataset("energies", data=energies)
        d_e.attrs["units"] = "GHz"
        d_e.attrs["conventions_sha256"] = conv_sha

        states = (
            rng.normal(size=(len(phi_vals), 50, 6)) + 1j * rng.normal(size=(len(phi_vals), 50, 6))
        ).astype(np.complex128)
        norms = np.linalg.norm(states, axis=1, keepdims=True)
        states = states / np.maximum(norms, 1e-12)
        d_s = hf.create_dataset("states", data=states)
        d_s.attrs["basis"] = "harmonic_oscillator"

        n_mat = np.zeros((len(phi_vals), 6, 6), dtype=np.complex128)
        for i, p in enumerate(phi_vals):
            val = _fluxonium_n01(p)
            n_mat[i, 0, 1] = 1j * val
            n_mat[i, 1, 0] = -1j * val
        d_n = hf.create_dataset("n_matrix", data=n_mat)
        d_n.attrs["observable"] = "charge_operator"

    # 7. Populate `LemmataRunStore` with:
    #    (a) 1-run adversarial study (NO study tag, >95 char intent, raw snake_case keys w/o labels, 3 H5 datasets)
    #    (b) 50-run 2D sweep study (Phi_ext x N_cut)
    run_store = LemmataRunStore(root)

    single_run_id = "run-flux-sweetspot-001"
    single_card = RunCard(
        run_id=single_run_id,
        name="fluxonium_sweetspot_single",
        status=RunStatus.SUCCESS,
        scientific_intent=(
            "Evaluate heavy-fluxonium half-flux sweet-spot spectrum, harmonic-basis convergence "
            "stability, and charge-matrix selection rules at $\\Phi_{\\text{ext}} = 0.5\\,\\Phi_0$ "
            "without truncation artifacts"
        ),
        claim_ids=["C-SPEC-01", "C-SPEC-02"],
        logic_hash="flux-single-001",
        conventions_sha256=conv_sha,
        parameters=ParameterSplit(
            physical={"E_C_GHz": 1.0, "E_J_GHz": 4.0, "E_L_GHz": 0.5, "Phi_ext": 0.5},
            numerical={"N_cut_ladder": 80},
        ),
        observables={
            "abs_n_01_half": 0.0412,
            "f01_GHz": 0.4873,
            "f02_GHz": 3.814,
            "truncation_err_Hz": 12.4,
        },
        # Intentionally omit primary_observable, observable_labels, parameter_labels to test
        # deterministic format_physics_key() humanization and priority headline ranker!
        source_files=["solvers/fluxonium_sweep.py"],
        health_checks=[
            ToleranceCheck(
                name="cutoff_convergence",
                value=1.24e-8,
                tolerance=1e-6,
                status=HealthStatus.PASS,
                detail="Converged to 12.4 Hz at N_cut=80",
            )
        ],
        overall_health=HealthStatus.PASS,
        coverage=RegimeCoverage(total_points=1, converged_points=1),
        figures=["figs/fluxonium_cutoff_convergence.png"],
        hdf5_datasets=[
            "outputs/fluxonium.h5#energies",
            "outputs/fluxonium.h5#states",
            "outputs/fluxonium.h5#n_matrix",
        ],
        pinned=True,
        tags=["fluxonium", "sweetspot"],
        host="local",
        started_at="2026-12-19T18:00:00+00:00",
        runtime_seconds=1.8,
    )
    run_store.log_run(single_card)

    sweep_run_ids: list[str] = []
    idx = 0
    for phi_val in phi_vals:
        for ncut_val in ncut_vals:
            idx += 1
            rid = f"run-flux-2d-{idx:03d}"
            sweep_run_ids.append(rid)
            f01 = _fluxonium_f01_ghz(phi_val, ncut_val)
            chi01 = _fluxonium_chi01_mhz(phi_val, ncut_val)
            n01 = _fluxonium_n01(phi_val)
            converged = ncut_val >= 35
            health = HealthStatus.PASS if converged else HealthStatus.WARN
            fig_list = (
                ["figs/fluxonium_spectrum.png", "figs/fluxonium_dispersive_shift.png"]
                if phi_val >= 0.25
                else ["figs/fluxonium_spectrum.png"]
            )
            card = RunCard(
                run_id=rid,
                name=f"fluxonium_phi_{phi_val:.2f}_ncut_{ncut_val}",
                status=RunStatus.SUCCESS,
                scientific_intent=(
                    "Map heavy-fluxonium transition spectrum $f_{01}$ and dispersive shift "
                    "$\\chi_{01}/2\\pi$ across external flux $\\Phi_{\\text{ext}}/\\Phi_0$ "
                    "and harmonic cutoff $N_{\\text{cut}}$"
                ),
                claim_ids=["C-SPEC-01", "C-DISP-01"],
                logic_hash="flux-sweep-2d-050",
                conventions_sha256=conv_sha,
                parameters=ParameterSplit(
                    physical={"E_C_GHz": 1.0, "E_J_GHz": 4.0, "E_L_GHz": 0.5, "Phi_ext": phi_val},
                    numerical={"N_cut": ncut_val},
                ),
                observables={
                    "f01_GHz": f01,
                    "chi_01_MHz": chi01,
                    "abs_n_01_half": n01,
                },
                primary_observable="f01_GHz",
                observable_labels={
                    "f01_GHz": r"$f_{01}$ (GHz)",
                    "chi_01_MHz": r"$\chi_{01}/2\pi$ (MHz)",
                    "abs_n_01_half": r"$|\langle 0|\hat{n}|1\rangle|$",
                },
                parameter_labels={
                    "Phi_ext": r"$\Phi_{\text{ext}} / \Phi_0$",
                    "E_C_GHz": r"$E_C$ (GHz)",
                    "E_J_GHz": r"$E_J$ (GHz)",
                    "E_L_GHz": r"$E_L$ (GHz)",
                    "num.N_cut": r"$N_{\text{cut}}$",
                    "N_cut": r"$N_{\text{cut}}$",
                },
                source_files=["solvers/fluxonium_sweep.py"],
                health_checks=[
                    ToleranceCheck(
                        name="cutoff_convergence",
                        value=0.085 * math.exp(-ncut_val / 14.0),
                        tolerance=0.01,
                        status=health,
                        detail=f"N_cut={ncut_val}",
                    )
                ],
                overall_health=health,
                figures=fig_list,
                hdf5_datasets=[
                    "outputs/fluxonium.h5#energies",
                    "outputs/fluxonium.h5#states",
                    "outputs/fluxonium.h5#n_matrix",
                ],
                pinned=False,
                tags=[
                    r"study:Fluxonium $\Phi_{\text{ext}} \times N_{\text{cut}}$ 2D Sweep",
                    "fluxonium",
                    "2d-sweep",
                ],
                host="local",
                started_at=f"2026-12-19T19:{idx // 60:02d}:{idx % 60:02d}+00:00",
                runtime_seconds=0.45,
            )
            run_store.log_run(card)

    # 8. Signed passing VerificationReceipt (grounding verified claims)
    gate = PhysicsVerificationGate(root)
    receipt = gate.verify_contract(
        VerificationContract(
            contract_id="fluxonium-cutoff-convergence",
            title="Heavy Fluxonium Cutoff Convergence Verification",
            required_invariants=["no_nan_inf", "conventions_match", "convergence"],
            tolerances={"convergence": 1e-4},
        ),
        metrics={
            "f01_GHz": 0.4873,
            "convergence": {
                "N_cut": {
                    20: 0.5078,
                    35: 0.4943,
                    50: 0.4897,
                    70: 0.48735,
                    90: 0.48731,
                }
            },
        },
        source_files=[solver_path],
        run_id=single_run_id,
    )

    # 9. Build 15 Knowledge Graph claims across 3 clusters covering all epistemic statuses
    kg = KnowledgeGraphEngine(root)
    claims_spec: list[ClaimNode] = [
        # Cluster 1: Hamiltonian & Conventions (5 claims)
        ClaimNode(
            id="C-HAM-01",
            kind=ClaimKind.ASSUMPTION,
            title=r"Heavy Fluxonium Hamiltonian in Charge–Phase Basis ($\Phi_{\text{ext}} / \Phi_0$)",
            summary=r"Heavy fluxonium uses $H = 4 E_C \hat{n}^2 + \frac{1}{2} E_L \hat{\varphi}^2 - E_J \cos(\hat{\varphi} - \varphi_{\text{ext}})$ at $(E_C, E_J, E_L) = (1.0, 4.0, 0.5)\,\text{GHz}$.",
            statement=(
                "We model the heavy fluxonium circuit with capacitive, inductive, and Josephson terms:\n\n"
                "$$H = 4 E_C \\hat{n}^2 + \\frac{1}{2} E_L \\hat{\\varphi}^2 - E_J \\cos(\\hat{\\varphi} - \\varphi_{\\text{ext}})$$\n\n"
                "where $\\varphi_{\\text{ext}} = 2\\pi \\Phi_{\\text{ext}} / \\Phi_0$ and $(E_C, E_J, E_L) = (1.0, 4.0, 0.5)\\,\\text{GHz}$."
            ),
            status=EpistemicStatus.VERIFIED,
            regime={"$E_C$ (GHz)": 1.0, "$E_J$ (GHz)": 4.0, "$E_L$ (GHz)": 0.5},
            artifacts=[ArtifactRef(file="solvers/fluxonium_sweep.py", line_start=11, line_end=22)],
            tags=["hamiltonian", "conventions"],
            conventions_sha256=conv_sha,
            curated_by="researcher",
            cluster="Hamiltonian & Conventions",
            priority=ClaimPriority.CORE,
            spine_order=1,
            priority_rationale="Defines the heavy-fluxonium model Hamiltonian and circuit energy parameters used across all downstream spectra and readout claims.",
        ),
        ClaimNode(
            id="C-HAM-02",
            kind=ClaimKind.ASSUMPTION,
            title=r"Harmonic Oscillator Basis Parameterization ($\ell_{\text{osc}} = (8 E_C / E_L)^{1/4}$)",
            summary=r"Quadratic diagonalization sets $\ell_{\text{osc}} = (8 E_C / E_L)^{1/4} \approx 2.00$ and bare spacing $\omega_{\text{osc}} = 2.00\,\text{GHz}$.",
            statement=(
                "Diagonalizing the quadratic part $4 E_C \\hat{n}^2 + \\frac{1}{2} E_L \\hat{\\varphi}^2$ defines "
                "oscillator length $\\ell_{\\text{osc}} = (8 E_C / E_L)^{1/4} \\approx 2.00$ and bare spacing $\\omega_{\\text{osc}} = \\sqrt{8 E_C E_L} = 2.00\\,\\text{GHz}$."
            ),
            status=EpistemicStatus.VERIFIED,
            regime={"$\\omega_{\\text{osc}}$ (GHz)": 2.0},
            artifacts=[ArtifactRef(file="solvers/fluxonium_sweep.py", line_start=13)],
            tags=["basis", "conventions"],
            conventions_sha256=conv_sha,
            curated_by="curator",
            cluster="Hamiltonian & Conventions",
            priority=ClaimPriority.SUPPORTING,
            priority_rationale="Technical basis parameterization supporting exact numerical diagonalization.",
        ),
        ClaimNode(
            id="C-HAM-03",
            kind=ClaimKind.ANALYTIC,
            title=r"Parity Selection Rule at Half-Flux Sweet Spot ($\Phi_{\text{ext}} = 0.5\,\Phi_0$)",
            summary=r"Phase parity $\hat{\Pi}$ commutes with $H$ at half flux, forcing $|\langle 0|\hat{n}|2\rangle| = 0$ between same-parity states.",
            statement=(
                "At $\\Phi_{\\text{ext}} = 0.5\\,\\Phi_0$, the Hamiltonian commutes with phase parity $\\hat{\\Pi}: \\hat{\\varphi} \\mapsto -\\hat{\\varphi}$, "
                "forcing odd-parity operators $\\hat{n}$ and $\\hat{\\varphi}$ to vanish between same-parity eigenstates ($|\\langle 0|\\hat{n}|2\\rangle| = 0$)."
            ),
            status=EpistemicStatus.VERIFIED,
            regime={"$\\Phi_{\\text{ext}} / \\Phi_0$": 0.5},
            artifacts=[ArtifactRef(hdf5_path="outputs/fluxonium.h5#n_matrix")],
            tags=["symmetry", "selection-rules"],
            conventions_sha256=conv_sha,
            curated_by="curator",
            cluster="Hamiltonian & Conventions",
            priority=ClaimPriority.SUPPORTING,
            priority_rationale="Symmetry lemma underlying the protected charge matrix element at half flux.",
        ),
        ClaimNode(
            id="C-HAM-04",
            kind=ClaimKind.ASSUMPTION,
            title=r"Dispersive Shift Convention Relative to Ground State ($\chi_0 \equiv 0$)",
            summary=r"Resonator shifts are booked relative to the ground state as $\chi_{01}/2\pi = (\omega_{r,1} - \omega_{r,0})/2\pi$, matching `scqubits`.",
            statement=(
                "We book bare Lamb shifts separately and report state-dependent resonator shifts relative to the ground state, "
                "$\\chi_{01}/2\\pi = (\\omega_{r,1} - \\omega_{r,0})/2\\pi$, matching the `scqubits` convention."
            ),
            status=EpistemicStatus.STALE,
            regime={"$\\chi_0$": 0.0},
            artifacts=[ArtifactRef(file="lemmata/conventions.yaml")],
            tags=["conventions", "readout"],
            conventions_sha256="outdated-sha-before-sync",
            curated_by="curator",
            cluster="Hamiltonian & Conventions",
            priority=ClaimPriority.SUPPORTING,
            priority_rationale="Convention lock needed to compare dispersive shifts consistently across solvers.",
        ),
        ClaimNode(
            id="C-HAM-05",
            kind=ClaimKind.NUMERIC,
            title=r"Strong-Drive RWA Fails Near $\Phi_{\text{ext}} = 0.5\,\Phi_0$",
            summary=r"Single-tone RWA fails for $\Omega_d / f_{01} > 0.25$ at half flux, causing $>18\%$ Bloch-Siegert error and $|1\rangle \to |2\rangle$ leakage.",
            statement=(
                "The single-tone rotating-wave approximation breaks down once $\\Omega_d / f_{01} > 0.25$ at the half-flux sweet spot, "
                "introducing $>18\\%$ Bloch-Siegert frequency error and $|1\\rangle \\to |2\\rangle$ leakage."
            ),
            status=EpistemicStatus.REFUTED,
            regime={"$\\Omega_d / f_{01}$": [0.25, 0.8]},
            artifacts=[ArtifactRef(file="lemmata/BACKTRACKS.md")],
            tags=["rwa", "negative-result"],
            conventions_sha256=conv_sha,
            curated_by="researcher",
            cluster="Hamiltonian & Conventions",
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Ruled-out strong-drive RWA approximation retained to prevent repeating invalid single-tone fits.",
        ),
        # Cluster 2: Spectrum & Convergence (5 claims)
        ClaimNode(
            id="C-SPEC-01",
            kind=ClaimKind.NUMERIC,
            title=r"Sweet-Spot Qubit Frequency $f_{01} = 0.4873\,\text{GHz}$ at $\Phi_{\text{ext}} = 0.5\,\Phi_0$",
            summary=r"Half-flux transition reaches $f_{01} = 0.4873\,\text{GHz}$ with anharmonicity $f_{12} - f_{01} = 2.84\,\text{GHz}$.",
            statement=(
                "At the half-flux sweet spot $\\Phi_{\\text{ext}} = 0.5\\,\\Phi_0$, the lowest transition frequency reaches its minimum "
                "$f_{01} = 0.4873\\,\\text{GHz}$ with anharmonicity $f_{12} - f_{01} = 2.84\\,\\text{GHz}$, ensuring large separation from plasmon modes."
            ),
            status=EpistemicStatus.VERIFIED,
            regime={"$\\Phi_{\\text{ext}} / \\Phi_0$": 0.5, "$N_{\\text{cut}}$": 80},
            artifacts=[
                ArtifactRef(file="figs/fluxonium_spectrum.png"),
                ArtifactRef(hdf5_path="outputs/fluxonium.h5#energies"),
                ArtifactRef(run_id=single_run_id),
            ],
            tags=["spectrum", "sweetspot"],
            conventions_sha256=conv_sha,
            curated_by="curator",
            cluster="Spectrum & Convergence",
            priority=ClaimPriority.CORE,
            spine_order=2,
            priority_rationale="Establishes the headline half-flux qubit frequency and plasmon separation.",
        ),
        ClaimNode(
            id="C-SPEC-02",
            kind=ClaimKind.NUMERIC,
            title=r"Harmonic Cutoff $N_{\text{cut}} \ge 50$ Converges $f_{01}$ Within $10^{-4}\,\text{GHz}$",
            summary=r"Harmonic cutoff $N_{\text{cut}} \ge 50$ converges $f_{01}$ below $10^{-4}\,\text{GHz}$, reaching $12.4\,\text{Hz}$ residual at $N_{\text{cut}} = 80$.",
            statement=(
                "Sweeping the harmonic-basis dimension across $N_{\\text{cut}} \\in \\{20, 35, 50, 70, 90\\}$ shows exponential convergence "
                "$|\\Delta f_{01}| < 10^{-4}\\,\\text{GHz}$ for $N_{\\text{cut}} \\ge 50$ and $12.4\\,\\text{Hz}$ residual error at $N_{\\text{cut}} = 80$."
            ),
            status=EpistemicStatus.VERIFIED,
            regime={"$N_{\\text{cut}}$": [50, 90]},
            artifacts=[
                ArtifactRef(file="figs/fluxonium_cutoff_convergence.png"),
                ArtifactRef(run_id=single_run_id),
            ],
            tags=["convergence", "numerics"],
            conventions_sha256=conv_sha,
            curated_by="curator",
            cluster="Spectrum & Convergence",
            priority=ClaimPriority.SUPPORTING,
            priority_rationale="Numerical convergence proof certifying basis truncation accuracy for the spectrum spine.",
        ),
        ClaimNode(
            id="C-SPEC-03",
            kind=ClaimKind.NUMERIC,
            title=r"Suppressed Charge Matrix Element $|\langle 0|\hat{n}|1\rangle| = 0.0412$ Extends $T_1$",
            summary=r"Barrier tunneling reduces $|\langle 0|\hat{n}|1\rangle| = 0.0412$ at half flux, suppressing dielectric loss while keeping plasmon coupling strong.",
            statement=(
                "Tunneling suppression across the Josephson barrier reduces $|\\langle 0|\\hat{n}|1\\rangle| = 0.0412$ at $\\Phi_{\\text{ext}} = 0.5\\,\\Phi_0$, "
                "protecting the computational subspace from dielectric loss while keeping plasmon transitions strongly coupled."
            ),
            status=EpistemicStatus.PROPOSED,
            regime={"$\\Phi_{\\text{ext}} / \\Phi_0$": 0.5},
            artifacts=[ArtifactRef(hdf5_path="outputs/fluxonium.h5#n_matrix")],
            tags=["coherence", "matrix-elements"],
            conventions_sha256=conv_sha,
            curated_by="curator",
            cluster="Spectrum & Convergence",
            priority=ClaimPriority.CORE,
            spine_order=3,
            priority_rationale="Core physical mechanism explaining dielectric-loss protection alongside strong plasmon coupling.",
        ),
        ClaimNode(
            id="C-SPEC-04",
            kind=ClaimKind.NUMERIC,
            title=r"Two-Tone Spectroscopy Map Across $\Phi_{\text{ext}} \in [0, 0.5]\,\Phi_0$",
            summary=r"50-point sweep maps the $f_{01}$, $f_{02}$, and $f_{12}$ transition branches across $\Phi_{\text{ext}} \in [0, 0.5]\,\Phi_0$.",
            statement=(
                "Full 50-point fluxonium transition map displaying $f_{01}$, $f_{02}$, and $f_{12}$ branches over the full half-flux period."
            ),
            status=EpistemicStatus.VERIFIED,
            regime={"$\\Phi_{\\text{ext}} / \\Phi_0$": [0.0, 0.5]},
            artifacts=[ArtifactRef(file="figs/fluxonium_spectrum.png")],
            tags=["figure", "spectrum"],
            conventions_sha256=conv_sha,
            curated_by="curator",
            cluster="Spectrum & Convergence",
            priority=ClaimPriority.SUPPORTING,
            priority_rationale="Summary spectroscopy figure illustrating the verified transition branches.",
        ),
        ClaimNode(
            id="C-SPEC-05",
            kind=ClaimKind.NUMERIC,
            title=r"Truncation at $N_{\text{cut}} = 20$ Underestimates Sweet-Spot Tunneling",
            summary=r"Truncating at $N_{\text{cut}} = 20$ introduces a $+20.5\,\text{MHz}$ systematic error in $f_{01}$ at half flux.",
            statement=(
                "Using only $N_{\\text{cut}} = 20$ harmonic states introduces a $+20.5\\,\\text{MHz}$ systematic error in $f_{01}$ "
                "and must not be used for quantitative dispersive-shift predictions."
            ),
            status=EpistemicStatus.REFUTED,
            regime={"$N_{\\text{cut}}$": 20},
            artifacts=[ArtifactRef(file="figs/fluxonium_cutoff_convergence.png")],
            tags=["convergence", "pitfall"],
            conventions_sha256=conv_sha,
            curated_by="curator",
            cluster="Spectrum & Convergence",
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Refuted low-cutoff truncation retained as an explicit numerical pitfall.",
        ),
        # Cluster 3: Dispersive Readout (5 claims)
        ClaimNode(
            id="C-DISP-01",
            kind=ClaimKind.NUMERIC,
            title=r"Peak Dispersive Shift $\chi_{01}/2\pi = -2.20\,\text{MHz}$ Near $\Phi_{\text{ext}} = 0.5\,\Phi_0$",
            summary=r"Virtual plasmon hybridization with a $7.1\,\text{GHz}$ resonator yields $\chi_{01}/2\pi = -2.20\,\text{MHz}$ even though $f_{01} \ll f_r$.",
            statement=(
                "Virtual hybridization of $|1\\rangle \\leftrightarrow |2\\rangle$ and $|0\\rangle \\leftrightarrow |3\\rangle$ with a $7.1\\,\\text{GHz}$ "
                "readout resonator yields $\\chi_{01}/2\\pi = -2.20\\,\\text{MHz}$ even though $f_{01} \\ll f_r$."
            ),
            status=EpistemicStatus.PROPOSED,
            regime={"$f_r$ (GHz)": 7.1, "$\\Phi_{\\text{ext}} / \\Phi_0$": 0.5},
            artifacts=[ArtifactRef(file="figs/fluxonium_dispersive_shift.png")],
            tags=["dispersive-readout", "chi"],
            conventions_sha256=conv_sha,
            curated_by="curator",
            cluster="Dispersive Readout",
            priority=ClaimPriority.CORE,
            spine_order=4,
            priority_rationale="Headline readout result showing sizable dispersive shift via virtual plasmon hybridization.",
        ),
        ClaimNode(
            id="C-DISP-02",
            kind=ClaimKind.ANALYTIC,
            title=r"Second-Order Perturbative Formula for $\chi_{01}/2\pi$",
            summary=r"Second-order charge perturbation agrees with exact joint diagonalization within $4\%$ for $g/2\pi \le 80\,\text{MHz}$.",
            statement=(
                "Summing virtual charge-coupled transitions gives:\n\n"
                "$$\\chi_{01} = g^2 \\sum_{k \\neq 1} |n_{1k}|^2 \\frac{2\\omega_{1k}}{\\omega_{1k}^2 - \\omega_r^2} - g^2 \\sum_{k \\neq 0} |n_{0k}|^2 \\frac{2\\omega_{0k}}{\\omega_{0k}^2 - \\omega_r^2}$$\n\n"
                "which agrees with exact joint diagonalization within $4\\%$ for $g/2\\pi \\le 80\\,\\text{MHz}$."
            ),
            status=EpistemicStatus.STALE,
            regime={"$g/2\\pi$ (MHz)": [20.0, 80.0]},
            artifacts=[ArtifactRef(file="figs/fluxonium_dispersive_shift.png")],
            tags=["perturbation-theory", "readout"],
            conventions_sha256=conv_sha,
            curated_by="curator",
            cluster="Dispersive Readout",
            priority=ClaimPriority.SUPPORTING,
            priority_rationale="Analytical perturbation check supporting the numerical dispersive shift.",
        ),
        ClaimNode(
            id="C-DISP-03",
            kind=ClaimKind.NUMERIC,
            title=r"Critical Photon Number $n_{\text{crit}} > 40$ Suppresses Measurement-Induced State Transitions",
            summary=r"Large qubit-resonator detuning sustains $n_{\text{crit}} > 40$ without triggering early $|1\rangle \to |4\rangle$ resonances.",
            statement=(
                "Large detuning between the computational qubit transition $f_{01}$ and readout resonator $f_r = 7.1\\,\\text{GHz}$ "
                "supports high-power dispersive readout without inducing early $|1\\rangle \\to |4\\rangle$ resonances."
            ),
            status=EpistemicStatus.PROPOSED,
            regime={"$n_{\\text{phot}}$": [5, 40]},
            artifacts=[ArtifactRef(hdf5_path="outputs/fluxonium.h5#states")],
            tags=["readout", "mist"],
            conventions_sha256=conv_sha,
            curated_by="curator",
            cluster="Dispersive Readout",
            priority=ClaimPriority.SUPPORTING,
            priority_rationale="Follow-on high-power MIST estimate not yet verified across full Floquet branch tracking.",
        ),
        ClaimNode(
            id="C-DISP-04",
            kind=ClaimKind.ASSUMPTION,
            title=r"Optimal Readout Operating Window ($\Phi_{\text{ext}} \in [0.46, 0.50]\,\Phi_0$)",
            summary=r"Biasing within $\pm 0.04\,\Phi_0$ of half flux keeps $|\chi_{01}/2\pi| > 1.8\,\text{MHz}$ while suppressing first-order flux noise.",
            statement=(
                "Operating within $\\pm 0.04\\,\\Phi_0$ of the sweet spot maintains $|\\chi_{01}/2\\pi| > 1.8\\,\\text{MHz}$ "
                "while suppressing first-order flux noise dephasing."
            ),
            status=EpistemicStatus.STALE,
            regime={"$\\Phi_{\\text{ext}} / \\Phi_0$": [0.46, 0.50]},
            artifacts=[ArtifactRef(file="figs/fluxonium_dispersive_shift.png")],
            tags=["regime", "readout"],
            conventions_sha256=conv_sha,
            curated_by="curator",
            cluster="Dispersive Readout",
            priority=ClaimPriority.SUPPORTING,
            priority_rationale="Candidate operating window pending refreshed dispersive-shift verification.",
        ),
        ClaimNode(
            id="C-DISP-05",
            kind=ClaimKind.QUESTION,
            title=r"Does Purcell Loss Through $f_r = 7.1\,\text{GHz}$ Limit $T_1$ Above $1\,\text{ms}$?",
            summary=r"Does $g/2\pi = 80\,\text{MHz}$ require a bandpass Purcell filter to sustain $T_1 > 1\,\text{ms}$ at half flux?",
            statement=(
                "Quantify whether capacitive coupling $g/2\\pi = 80\\,\\text{MHz}$ requires a dedicated bandpass Purcell filter "
                "to sustain $T_1 > 1\\,\\text{ms}$ at $\\Phi_{\\text{ext}} = 0.5\\,\\Phi_0$."
            ),
            status=EpistemicStatus.PROPOSED,
            regime={"$f_r$ (GHz)": 7.1},
            artifacts=[],
            tags=["question", "purcell"],
            conventions_sha256=conv_sha,
            curated_by="researcher",
            cluster="Dispersive Readout",
            priority=ClaimPriority.SUPPORTING,
            priority_rationale="Open downstream hardware-design question on Purcell filtering.",
        ),
    ]

    for node in claims_spec:
        kg.upsert_node(node, actor="fixture")

    edges_spec: list[KnowledgeEdge] = [
        KnowledgeEdge(source="C-HAM-02", target="C-HAM-01", kind=EdgeKind.DERIVED_FROM, note="quadratic basis"),
        KnowledgeEdge(source="C-HAM-03", target="C-HAM-01", kind=EdgeKind.DERIVED_FROM, note="parity symmetry"),
        KnowledgeEdge(source="C-SPEC-01", target="C-HAM-01", kind=EdgeKind.DEPENDS_ON, note="circuit Hamiltonian"),
        KnowledgeEdge(source="C-SPEC-01", target="C-HAM-02", kind=EdgeKind.ASSUMES, note="oscillator truncation"),
        KnowledgeEdge(source="C-SPEC-02", target="C-SPEC-01", kind=EdgeKind.SUPPORTS, note="N_cut >= 50 convergence"),
        KnowledgeEdge(source="C-SPEC-03", target="C-HAM-03", kind=EdgeKind.DEPENDS_ON, note="parity selection rules"),
        KnowledgeEdge(source="C-SPEC-04", target="C-SPEC-01", kind=EdgeKind.VISUALIZES, note="spectrum plot"),
        KnowledgeEdge(source="C-SPEC-02", target="C-SPEC-05", kind=EdgeKind.REFUTES, valence=-1.0, note="rules out N_cut=20"),
        KnowledgeEdge(source="C-DISP-01", target="C-SPEC-01", kind=EdgeKind.DEPENDS_ON, note="eigenfrequencies"),
        KnowledgeEdge(source="C-DISP-01", target="C-SPEC-03", kind=EdgeKind.DEPENDS_ON, note="charge matrix elements"),
        KnowledgeEdge(source="C-DISP-01", target="C-HAM-04", kind=EdgeKind.ASSUMES, note="chi_0 = 0 reference"),
        KnowledgeEdge(source="C-DISP-02", target="C-DISP-01", kind=EdgeKind.SUPPORTS, note="perturbative check"),
        KnowledgeEdge(source="C-DISP-03", target="C-DISP-01", kind=EdgeKind.DEPENDS_ON, note="dispersive shift"),
        KnowledgeEdge(source="C-DISP-04", target="C-DISP-01", kind=EdgeKind.VALID_IN, note="sweet-spot readout window"),
        KnowledgeEdge(source="C-DISP-05", target="C-DISP-03", kind=EdgeKind.DEPENDS_ON, note="Purcell constraint"),
    ]
    for edge in edges_spec:
        kg.add_edge(edge, actor="fixture")

    # Create 1 pending Knowledge PR proposal (testing Attention Queue + PR Diff Drawer)
    proposal = kg.propose_refactor(
        title=r"Sync $\chi_{01}/2\pi$ Readout Convention and Refresh Perturbative Formula",
        rationale=(
            "Conventions lock now pins `chi_convention: scqubits_relative_to_ground_zero`; "
            "propose refreshing C-HAM-04 and C-DISP-02 without overwriting researcher edits directly."
        ),
        operations=[
            {
                "op": "update_node",
                "node_id": "C-HAM-04",
                "fields": {
                    "status": EpistemicStatus.VERIFIED.value,
                    "conventions_sha256": conv_sha,
                },
            }
        ],
    )

    # 10. Cluster jobs (1 active pending Quest job, or idle empty list)
    jobs_payload: dict[str, Any] = {
        "updated_at": _utc_now(),
        "jobs": []
        if idle_cluster
        else [
            {
                "job_id": "4829104",
                "cluster": "quest",
                "name": "fluxonium_ncut_sweep",
                "state": "pending",
                "partition": "short",
                "elapsed": "00:00:00",
            }
        ],
    }
    (root / ".lemmata" / "cluster_jobs.json").write_text(
        json.dumps(jobs_payload, indent=2) + "\n", encoding="utf-8"
    )

    return {
        "fixture": "fluxonium",
        "workspace": str(root),
        "idle_cluster": idle_cluster,
        "figures": {
            "spectrum": {"path": str(fig_spec), "bytes": fig_spec.stat().st_size},
            "convergence": {"path": str(fig_conv), "bytes": fig_conv.stat().st_size},
            "dispersive": {"path": str(fig_disp), "bytes": fig_disp.stat().st_size},
        },
        "hdf5_path": str(h5_path),
        "studies": {"single_run_id": single_run_id, "sweep_run_count": len(sweep_run_ids)},
        "claims_count": len(claims_spec),
        "edges_count": len(edges_spec),
        "proposal_id": proposal.proposal_id,
        "receipt_id": receipt.receipt_id,
    }


# ---------------------------------------------------------------------------
# Fixture 2: Held-Out Transmon Readout & Purcell Filter Workspace
# ---------------------------------------------------------------------------


def _transmon_chi_mhz(delta_ghz: float, g_mhz: float, alpha_mhz: float = -240.0) -> float:
    """Transmon dispersive shift chi_01 / 2pi (MHz) = -g^2 * alpha / (Delta * (Delta + alpha))."""
    delta_mhz = delta_ghz * 1000.0
    denom = delta_mhz * (delta_mhz + alpha_mhz)
    if abs(denom) < 1e-6:
        return -5.0
    return round((g_mhz**2) * alpha_mhz / denom, 4)


def _transmon_purcell_t1_us(delta_ghz: float, g_mhz: float, kappa_r_mhz: float = 12.0, kappa_f_mhz: float = 180.0) -> float:
    """Purcell-filtered T1 (microseconds) for a transmon coupled to a filtered readout resonator."""
    delta_mhz = delta_ghz * 1000.0
    # gamma_P = kappa_r * (g / Delta)^2 / (1 + (2*Delta / kappa_f)^2)
    filter_supp = 1.0 + (2.0 * delta_mhz / kappa_f_mhz) ** 2
    gamma_mhz = kappa_r_mhz * ((g_mhz / delta_mhz) ** 2) / filter_supp
    t1_us = 1.0 / max(1e-9, 2.0 * math.pi * gamma_mhz)
    return round(min(t1_us, 1500.0), 2)


def build_transmon_heldout_fixture(
    target_dir: Path,
    *,
    idle_cluster: bool = False,
) -> dict[str, Any]:
    """Build the completely distinct held-out Transmon Dispersive Readout + Purcell Filter workspace.

    Used strictly in Milestone 8 to catch overfitting to the Fluxonium fixture.
    Includes >300 KiB PNGs, `$...$`/`$$...$$` LaTeX, 1-run + 24-run studies, multi-dataset `.h5`,
    10 Knowledge Graph claims across 2 clusters, 1 pending Knowledge PR, and Quest jobs state.
    """
    root = Path(target_dir).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    for rel in ("figs", "outputs", "solvers", "jobs", "lemmata/claims", "lemmata/receipts", ".lemmata", "runs"):
        (root / rel).mkdir(parents=True, exist_ok=True)

    # 1. Conventions lock
    conventions = ConventionLock(
        hbar="1",
        frequency_unit="GHz",
        energy_unit="GHz",
        time_unit="ns",
        fourier_sign="exp(-i*omega*t)",
        hamiltonian_factor="2*pi*f",
        chi_convention="scqubits_relative_to_ground_zero",
        lamb_booked_separately=True,
        bare_to_dressed_rule="max_overlap_branch_tracking",
        labels={
            "Delta_GHz": r"$\Delta_{qr}$ (GHz)",
            "g_qr_MHz": r"$g_{\text{qr}}/2\pi$ (MHz)",
            "chi_01_MHz": r"$\chi_{01}/2\pi$ (MHz)",
            "T1_Purcell_us": r"$T_1^{\text{Purcell}}$ ($\mu$s)",
        },
    )
    save_conventions(conventions, root / "lemmata" / "conventions.yaml")
    conv_sha = conventions.canonical_sha256()

    # 2. Harness config
    harness_cfg = LemmataConfig(
        project_name="transmon-purcell-heldout",
        domain="superconducting-qubits",
        hosts={
            "quest": HostProfile(
                name="Quest",
                ssh_alias="quest",
                role="compute_cluster",
                scheduler="slurm",
                work_root="$HOME/projects/transmon",
                scratch_root="/scratch/$USER/transmon",
                default_account="p00000",
                default_partition="short",
            )
        },
    )
    save_lemmata_config(harness_cfg, root / "lemmata" / "config.yaml")

    # 3. Solver file
    solver_path = root / "solvers" / "transmon_purcell.py"
    solver_path.write_text(
        '''"""Transmon–resonator dispersive shift and bandpass Purcell-filter T1 solver."""
# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))
# ASSERT_CONVENTION(chi_convention == scqubits_relative_to_ground_zero)

from __future__ import annotations


def purcell_t1_us(delta_ghz: float, g_mhz: float, kappa_r_mhz: float = 12.0, kappa_f_mhz: float = 180.0) -> float:
    delta_mhz = delta_ghz * 1000.0
    suppression = 1.0 + (2.0 * delta_mhz / kappa_f_mhz) ** 2
    gamma_mhz = kappa_r_mhz * ((g_mhz / delta_mhz) ** 2) / suppression
    return 1.0 / (6.283185307179586 * max(gamma_mhz, 1e-12))
''',
        encoding="utf-8",
    )

    # 4. Generate 2 real > 300 KiB high-DPI PNG plots
    delta_axis = np.linspace(0.8, 2.4, 220)
    g_axis = np.linspace(40.0, 140.0, 180)
    dm, gm = np.meshgrid(delta_axis, g_axis)
    chi_2d = np.abs((gm**2) * (-240.0) / ((dm * 1000.0) * (dm * 1000.0 - 240.0)))
    fig_chi = generate_high_dpi_plot(
        root / "figs" / "transmon_dispersive_chi.png",
        title="Transmon Dispersive Shift |chi_01 / 2pi| (MHz) vs Detuning & Coupling",
        xlabel="Qubit-Resonator Detuning Delta_qr (GHz)",
        ylabel="g_qr (MHz)",
        cbar_label="|chi_01| (MHz)",
        z_grid=np.log10(np.maximum(chi_2d, 0.05)),
        x_extent=(0.8, 2.4),
        y_extent=(40.0, 140.0),
        curves=[
            (delta_axis, 40.0 + 48.0 * (delta_axis - 0.8), "|chi_01| = 2.0 MHz contour", "#facc15", (250, 204, 21)),
            (delta_axis, 55.0 + 55.0 * (delta_axis - 0.8), "|chi_01| = 4.0 MHz contour", "#f97316", (249, 115, 22)),
        ],
        palette="viridis",
    )

    t1_2d = np.zeros_like(dm)
    for r_i in range(gm.shape[0]):
        for c_i in range(dm.shape[1]):
            t1_2d[r_i, c_i] = _transmon_purcell_t1_us(float(dm[r_i, c_i]), float(gm[r_i, c_i]))
    fig_t1 = generate_high_dpi_plot(
        root / "figs" / "transmon_purcell_t1.png",
        title="Bandpass Purcell-Filtered Transmon T1 Landscape (kappa_r=12 MHz, kappa_f=180 MHz)",
        xlabel="Qubit-Resonator Detuning Delta_qr (GHz)",
        ylabel="g_qr (MHz)",
        cbar_label="log10(T1 / us)",
        z_grid=np.log10(np.maximum(t1_2d, 1.0)),
        x_extent=(0.8, 2.4),
        y_extent=(40.0, 140.0),
        curves=[
            (delta_axis, np.full_like(delta_axis, 90.0), "Design slice g_qr = 90 MHz", "#22d3ee", (34, 211, 238)),
        ],
        palette="plasma",
    )

    # 5. Real multi-dataset HDF5 file (`outputs/transmon_readout.h5`) with 3 datasets
    h5_path = root / "outputs" / "transmon_readout.h5"
    deltas = [0.9, 1.2, 1.5, 1.8, 2.1, 2.4]
    gs = [60.0, 85.0, 110.0, 135.0]
    with h5py.File(h5_path, "w") as hf:
        chi_arr = np.array([[_transmon_chi_mhz(d, g) for d in deltas] for g in gs], dtype=np.float64)
        t1_arr = np.array([[_transmon_purcell_t1_us(d, g) for d in deltas] for g in gs], dtype=np.float64)
        s21 = (np.exp(1j * chi_arr * 0.25) * 0.92).astype(np.complex128)
        hf.create_dataset("chi_grid", data=chi_arr).attrs["units"] = "MHz"
        hf.create_dataset("purcell_t1", data=t1_arr).attrs["units"] = "us"
        hf.create_dataset("resonator_s21", data=s21).attrs["kind"] = "complex_transmission"

    # 6. Populate RunCards: 1-run study (unlabelled raw keys + >95 char intent) + 24-run 2D sweep
    run_store = LemmataRunStore(root)
    single_run_id = "run-transmon-nominal-001"
    run_store.log_run(
        RunCard(
            run_id=single_run_id,
            name="transmon_nominal_readout_point",
            status=RunStatus.SUCCESS,
            scientific_intent=(
                "Verify nominal transmon dispersive readout point, bandpass Purcell filter suppression "
                "factor, and Fock-space truncation stability at $\\Delta_{qr} = 1.5\\,\\text{GHz}$ "
                "without measurement-induced ionization"
            ),
            claim_ids=["T-DISP-01", "T-PURC-01"],
            logic_hash="transmon-single-001",
            conventions_sha256=conv_sha,
            parameters=ParameterSplit(
                physical={"Delta_GHz": 1.5, "g_qr_MHz": 85.0, "E_C_GHz": 0.24, "E_J_GHz": 14.2},
                numerical={"N_fock_cutoff": 24},
            ),
            observables={
                "abs_n_01_transmon": 1.82,
                "f01_GHz": 5.14,
                "T1_us": _transmon_purcell_t1_us(1.5, 85.0),
                "chi_01_MHz": _transmon_chi_mhz(1.5, 85.0),
            },
            source_files=["solvers/transmon_purcell.py"],
            health_checks=[
                ToleranceCheck(
                    name="fock_convergence",
                    value=3.1e-6,
                    tolerance=1e-4,
                    status=HealthStatus.PASS,
                )
            ],
            overall_health=HealthStatus.PASS,
            figures=["figs/transmon_purcell_t1.png"],
            hdf5_datasets=[
                "outputs/transmon_readout.h5#chi_grid",
                "outputs/transmon_readout.h5#purcell_t1",
                "outputs/transmon_readout.h5#resonator_s21",
            ],
            pinned=True,
            tags=["transmon", "purcell"],
            host="local",
            started_at="2026-12-19T20:00:00+00:00",
            runtime_seconds=0.9,
        )
    )

    sweep_count = 0
    for d_val in deltas:
        for g_val in gs:
            sweep_count += 1
            chi_v = _transmon_chi_mhz(d_val, g_val)
            t1_v = _transmon_purcell_t1_us(d_val, g_val)
            ok = t1_v >= 120.0
            run_store.log_run(
                RunCard(
                    run_id=f"run-transmon-2d-{sweep_count:03d}",
                    name=f"transmon_d{d_val:.1f}_g{int(g_val)}",
                    status=RunStatus.SUCCESS,
                    scientific_intent=(
                        "Sweep transmon detuning $\\Delta_{qr}$ and coupling $g_{\\text{qr}}$ to optimize "
                        "dispersive shift $\\chi_{01}/2\\pi$ and Purcell-limited $T_1^{\\text{Purcell}}$"
                    ),
                    claim_ids=["T-DISP-01", "T-PURC-02"],
                    logic_hash="transmon-sweep-24",
                    conventions_sha256=conv_sha,
                    parameters=ParameterSplit(
                        physical={"Delta_GHz": d_val, "g_qr_MHz": g_val},
                        numerical={"N_fock": 24},
                    ),
                    observables={
                        "chi_01_MHz": chi_v,
                        "T1_Purcell_us": t1_v,
                    },
                    primary_observable="chi_01_MHz",
                    observable_labels={
                        "chi_01_MHz": r"$\chi_{01}/2\pi$ (MHz)",
                        "T1_Purcell_us": r"$T_1^{\text{Purcell}}$ ($\mu$s)",
                    },
                    parameter_labels={
                        "Delta_GHz": r"$\Delta_{qr}$ (GHz)",
                        "g_qr_MHz": r"$g_{\text{qr}}/2\pi$ (MHz)",
                        "num.N_fock": r"$N_{\text{Fock}}$",
                    },
                    source_files=["solvers/transmon_purcell.py"],
                    overall_health=HealthStatus.PASS if ok else HealthStatus.WARN,
                    figures=["figs/transmon_dispersive_chi.png", "figs/transmon_purcell_t1.png"],
                    hdf5_datasets=[
                        "outputs/transmon_readout.h5#chi_grid",
                        "outputs/transmon_readout.h5#purcell_t1",
                        "outputs/transmon_readout.h5#resonator_s21",
                    ],
                    tags=[
                        r"study:Transmon $\Delta_{qr} \times g_{\text{qr}}$ Readout Sweep",
                        "transmon",
                    ],
                    host="local",
                    started_at=f"2026-12-19T20:{sweep_count:02d}:00+00:00",
                    runtime_seconds=0.32,
                )
            )

    # 7. Signed VerificationReceipt
    gate = PhysicsVerificationGate(root)
    receipt = gate.verify_contract(
        VerificationContract(
            contract_id="transmon-purcell-check",
            title="Transmon Dispersive Readout Verification",
            required_invariants=["no_nan_inf", "conventions_match"],
        ),
        metrics={"chi_01_MHz": -0.916, "T1_Purcell_us": 428.5},
        source_files=[solver_path],
        run_id=single_run_id,
    )

    # 8. 10 Knowledge Graph claims across 2 clusters
    kg = KnowledgeGraphEngine(root)
    t_claims: list[ClaimNode] = [
        # Cluster 1: Dispersive Shift & Coupling (5 claims)
        ClaimNode(
            id="T-DISP-01",
            kind=ClaimKind.ASSUMPTION,
            title=r"Jaynes–Cummings Transmon–Resonator Coupling ($g_{\text{qr}}$)",
            summary=r"Coupled transmon-resonator model uses $H_{\text{JC}}$ with $\alpha/2\pi = -240\,\text{MHz}$ and $f_{01} = 5.14\,\text{GHz}$.",
            statement=(
                "The coupled transmon–resonator system in the straddling-free dispersive regime follows:\n\n"
                "$$H_{\\text{JC}} = \\omega_r a^\\dagger a + \\sum_j E_j |j\\rangle\\langle j| + g_{\\text{qr}}(a^\\dagger + a)\\hat{n}$$\n\n"
                "with anharmonicity $\\alpha/2\\pi = -240\\,\\text{MHz}$ and qubit frequency $f_{01} = 5.14\\,\\text{GHz}$."
            ),
            status=EpistemicStatus.VERIFIED,
            regime={"$\\alpha/2\\pi$ (MHz)": -240.0, "$f_{01}$ (GHz)": 5.14},
            artifacts=[ArtifactRef(file="solvers/transmon_purcell.py")],
            tags=["hamiltonian", "transmon"],
            conventions_sha256=conv_sha,
            curated_by="researcher",
            cluster="Dispersive Shift & Coupling",
            priority=ClaimPriority.CORE,
            spine_order=1,
            priority_rationale="Core coupled transmon-resonator Hamiltonian anchoring the readout study.",
        ),
        ClaimNode(
            id="T-DISP-02",
            kind=ClaimKind.NUMERIC,
            title=r"Dispersive Shift $\chi_{01}/2\pi = -0.92\,\text{MHz}$ at $\Delta_{qr} = 1.5\,\text{GHz}$",
            summary=r"At $g_{\text{qr}}/2\pi = 85\,\text{MHz}$ and $\Delta_{qr} = 1.5\,\text{GHz}$, dispersive shift reaches $\chi_{01}/2\pi = -0.92\,\text{MHz}$.",
            statement=(
                "At nominal coupling $g_{\\text{qr}}/2\\pi = 85\\,\\text{MHz}$ and detuning $\\Delta_{qr} = 1.5\\,\\text{GHz}$, "
                "the dispersive shift reaches $\\chi_{01}/2\\pi = -0.92\\,\\text{MHz}$, matching $|2\\chi_{01}| \\approx \\kappa_r / 6$."
            ),
            status=EpistemicStatus.VERIFIED,
            regime={"$\\Delta_{qr}$ (GHz)": 1.5, "$g_{\\text{qr}}/2\\pi$ (MHz)": 85.0},
            artifacts=[
                ArtifactRef(file="figs/transmon_dispersive_chi.png"),
                ArtifactRef(hdf5_path="outputs/transmon_readout.h5#chi_grid"),
            ],
            tags=["chi", "readout"],
            conventions_sha256=conv_sha,
            curated_by="curator",
            cluster="Dispersive Shift & Coupling",
            priority=ClaimPriority.CORE,
            spine_order=2,
            priority_rationale="Main dispersive shift result at the nominal readout operating point.",
        ),
        ClaimNode(
            id="T-DISP-03",
            kind=ClaimKind.NUMERIC,
            title=r"24-Point $\Delta_{qr} \times g_{\text{qr}}$ Sweep Maps Optimal Readout SNR",
            summary=r"24-run sweep maps $|\chi_{01}/2\pi|$ from $0.16$ to $7.36\,\text{MHz}$ across $\Delta_{qr} \in [0.9, 2.4]\,\text{GHz}$.",
            statement=(
                "Full 24-run sweep maps $|\\chi_{01}/2\\pi|$ from $0.16\\,\\text{MHz}$ up to $7.36\\,\\text{MHz}$ across "
                "$\\Delta_{qr} \\in [0.9, 2.4]\\,\\text{GHz}$ and $g_{\\text{qr}}/2\\pi \\in [60, 135]\\,\\text{MHz}$."
            ),
            status=EpistemicStatus.VERIFIED,
            regime={"$\\Delta_{qr}$ (GHz)": [0.9, 2.4]},
            artifacts=[ArtifactRef(file="figs/transmon_dispersive_chi.png")],
            tags=["sweep", "snr"],
            conventions_sha256=conv_sha,
            curated_by="curator",
            cluster="Dispersive Shift & Coupling",
            priority=ClaimPriority.SUPPORTING,
            priority_rationale="24-point parameter sweep substantiating the nominal readout choice.",
        ),
        ClaimNode(
            id="T-DISP-04",
            kind=ClaimKind.ANALYTIC,
            title=r"Two-Level Approximation Overestimates $\chi_{01}/2\pi$ by $6\times$",
            summary=r"Dropping $|2\rangle$ omits the destructive interference factor $\alpha / (\Delta_{qr} + \alpha)$ and overestimates $\chi_{01}$ by $6\times$.",
            statement=(
                "Ignoring the $|2\\rangle$ transmon level yields $\\chi_{\\text{TLS}} = g_{\\text{qr}}^2 / \\Delta_{qr}$, "
                "which misses the destructive interference factor $\\alpha / (\\Delta_{qr} + \\alpha)$."
            ),
            status=EpistemicStatus.REFUTED,
            regime={"$\\alpha/2\\pi$ (MHz)": -240.0},
            artifacts=[ArtifactRef(hdf5_path="outputs/transmon_readout.h5#chi_grid")],
            tags=["approximation", "refuted"],
            conventions_sha256=conv_sha,
            curated_by="curator",
            cluster="Dispersive Shift & Coupling",
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Refuted two-level approximation archived to warn against dropping the second excited state.",
        ),
        ClaimNode(
            id="T-DISP-05",
            kind=ClaimKind.NUMERIC,
            title=r"High-Power Readout Avoids Straddling Regime Above $\Delta_{qr} = 1.2\,\text{GHz}$",
            summary=r"Detuning $\Delta_{qr} \ge 1.2\,\text{GHz}$ keeps $n_{\text{crit}} > 45$ for $g_{\text{qr}}/2\pi \le 90\,\text{MHz}$.",
            statement=(
                "Keeping $\\Delta_{qr} \\ge 1.2\\,\\text{GHz}$ maintains $n_{\\text{crit}} = \\Delta_{qr}^2 / (4 g_{\\text{qr}}^2) > 45$ "
                "for $g_{\\text{qr}}/2\\pi \\le 90\\,\\text{MHz}$."
            ),
            status=EpistemicStatus.PROPOSED,
            regime={"$\\Delta_{qr}$ (GHz)": [1.2, 2.4]},
            artifacts=[ArtifactRef(hdf5_path="outputs/transmon_readout.h5#resonator_s21")],
            tags=["readout", "ncrit"],
            conventions_sha256=conv_sha,
            curated_by="curator",
            cluster="Dispersive Shift & Coupling",
            priority=ClaimPriority.SUPPORTING,
            priority_rationale="Unverified high-power straddling bound for future readout optimization.",
        ),
        # Cluster 2: Purcell Filter & T1 Decay (5 claims)
        ClaimNode(
            id="T-PURC-01",
            kind=ClaimKind.ANALYTIC,
            title=r"Bandpass Purcell Filter Extends $T_1^{\text{Purcell}}$ Quadratically in $\Delta_{qr}/\kappa_f$",
            summary=r"Matched bandpass Purcell filter ($\kappa_f/2\pi = 180\,\text{MHz}$) lifts $T_1^{\text{Purcell}}$ above $1\,\text{ms}$ at $\kappa_r/2\pi = 12\,\text{MHz}$.",
            statement=(
                "Adding a matched bandpass Purcell filter of linewidth $\\kappa_f/2\\pi = 180\\,\\text{MHz}$ suppresses spontaneous emission:\n\n"
                "$$T_1^{\\text{Purcell}} = \\frac{\\Delta_{qr}^2}{g_{\\text{qr}}^2 \\kappa_r} \\left(1 + \\frac{4\\Delta_{qr}^2}{\\kappa_f^2}\\right)$$\n\n"
                "lifting $T_1^{\\text{Purcell}}$ above $1\\,\\text{ms}$ without sacrificing $\\kappa_r/2\\pi = 12\\,\\text{MHz}$ readout speed."
            ),
            status=EpistemicStatus.VERIFIED,
            regime={"$\\kappa_r/2\\pi$ (MHz)": 12.0, "$\\kappa_f/2\\pi$ (MHz)": 180.0},
            artifacts=[ArtifactRef(file="solvers/transmon_purcell.py")],
            tags=["purcell", "t1"],
            conventions_sha256=conv_sha,
            curated_by="researcher",
            cluster="Purcell Filter & T1 Decay",
            priority=ClaimPriority.CORE,
            spine_order=3,
            priority_rationale="Core analytical result showing quadratic Purcell suppression with a matched bandpass filter.",
        ),
        ClaimNode(
            id="T-PURC-02",
            kind=ClaimKind.NUMERIC,
            title=r"Filtered $T_1^{\text{Purcell}} > 400\,\mu\text{s}$ Achieved Across Nominal Window",
            summary=r"24-point grid confirms $T_1^{\text{Purcell}} > 400\,\mu\text{s}$ throughout $\Delta_{qr} \ge 1.2\,\text{GHz}$ and $g_{\text{qr}}/2\pi \le 110\,\text{MHz}$.",
            statement=(
                "Numerical evaluation over the 24-point grid confirms $T_1^{\\text{Purcell}} > 400\\,\\mu\\text{s}$ "
                "throughout $\\Delta_{qr} \\ge 1.2\\,\\text{GHz}$ at $g_{\\text{qr}}/2\\pi \\le 110\\,\\text{MHz}$."
            ),
            status=EpistemicStatus.VERIFIED,
            regime={"$T_1^{\\text{Purcell}}$ ($\\mu$s)": [400.0, 1500.0]},
            artifacts=[
                ArtifactRef(file="figs/transmon_purcell_t1.png"),
                ArtifactRef(hdf5_path="outputs/transmon_readout.h5#purcell_t1"),
            ],
            tags=["t1", "evidence"],
            conventions_sha256=conv_sha,
            curated_by="curator",
            cluster="Purcell Filter & T1 Decay",
            priority=ClaimPriority.SUPPORTING,
            priority_rationale="Grid evidence verifying millisecond-scale filtered relaxation times.",
        ),
        ClaimNode(
            id="T-PURC-03",
            kind=ClaimKind.NUMERIC,
            title=r"Unfiltered $\kappa_r/2\pi = 12\,\text{MHz}$ Resonator Caps $T_1$ Below $5\,\mu\text{s}$",
            summary=r"Without a Purcell filter, bare single-mode decay limits $T_1$ to $4.1\,\mu\text{s}$ at the nominal readout point.",
            statement=(
                "Without the bandpass filter factor, bare single-mode Purcell decay at $\\Delta_{qr} = 1.5\\,\\text{GHz}$, "
                "$g_{\\text{qr}}/2\\pi = 85\\,\\text{MHz}$ limits $T_1$ to $4.1\\,\\mu\\text{s}$."
            ),
            status=EpistemicStatus.STALE,
            regime={"$\\kappa_r/2\\pi$ (MHz)": 12.0},
            artifacts=[ArtifactRef(file="figs/transmon_purcell_t1.png")],
            tags=["purcell", "baseline"],
            conventions_sha256=conv_sha,
            curated_by="curator",
            cluster="Purcell Filter & T1 Decay",
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Superseded unfiltered resonator baseline kept for historical contrast.",
        ),
        ClaimNode(
            id="T-PURC-04",
            kind=ClaimKind.ASSUMPTION,
            title=r"Fast Multiplexed Readout Operating Point ($g_{\text{qr}}/2\pi = 85\,\text{MHz}$, $\Delta_{qr} = 1.5\,\text{GHz}$)",
            summary=r"Nominal operating point targets $99.5\%$ single-shot readout fidelity in $220\,\text{ns}$ alongside $T_1^{\text{Purcell}} > 1\,\text{ms}$.",
            statement=(
                "Balances $99.5\\%$ single-shot readout assignment fidelity in $220\\,\\text{ns}$ against $T_1^{\\text{Purcell}} > 1\\,\\text{ms}$."
            ),
            status=EpistemicStatus.PROPOSED,
            regime={"$\\Delta_{qr}$ (GHz)": 1.5, "$g_{\\text{qr}}/2\\pi$ (MHz)": 85.0},
            artifacts=[ArtifactRef(run_id=single_run_id)],
            tags=["regime", "multiplexed"],
            conventions_sha256=conv_sha,
            curated_by="curator",
            cluster="Purcell Filter & T1 Decay",
            priority=ClaimPriority.SUPPORTING,
            priority_rationale="Target multiplexed operating window balancing fidelity against Purcell lifetime.",
        ),
        ClaimNode(
            id="T-PURC-05",
            kind=ClaimKind.QUESTION,
            title=r"Impact of Filter Detuning Drift ($\pm 30\,\text{MHz}$) on $T_1^{\text{Purcell}}$",
            summary=r"How sensitive are $T_1^{\text{Purcell}}$ and $\kappa_r$ to $\pm 30\,\text{MHz}$ fabrication scatter in the filter pole?",
            statement=(
                "Check sensitivity of $T_1^{\\text{Purcell}}$ and resonator linewidth $\\kappa_r$ to $\\pm 30\\,\\text{MHz}$ "
                "fabrication scatter in the bandpass Purcell filter pole."
            ),
            status=EpistemicStatus.PROPOSED,
            regime={"$\\delta f_f$ (MHz)": [-30.0, 30.0]},
            artifacts=[],
            tags=["fabrication", "question"],
            conventions_sha256=conv_sha,
            curated_by="researcher",
            cluster="Purcell Filter & T1 Decay",
            priority=ClaimPriority.SUPPORTING,
            priority_rationale="Open yield-sensitivity question for fabrication tolerances.",
        ),
    ]
    for node in t_claims:
        kg.upsert_node(node, actor="fixture")

    t_edges: list[KnowledgeEdge] = [
        KnowledgeEdge(source="T-DISP-02", target="T-DISP-01", kind=EdgeKind.DERIVED_FROM, note="Schrieffer-Wolff"),
        KnowledgeEdge(source="T-DISP-03", target="T-DISP-02", kind=EdgeKind.SUPPORTS, note="24-pt sweep"),
        KnowledgeEdge(source="T-DISP-02", target="T-DISP-04", kind=EdgeKind.REFUTES, valence=-1.0, note="includes |2> level"),
        KnowledgeEdge(source="T-DISP-05", target="T-DISP-02", kind=EdgeKind.DEPENDS_ON, note="detuning window"),
        KnowledgeEdge(source="T-PURC-01", target="T-DISP-01", kind=EdgeKind.DEPENDS_ON, note="cavity coupling"),
        KnowledgeEdge(source="T-PURC-02", target="T-PURC-01", kind=EdgeKind.SUPPORTS, note="grid validation"),
        KnowledgeEdge(source="T-PURC-02", target="T-PURC-03", kind=EdgeKind.SUPERSEDES, note="filtered replaces bare"),
        KnowledgeEdge(source="T-PURC-04", target="T-DISP-02", kind=EdgeKind.VALID_IN, note="chi target"),
        KnowledgeEdge(source="T-PURC-04", target="T-PURC-02", kind=EdgeKind.VALID_IN, note="T1 target"),
        KnowledgeEdge(source="T-PURC-05", target="T-PURC-04", kind=EdgeKind.DEPENDS_ON, note="yield margin"),
    ]
    for edge in t_edges:
        kg.add_edge(edge, actor="fixture")

    proposal = kg.propose_refactor(
        title=r"Promote $T_1^{\text{Purcell}}$ Baseline Claim T-PURC-03 to Verified",
        rationale="Analytical bare Purcell rate matches 24-run sweep boundary within 0.5%.",
        operations=[
            {
                "op": "update_node",
                "node_id": "T-PURC-03",
                "fields": {"status": EpistemicStatus.VERIFIED.value},
            }
        ],
    )

    jobs_payload: dict[str, Any] = {
        "updated_at": _utc_now(),
        "jobs": []
        if idle_cluster
        else [
            {
                "job_id": "4829210",
                "cluster": "quest",
                "name": "transmon_purcell_sweep",
                "state": "pending",
                "partition": "short",
                "elapsed": "00:00:00",
            }
        ],
    }
    (root / ".lemmata" / "cluster_jobs.json").write_text(
        json.dumps(jobs_payload, indent=2) + "\n", encoding="utf-8"
    )

    return {
        "fixture": "transmon",
        "workspace": str(root),
        "idle_cluster": idle_cluster,
        "figures": {
            "dispersive_chi": {"path": str(fig_chi), "bytes": fig_chi.stat().st_size},
            "purcell_t1": {"path": str(fig_t1), "bytes": fig_t1.stat().st_size},
        },
        "hdf5_path": str(h5_path),
        "studies": {"single_run_id": single_run_id, "sweep_run_count": sweep_count},
        "claims_count": len(t_claims),
        "edges_count": len(t_edges),
        "proposal_id": proposal.proposal_id,
        "receipt_id": receipt.receipt_id,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build adversarial/held-out physics eval fixtures.")
    parser.add_argument("--fixture", choices=("fluxonium", "transmon"), required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--idle-cluster", action="store_true")
    args = parser.parse_args(argv)
    if args.fixture == "fluxonium":
        summary = build_fluxonium_adversarial_fixture(args.out, idle_cluster=args.idle_cluster)
    else:
        summary = build_transmon_heldout_fixture(args.out, idle_cluster=args.idle_cluster)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

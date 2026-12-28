"""Estimate the length of charge intervals where either logical branch is excited."""
from concurrent.futures import ProcessPoolExecutor
from itertools import product
import os
from pathlib import Path

from branches import COUPLINGS, ladder
from common import h5py, np

# ASSERT_CONVENTION(frequency_unit == "GHz")
F = np.array([7000, 7100, 7180, 7200, 7220, *range(7230, 7340, 10),
              7340, 7360, 7400, 7450, 7500, 7600])/1000
INTERIOR = np.arange(7245, 7320, 10)/1000
LABELS = ("charge", "transition")
SEED = 124807
STEPS = 25
BASES = {14: (38, 4096), 16: (44, 1024), 18: (50, 512)}
FIELDS = ("first_ground", "first_excited", "lower", "higher", "onset", "separation")


def sample(args):
    f, g, q, levels, photons = args
    t, r, e, _ = ladder(f, g, q, levels, photons, STEPS)
    difference = t[:2] - np.arange(2)[:, None]
    indices = np.arange(STEPS+1)
    absent = STEPS+1
    first = np.min(np.where(difference >= 2, indices, absent), axis=1)
    low = np.min(np.where(difference >= 1.5, indices, absent))
    high = np.min(np.where(difference >= 2.5, indices, absent))
    onset = np.min(np.where(difference >= 2, r[:2], absent))
    chi = np.diff(e[:2, 10:12], axis=1)
    return *first, low, high, onset, 1000*(chi[1, 0]-chi[0, 0])


def collect(levels, interior=False):
    """Cache complete rows for plot-only replay and for comparing matched samples."""
    photons, size = BASES[levels]
    charges = np.random.default_rng(SEED).uniform(0, .5, size)
    grid = INTERIOR if interior else F
    prefix = "midpoint" if interior else "sample"
    path = Path("runs") / f"{prefix}_{levels}.h5"
    with h5py.File(path, "a") as h, ProcessPoolExecutor(int(os.getenv("WORKERS","1"))) as workers:
        if "q" not in h:
            h["q"] = charges
            h["frequency"] = grid
            h.attrs.update(photons=photons, levels=levels, steps=STEPS, fields=FIELDS)
        assert np.array_equal(h["q"][:], charges) and np.array_equal(h["frequency"][:], grid)
        for i, fr in enumerate(grid):
            for key, g in zip(LABELS, COUPLINGS):
                k = f"{key}/{i}"
                if k in h:
                    continue
                rows = np.array(list(workers.map(sample, product([fr], [g], charges, [levels],
                                                               [photons]), chunksize=6)))
                assert rows.shape == (size, len(FIELDS)) and np.isfinite(rows).all()
                h.create_dataset(k, data=rows, compression="gzip", shuffle=True)
                h.flush()
                print(levels, key, fr, (rows[:,:2].min(axis=1)<=STEPS).sum(),
                      (rows[:,4]<=20).sum(), np.median(rows[:,5]),flush=True)


if __name__ == "__main__":
    for n in os.environ["LEVELS"].split(","):
        collect(int(n), interior=os.getenv("INTERIOR") == "1")

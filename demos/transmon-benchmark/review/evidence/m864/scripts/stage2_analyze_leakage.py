"""Analyze high-level leakage P_{>=3} from Stage 2 Floquet sweep."""
import json
import h5py
import numpy as np


def main():
    with h5py.File("runs/stage2_floquet_sweep.h5", "r") as f:
        fd_grid = f["fd_GHz"][:]
        n_bar_grid = f["n_bar"][:]
        leak0 = f["leak0"][:]
        leak1 = f["leak1"][:]
        n_crit = f["n_crit_g01"][:]

    worst_leak = np.maximum(np.max(leak0, axis=2), np.max(leak1, axis=2))
    med_leak = np.maximum(np.median(leak0, axis=2), np.median(leak1, axis=2))

    thresh = 0.01
    n_leak_worst = np.zeros(len(fd_grid), dtype=np.int64)
    n_leak_med = np.zeros(len(fd_grid), dtype=np.int64)
    for i in range(len(fd_grid)):
        fw = np.where(worst_leak[i] > thresh)[0]
        n_leak_worst[i] = int(n_bar_grid[fw[0]] - 1) if len(fw) > 0 else int(n_bar_grid[-1])
        fm = np.where(med_leak[i] > thresh)[0]
        n_leak_med[i] = int(n_bar_grid[fm[0]] - 1) if len(fm) > 0 else int(n_bar_grid[-1])

    print("High-level leakage P_{>=3} <= 1% ceiling:")
    print("  fd_GHz | n_crit(g01) | n_leak_med | n_leak_worst")
    for i in range(len(fd_grid)):
        print(f"  {fd_grid[i]:6.2f} | {n_crit[i]:11.1f} | {n_leak_med[i]:10d} | {n_leak_worst[i]:12d}")

    best_idx = int(np.argmax(n_leak_worst))
    metrics = {
        "best_fd_GHz": float(fd_grid[best_idx]),
        "best_n_leak_worst": int(n_leak_worst[best_idx]),
        "best_n_leak_med": int(n_leak_med[best_idx]),
        "best_n_crit_g01": float(n_crit[best_idx]),
    }
    print("METRICS_JSON:" + json.dumps(metrics))


if __name__ == "__main__":
    main()

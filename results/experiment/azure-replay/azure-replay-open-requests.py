#!/usr/bin/python

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
from pathlib import Path


def maybe_plot(series_name, label, **kwargs):
    path = Path(series_name)
    if path.exists():
        data = np.loadtxt(path)
        if data.ndim == 1:
            data = np.expand_dims(data, axis=0)
        plt.plot(data[:, 0], data[:, 1], label=label, **kwargs)


def maybe_plot_with_fallback(preferred_name, legacy_name, label, **kwargs):
    preferred_path = Path(preferred_name)
    if preferred_path.exists():
        data = np.loadtxt(preferred_path)
        if data.ndim == 1:
            data = np.expand_dims(data, axis=0)
        plt.plot(data[:, 0], data[:, 1], label=label, **kwargs)
        return
    maybe_plot(legacy_name, label, **kwargs)

# he_stock is there only when both Herac modes are compared; then he is the pool.
# With he_zc (the pool with zero-copy), he is the pool without it.
HERAC = ("Herac pool, no zero-copy" if Path("he_zc_open_requests.txt").exists() else
         "Herac pool" if Path("he_stock_open_requests.txt").exists() else "Herac")
matplotlib.rcParams.update({'font.size': 16})
plt.rcParams["figure.figsize"] = (10, 4)
maybe_plot_with_fallback("ow_open_requests.txt", "cr_open_requests.txt", "OpenWhisk", linestyle="-", marker="x", markersize=10, markevery=10, linewidth=3, color="tab:green")
maybe_plot_with_fallback("kn_open_requests.txt", "knative_open_requests.txt", "Knative", linestyle="--", marker="o", markersize=10, markevery=10, linewidth=3, color="tab:red")
maybe_plot("he_open_requests.txt", HERAC, linestyle="-.", linewidth=3, color="tab:blue")
maybe_plot("he_zc_open_requests.txt", "Herac pool, zero-copy", linestyle="-", linewidth=3, color="#c2255c")
maybe_plot("he_park_open_requests.txt", "Herac park", linestyle="-", linewidth=3, color="#5b2a86")
maybe_plot("he_detach_open_requests.txt", "Herac detach", linestyle=(0, (4, 1)), linewidth=3, color="#c2255c")
maybe_plot("he_stock_open_requests.txt", "Herac stock", linestyle="--", linewidth=3, color="#00b894")
maybe_plot_with_fallback("hy_open_requests.txt", "gv_dc_open_requests.txt", "Hydra", linestyle=":", linewidth=3, color="tab:orange")
maybe_plot_with_fallback("hy_fork_open_requests.txt", "gv_fork_open_requests.txt", "Hydra Fork", linestyle="-", marker="|", markersize=10, markevery=10, linewidth=3)
maybe_plot("ph_open_requests.txt", "Photons", linestyle="--", linewidth=3)
maybe_plot_with_fallback("hy_snap_open_requests.txt", "gv_snap_open_requests.txt", "Hydra Snapshot", linestyle="-", linewidth=3)
plt.xlabel("Time (s)")
plt.ylabel("Open Requests")
plt.grid()
plt.legend(ncol=2, loc='lower center', bbox_to_anchor=(0.5, 1), frameon=False)
plt.tight_layout()
plt.savefig("azure-replay-open-requests.pdf")
plt.savefig("azure-replay-open-requests.png")
plt.show()

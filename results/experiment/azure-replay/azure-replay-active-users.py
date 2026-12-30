#!/usr/bin/python

import re

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
from pathlib import Path


def seconds(series_name, count):
    """Time of each sample. They come later than every second when the machine is busy."""
    times = Path(re.sub(r"_[a-z]+(_lambdas|_users)?\.txt$", "_open_requests.txt", series_name))
    if times.exists():
        column = np.atleast_2d(np.loadtxt(times))[:, 0]
        if len(column) == count:
            return column
    return np.arange(count)


def maybe_plot(series_name, label, **kwargs):
    path = Path(series_name)
    if path.exists():
        values = np.loadtxt(path)
        plt.plot(seconds(series_name, len(values)), values, label=label, **kwargs)


def maybe_plot_with_fallback(preferred_name, legacy_name, label, **kwargs):
    preferred_path = Path(preferred_name)
    if preferred_path.exists():
        values = np.loadtxt(preferred_path)
        plt.plot(seconds(preferred_name, len(values)), values, label=label, **kwargs)
        return
    maybe_plot(legacy_name, label, **kwargs)

# he_stock is there only when both Herac modes are compared; then he is the pool.
# With he_zc (the pool with zero-copy), he is the pool without it.
HERAC = ("Herac pool, no zero-copy" if Path("he_zc_footprint.txt").exists() else
         "Herac pool" if Path("he_stock_footprint.txt").exists() else "Herac")
matplotlib.rcParams.update({'font.size': 16})
plt.rcParams["figure.figsize"] = (10, 4)
maybe_plot("he_active_users.txt", HERAC, linestyle="-.", linewidth=3)
maybe_plot("he_zc_active_users.txt", "Herac pool, zero-copy", linestyle="-", linewidth=3, color="#c2255c")
maybe_plot("he_park_active_users.txt", "Herac park", linestyle="-", linewidth=3, color="#5b2a86")
maybe_plot("he_detach_active_users.txt", "Herac detach", linestyle=(0, (4, 1)), linewidth=3, color="#c2255c")
maybe_plot("he_stock_active_users.txt", "Herac stock", linestyle="--", linewidth=3, color="#00b894")
maybe_plot_with_fallback("hy_active_users.txt", "gv_dc_active_users.txt", "Hydra", linestyle=":", linewidth=3)
maybe_plot_with_fallback("hy_fork_active_users.txt", "gv_fork_active_users.txt", "Hydra Fork", linestyle="-", marker="|", markersize=10, markevery=10, linewidth=3)
maybe_plot("ph_active_users.txt", "Photons", linestyle="--", linewidth=3)
maybe_plot_with_fallback("hy_snap_active_users.txt", "gv_snap_active_users.txt", "Hydra Snapshot", linestyle="-", linewidth=3)
maybe_plot_with_fallback("ow_active_users.txt", "cr_active_users.txt", "OpenWhisk", linestyle="-", marker="x", markersize=10, markevery=10, linewidth=3)
maybe_plot_with_fallback("kn_active_users.txt", "knative_active_users.txt", "Knative", linestyle="-", marker="o", markersize=10, markevery=10, linewidth=3)
plt.xlabel("Time (s)")
plt.ylabel("Active Users")
plt.grid()
plt.legend(ncol=2 if Path("he_zc_footprint.txt").exists() else 3 if Path("he_park_footprint.txt").exists() else 4, loc='lower center', bbox_to_anchor=(0.5, 1), frameon=False)
plt.tight_layout()
plt.savefig("azure-replay-active-users.pdf")
plt.savefig("azure-replay-active-users.png")
plt.show()

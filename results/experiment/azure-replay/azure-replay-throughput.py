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

def numpy_ewma_vectorized(data, window):

    alpha = 2 /(window + 1.0)
    alpha_rev = 1-alpha

    scale = 1/alpha_rev
    n = data.shape[0]

    r = np.arange(n)
    scale_arr = scale**r
    offset = data[0]*alpha_rev**(r+1)
    pw0 = alpha*alpha_rev**(n-1)

    mult = data*pw0*scale_arr
    cumsums = mult.cumsum()
    out = offset + cumsums*scale_arr[::-1]
    return out


def maybe_plot(series_name, label, **kwargs):
    path = Path(series_name)
    if path.exists():
        values = numpy_ewma_vectorized(np.loadtxt(path), 10)
        plt.plot(seconds(series_name, len(values)), values, label=label, **kwargs)


def maybe_plot_with_fallback(preferred_name, legacy_name, label, **kwargs):
    preferred_path = Path(preferred_name)
    if preferred_path.exists():
        values = numpy_ewma_vectorized(np.loadtxt(preferred_path), 10)
        plt.plot(seconds(preferred_name, len(values)), values, label=label, **kwargs)
        return
    maybe_plot(legacy_name, label, **kwargs)

# he_stock is there only when both Herac modes are compared; then he is the pool.
# With he_zc (the pool with zero-copy), he is the pool without it.
HERAC = ("Herac pool, no zero-copy" if Path("he_zc_footprint.txt").exists() else
         "Herac pool" if Path("he_stock_footprint.txt").exists() else "Herac")
matplotlib.rcParams.update({'font.size': 16})
plt.rcParams["figure.figsize"] = (10, 4)
maybe_plot("he_throughput.txt", HERAC, linestyle="-.", linewidth=3)
maybe_plot("he_zc_throughput.txt", "Herac pool, zero-copy", linestyle="-", linewidth=3, color="#c2255c")
maybe_plot("he_park_throughput.txt", "Herac park", linestyle="-", linewidth=3, color="#5b2a86")
maybe_plot("he_detach_throughput.txt", "Herac detach", linestyle=(0, (4, 1)), linewidth=3, color="#c2255c")
maybe_plot("he_stock_throughput.txt", "Herac stock", linestyle="--", linewidth=3, color="#00b894")
maybe_plot_with_fallback("hy_throughput.txt", "gv_dc_throughput.txt", "Hydra", linestyle=":", linewidth=3)
maybe_plot_with_fallback("hy_fork_throughput.txt", "gv_fork_throughput.txt", "Hydra Fork", linestyle="-", marker="|", markersize=10, markevery=10, linewidth=3)
maybe_plot("ph_throughput.txt", "Photons", linestyle="--", linewidth=3)
maybe_plot_with_fallback("hy_snap_throughput.txt", "gv_snap_throughput.txt", "Hydra Snapshot", linestyle="-", linewidth=3)
maybe_plot_with_fallback("ow_throughput.txt", "cr_throughput.txt", "OpenWhisk", linestyle="-", marker="x", markersize=10, markevery=10, linewidth=3)
maybe_plot_with_fallback("kn_throughput.txt", "knative_throughput.txt", "Knative", linestyle="-", marker="o", markersize=10, markevery=10, linewidth=3)
plt.xlabel("Time (s)")
plt.ylabel("Throughput (ops/s)")
plt.grid()
plt.ylim(ymin=0)
plt.xlim(xmin=0)
#plt.xlim(xmin=100, xmax=200)
plt.legend(ncol=2 if Path("he_zc_footprint.txt").exists() else 3, loc='lower center', bbox_to_anchor=(0.5, 1), frameon=False)
plt.tight_layout()
plt.savefig("azure-replay-throughput.pdf")
plt.savefig("azure-replay-throughput.png")
plt.show()

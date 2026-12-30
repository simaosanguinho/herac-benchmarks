#!/usr/bin/python3
"""Compare request latency between saved runs of Herac's modes, and Hydra, for the same trace.

usage: azure-replay-latency-runs.py <results folder> [--out <name>]
  The folder holds one folder per run (he, he-pool, he-park, he-detach, hy, kn; as RESULTS_ROOT of
  run_all.sh; or he-detach-2 and he-detach-3 for detach's limits), each with its <prefix>_manager.log.
  Writes <name>.pdf and <name>.png and prints the numbers.

First the slowest 10 % of all requests, then all requests of each app that waits for S3: the modes
only differ much there, and those apps are few of the requests. With Hydra all scales are logarithmic.
"""
import argparse
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

# folder, label, color, line. Same colors as azure-replay-density-runs.py.
RUNS = [
    ("he", "Herac stock", "#00b894", "-"),
    ("he-pool", "Herac pool", "#257de0", "-"),
    ("he-park", "Herac park", "#5b2a86", (0, (3, 2))),
    ("he-detach", "Herac detach", "#c2255c", "-"),
    # detach with other values of HERAC_MAX_DETACH_SANDBOXES
    ("he-detach-3", "Detach, limit 3", "#ee7fac", "-"),
    ("he-detach-2", "Detach, limit 2", "#c2255c", "-"),
    ("hy", "Hydra", "#f2a600", "-"),
    ("kn", "Knative", "#8c5a2b", "-"),
]
# title, functions (None: all), unit in ms, unit name
PANELS = [
    ("All requests, slowest 10 %", None, 1, "ms"),
    ("DNA", ("pyds",), 1000, "s"),
    ("Compression", ("pycs",), 1, "ms"),
    ("Uploader", ("jsus", "pyus"), 1, "ms"),
]
# DNA answers faster than this (ms) are failures, S3 alone takes 2 s: Hydra sometimes answers at once with
# "Thread-..." instead of a result, when a sandbox stopped ("Broken pipe" in its log). Left out.
FASTEST_DNA = 1000
LATENCY_RE = re.compile(r"function_name=(\w+), .*req:\s*(\d+);")
INK, MUTED, GRID = "#191919", "#666666", "#e7e7e7"

parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("folder", type=Path)
parser.add_argument("--out", default="azure-replay-latency-runs")
args = parser.parse_args()

runs = []
failed = {}
for folder, label, color, line in RUNS:
    path = args.folder / folder / f"{folder[:2]}_manager.log"
    if path.exists():
        with open(path, encoding="utf-8", errors="replace") as log:
            found = [m.groups() for m in map(LATENCY_RE.search, log) if m]
        latencies = [(name, int(us) / 1000) for name, us in found]
        good = [(name, ms) for name, ms in latencies if name != "pyds" or ms >= FASTEST_DNA]
        if len(good) < len(latencies):
            print(f"{label}: {len(latencies) - len(good)} failed DNA answers (under 1 s) left out")
            failed[label] = len(latencies) - len(good)
        runs.append((label, color, line, good))
if not runs:
    raise SystemExit(f"No runs found in {args.folder}")
log_axes = any(label in ("Hydra", "Knative") for label, *_ in runs)

matplotlib.rcParams.update({"font.size": 11, "text.color": INK, "axes.labelcolor": MUTED,
                            "xtick.color": MUTED, "ytick.color": MUTED, "axes.edgecolor": GRID, "pdf.fonttype": 42})
fig, axes = plt.subplots(2, 2, figsize=(11, 7))
for ax, (title, names, unit, unit_name) in zip(axes.flat, PANELS):
    print(f"\n{title} ({unit_name})\n{'Run':<26}{'Calls':>7}{'p50':>9}{'p90':>9}{'p99':>9}{'Mean':>9}")
    last = 0
    for label, color, line, latencies in runs:
        ms = np.sort([v for name, v in latencies if names is None or name in names]) / unit
        if not len(ms):
            continue
        p50, p90, p99 = np.percentile(ms, [50, 90, 99])
        print(f"{label:<26}{len(ms):>7}{p50:>9.2f}{p90:>9.2f}{p99:>9.2f}{ms.mean():>9.2f}")
        ax.plot(ms, np.arange(1, len(ms) + 1) / len(ms) * 100, color=color, linestyle=line, linewidth=2, label=label)
        last = max(last, np.percentile(ms, 95))
    if names is None:
        ax.set_xscale("log")
        ax.set_ylim(90, 100)
        ax.set_xlim(left=20)
        ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda x, _: f"{x:,.0f}"))
    else:
        ax.set_ylim(0, 100)
        first = min(min(v for name, v in r[3] if name in names) for r in runs) / unit
        if log_axes:
            ax.set_xscale("log")
            ax.set_xlim(first * 0.9, last * 1.2)
            ax.xaxis.set_major_locator(matplotlib.ticker.LogLocator(subs=(1, 2, 5)))
            ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda x, _: f"{x:,.0f}"))
            ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
        else:
            ax.set_xlim(first - (last - first) * 0.05, last + (last - first) * 0.1)
        title += ", slowest 5 % can be outside"
        if "pyds" in names and failed:
            title = "DNA, without " + ", ".join(f"{n} failed in {label}" for label, n in failed.items())
    ax.set_title(title, loc="left", fontsize=11.5, color=INK)
    ax.set_xlabel(f"Latency ({unit_name})")
    ax.set_ylabel("% of requests")
    ax.grid(color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
handles, labels = axes.flat[0].get_legend_handles_labels()
fig.legend(handles, labels, ncol=len(runs), loc="upper center", frameon=False, handlelength=2.4)
fig.tight_layout(rect=(0, 0, 1, 0.95), w_pad=2.5, h_pad=2)
for ext in ("pdf", "png"):
    fig.savefig(f"{args.out}.{ext}", dpi=200)
print(f"\nSaved {args.out}.pdf and {args.out}.png")

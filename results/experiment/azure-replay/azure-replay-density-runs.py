#!/usr/bin/python3
"""Compare density (ops/s per GiB of memory) between saved runs of the same trace.

Unlike azure-replay-density.py, this reads the raw run folders, so two Herac modes can be compared.

Memory = runtime_memory, what the runtime itself used, if all runs have it. Otherwise (runs before
28 December 2026) system_footprint, the whole machine, minus what was in use when each run started. The
two are never mixed in one plot.

usage: azure-replay-density-runs.py <results folder> [--out <name>]
  The folder holds one folder per run (he, he-pool, he-park, he-detach, hy, ow, kn; as RESULTS_ROOT of
  run_all.sh), each with its <prefix>_metrics.log. Writes <name>.pdf and <name>.png and prints the numbers.

Density = all calls / (memory used over time, GiB x seconds), from the first call to the last.
Starting memory = lowest of the first 5 samples, before any call.
"""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# folder, prefix, label, color. A run keeps its color whichever runs are present.
RUNS = [
    ("he-pool-zc", "he", "Herac pool, zero-copy", "#c2255c"),
    ("he-pool", "he", "Herac pool", "#257de0"),
    ("he-pool-ept-off", "he", "Herac pool, EPT off", "#8a4fd0"),
    ("he-park", "he", "Herac park", "#5b2a86"),
    ("he-detach", "he", "Herac detach", "#c2255c"),
    # detach with other values of HERAC_MAX_DETACH_SANDBOXES, light to dark
    ("he-detach-64", "he", "Detach, limit 64", "#f7b9cd"),
    ("he-detach-3", "he", "Detach, limit 3", "#ee7fac"),
    ("he-detach-2", "he", "Detach, limit 2", "#c2255c"),
    ("ow", "ow", "OpenWhisk", "#f47230"),
    ("he", "he", "Herac stock", "#00b894"),
    ("hy", "hy", "Hydra", "#f2a600"),
    ("kn", "kn", "Knative", "#8c5a2b"),
]
INK, MUTED, GRID = "#191919", "#666666", "#e7e7e7"

parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("folder", type=Path)
parser.add_argument("--out", default="azure-replay-density-runs")
args = parser.parse_args()

runs = []
for folder, prefix, label, color in RUNS:
    path = args.folder / folder / f"{prefix}_metrics.log"
    if path.exists():
        samples = [json.loads(l.strip().rstrip(",")) for l in path.read_text().splitlines() if l.startswith("{")]
        runs.append((label, color, samples))
without = [label for label, _, samples in runs if any("runtime_memory" not in s for s in samples)]
own = not without
field = "runtime_memory" if own else "system_footprint"

rows = []
for label, color, samples in runs:
    gib = [s[field] / 1024 for s in samples]
    ms = [s["timestamp"] for s in samples]
    ops = [s["throughput"] for s in samples]
    first = next(i for i, s in enumerate(samples) if s["open_requests"] or s["throughput"])
    last = max(i for i, s in enumerate(samples) if s["throughput"]) + 1
    base = 0 if own else min(gib[:5])
    used = [g - base for g in gib[first:last]]
    # Samples come later than every second when the machine is busy, so weight each by the time it covers.
    first_ms = ms[first - 1] if first else ms[first]
    seconds = [(t - first_ms) / 1000 for t in ms[first:last]]
    area = sum(g * (t - before) for g, t, before in zip(used, seconds, [0] + seconds))
    rows.append(dict(label=label, color=color, used=used, seconds=seconds, calls=sum(ops), base=base,
                     mean=area / seconds[-1], density=sum(ops[first:last]) / area))
if any(r["label"] == "Herac pool, zero-copy" for r in rows):
    for r in rows:
        if r["label"] == "Herac pool":
            r["label"] = "Herac pool, no zero-copy"
if not rows:
    raise SystemExit(f"No runs found in {args.folder}")

print("Memory: " + ("the runtime itself" if own else "whole machine, above the level at the start"))
if without and len(without) < len(runs):
    print("  because these runs have no runtime_memory: " + ", ".join(without))
print(f"{'Run':<26}{'Calls':>7}{'Seconds':>9}{'Start GiB':>11}{'Mean GiB':>10}{'Peak GiB':>10}{'ops/s per GiB':>15}")
for r in rows:
    print(f"{r['label']:<26}{r['calls']:>7.0f}{r['seconds'][-1]:>9.0f}{r['base']:>11.2f}"
          f"{r['mean']:>10.2f}{max(r['used']):>10.2f}{r['density']:>15.2f}")
if max(r["calls"] for r in rows) - min(r["calls"] for r in rows) > 5:
    print("WARNING: the runs completed different numbers of calls; did they replay the same trace?")

matplotlib.rcParams.update({"font.size": 11, "text.color": INK, "axes.labelcolor": MUTED,
                            "xtick.color": MUTED, "ytick.color": MUTED, "axes.edgecolor": GRID, "pdf.fonttype": 42})
fig, (bars, lines) = plt.subplots(1, 2, figsize=(11, 3.6), gridspec_kw={"width_ratios": [1, 1.35]})

ranked = sorted(rows, key=lambda r: r["density"])
bars.barh([r["label"] for r in ranked], [r["density"] for r in ranked], color=[r["color"] for r in ranked], height=0.55)
for i, r in enumerate(ranked):
    bars.annotate(f"{r['density']:.2f}", (r["density"], i), xytext=(5, 0), textcoords="offset points", va="center", color=INK)
bars.set_xlim(0, max(r["density"] for r in rows) * 1.15)
bars.set_xlabel("ops/s per GiB (higher is better)")
bars.set_title("Requests served per GiB", loc="left", fontsize=11.5, color=INK)
bars.tick_params(axis="y", length=0, labelcolor=INK)

for r in rows:
    lines.plot(r["seconds"], r["used"], color=r["color"], linewidth=2, label=r["label"])
lines.set_xlabel("Seconds since the first request")
lines.set_ylabel("GiB")
lines.set_title("Memory of the runtime (lower is better)" if own else
                "Memory of the machine above the start (lower is better)", loc="left", fontsize=11.5, color=INK)
lines.set_xlim(0, max(r["seconds"][-1] for r in rows))
lines.set_ylim(0, max(max(r["used"]) for r in rows) * (1.25 if len(rows) < 4 else 1.4))
lines.legend(ncol=min(len(rows), 3), loc="upper left", frameon=False, fontsize=9.5, handlelength=1.2, columnspacing=1.2)

for ax, axis in ((bars, "x"), (lines, "y")):
    ax.grid(axis=axis, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
fig.tight_layout(w_pad=2.5)
for ext in ("pdf", "png"):
    fig.savefig(f"{args.out}.{ext}", dpi=200)
print(f"Saved {args.out}.pdf and {args.out}.png")

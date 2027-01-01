#!/usr/bin/env python3
"""Compare release binaries; use taskset and alternate before/after order on Linux."""
import argparse
import json
import os
import statistics
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument("before")
parser.add_argument("after")
parser.add_argument("--trials", type=int, default=9)
parser.add_argument("--out", default="rfind-results.json")
args = parser.parse_args()
if args.trials < 3:
    parser.error("use at least 3 trials")
cpu = min(os.sched_getaffinity(0))
binaries = {"before": args.before, "after": args.after}

def run(label):
    p = subprocess.run(["taskset", "-c", str(cpu), binaries[label]],
                       capture_output=True, text=True, check=True)
    return {n: {"ns": int(t), "checksum": int(c)}
            for n, t, c in (line.split(",") for line in p.stderr.strip().splitlines())}

for label in binaries:
    run(label)  # warm-up
trials = {label: [] for label in binaries}
for i in range(args.trials):
    order = ("before", "after") if i % 2 == 0 else ("after", "before")
    for label in order:
        trials[label].append(run(label))
for a, b in zip(trials["before"], trials["after"]):
    if set(a) != set(b) or any(a[k]["checksum"] != b[k]["checksum"] for k in a):
        raise RuntimeError("checksum mismatch")
summary = {k: {label: statistics.median(x[k]["ns"] for x in trials[label])
               for label in trials} for k in trials["before"][0]}
for s in summary.values():
    s["speedup"] = s["before"] / s["after"]
result = {"cpu": cpu, "trials": trials, "median": summary}
with open(args.out, "w", encoding="utf-8") as f:
    json.dump(result, f, indent=2)
    f.write("\n")
print(json.dumps(summary, indent=2))

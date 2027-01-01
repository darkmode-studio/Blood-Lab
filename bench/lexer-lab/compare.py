#!/usr/bin/env python3
"""Compare real compiler lexer implementations using one pinned source fixture."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import tempfile

BASE = "45fc594070fcb69edac710ec90a105c7c2f00c36"
parser = argparse.ArgumentParser()
parser.add_argument("before", type=Path)
parser.add_argument("after", type=Path)
parser.add_argument("--fixture", type=Path, required=True,
                    help="Exact baseline compiler/syntax/parse/lex.blood, extracted from BASE")
parser.add_argument("--trials", type=int, default=11)
parser.add_argument("--out", type=Path, default=Path("lexer-results.json"))
args = parser.parse_args()
if args.trials < 3:
    parser.error("use at least 3 trials")
cpu = min(os.sched_getaffinity(0))
binaries = {"before": args.before.resolve(), "after": args.after.resolve()}
fixture = args.fixture.read_bytes()
metrics = ("ns", "capacity", "allocations", "heap_bytes")

with tempfile.TemporaryDirectory(prefix="blood-lexer-lab-") as tmp:
    Path(tmp, "lexer-input.blood").write_bytes(fixture)

    def run(label):
        p = subprocess.run(["taskset", "-c", str(cpu), str(binaries[label])],
                           cwd=tmp, capture_output=True, text=True, check=True)
        rows = {}
        for line in p.stderr.strip().splitlines():
            name, elapsed, checksum, count, cap, allocs, heap = line.split(",")
            rows[name] = dict(ns=int(elapsed), checksum=int(checksum), tokens=int(count),
                              capacity=int(cap), allocations=int(allocs), heap_bytes=int(heap))
        return rows

    for label in binaries:
        run(label)
    trials = {label: [] for label in binaries}
    for i in range(args.trials):
        order = ("before", "after") if i % 2 == 0 else ("after", "before")
        for label in order:
            trials[label].append(run(label))

for a, b in zip(trials["before"], trials["after"]):
    if set(a) != set(b):
        raise RuntimeError("workload mismatch")
    for k in a:
        if any(a[k][m] != b[k][m] for m in ("checksum", "tokens")):
            raise RuntimeError("token output mismatch: " + k)

summary = {k: {v: {m: statistics.median(x[k][m] for x in trials[v]) for m in metrics}
               for v in trials} for k in trials["before"][0]}
for s in summary.values():
    s["speed_ratio"] = s["before"]["ns"] / s["after"]["ns"]
    s["heap_reduction_pct"] = (1 - s["after"]["heap_bytes"] / s["before"]["heap_bytes"]) * 100
result = {"source": BASE, "fixture_sha256": hashlib.sha256(fixture).hexdigest(),
          "cpu": cpu, "trials": trials, "median": summary}
args.out.write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(summary, indent=2))

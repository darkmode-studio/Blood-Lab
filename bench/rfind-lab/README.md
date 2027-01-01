# Blood-Lab — reverse binary search experiment 01

Independent experimental fork of [Anomaly's Blood](https://github.com/anomalyco/blood),
based on upstream commit `caae16be1fa0afe940a70392b3c2509bc8b3a02b`.
This is not an official release and is not intended for production use.

## What changed

`std.bytes.rfind` performs a SIMD reverse search for a first-byte candidate,
then checks its last byte and compares the entire needle. With a long needle
and repetitive input it can repeatedly examine the same prefix, costing O(n*m)
in the worst case. After 16 matching-endpoint candidates are rejected for
a needle of at least 16 bytes, reuse the existing reverse KMP routine from
`std.text.rfind`. It searches earlier starts only and returns the last match.
The fallback costs O(n+m) time and O(m) extra storage (8 bytes per needle byte
for its prefix table); the initial fast path and public API stay intact.
The original text helper is relocated without changing its implementation.

## Native timing

Blood seed release 0.0.30 (b47e811c; official SHA-256 verified), Clang
19.1.7, Linux x86-64, AMD EPYC 7763 cloud host. Both binaries built from
the same pinned workspace with `--release --opt 3`. The benchmark calls the
actual standard-library implementation; inputs and output checksums match.
One warm-up each, nine alternating A/B trials pinned to one CPU. Internal
timing excludes buffer creation. The file `results.json` contains every
trial of the second run.

| Workload | Original median | Modified median | Ratio |
| --- | ---: | ---: | ---: |
| Periodic miss (16 searches) | 381.57 ms | 10.34 ms | 36.91x |
| Periodic hit (16 searches) | 409.51 ms | 10.28 ms | 39.83x |
| Common short hit (200,000 searches) | 3.591 ms | 3.618 ms | 0.99x |

A first repeat yielded 39.08x / 41.73x for the periodic workloads and
1.03x for common short hits. These are deliberately adversarial synthetic
searches (128 KiB haystack, 16 KiB needle containing one different byte).
The ordinary short-hit difference is within timing noise. No claim is
made about overall Blood, Rust, APK size, other platforms or end-to-end
application performance.

## Reproduce

Use the exact upstream source and the same Blood release, Clang, platform
and build flags. Set `BLOOD_TOOLCHAIN=local` and use distinct writable
`BLOOD_CACHE_DIR` directories for before/after. Copy this benchmark package
into the baseline worktree and add `"bench/rfind-lab"` to its
`workspace.blood` members (make no other baseline changes).

From each respective checkout:

    blood build --release --opt 3 bench.rfind_lab.main -o /absolute/path/to/before-or-after

Then:

    python3 bench/rfind-lab/compare.py /absolute/path/to/before /absolute/path/to/after --out results.json

Correctness gate in the modified checkout:

    blood check std/bytes.blood std/text.blood std/bytes_rfind_lab_tests.blood
    BLOOD_NO_VERDICT_CACHE=1 blood test --release --engine native std/bytes_rfind_lab_tests.blood std/bytes_tests.blood std/text_tests.blood -k rfind
    BLOOD_NO_VERDICT_CACHE=1 blood test --engine vm std/bytes_rfind_lab_tests.blood std/bytes_tests.blood std/text_tests.blood -k rfind --seeds 0:32

The targeted native run passed all five selected tests. The VM run passed
both seeded tests at 32 seeds each (three non-seeded tests skipped as expected);
the earlier default VM run passed five tests. New tests check misses, matches at
the beginning and later, overlapping matches, length boundaries, byte values
0x00/0xff, and compare seeded search results with a simple scalar oracle.
A wider native release regression run across both original test files and the new
test file passed all 139 tests (zero failures, skips or refusals). The final
check and lint passed; lint emitted existing unrelated advice only.

This is a standard-library improvement, not a compiler or runtime release.

# Blood-Lab — lexer allocation experiment 02

Independent experimental change on Blood-Lab commit
`45fc594070fcb69edac710ec90a105c7c2f00c36` (includes experiment 01).
Not an official Blood release.

## Change

The compiler's `lex_stream_into` previously reserved token slots from source
byte length (`n / 3 + 16`) before it knew the actual token count. Large
comments or a long string literal can consist of very few tokens, so this
over-reserved the vector and retained its capacity in reusable parser scratch.

The new initial estimate is capped at 8,192 tokens. After exactly 8,192
real tokens, the lexer extrapolates from actual token density, adds 12.5%
headroom, and caps this second speculative reservation at 262,144.
The vector can still grow normally: neither cap limits a program's
token count. Existing caller-owned capacity is preserved. Token kinds,
text, source spans, newline flags, doc binding and errors are unchanged.

## Native benchmark

Both implementations compiled with Blood seed 0.0.30 (b47e811c, verified
official release SHA-256), Clang 19.1.7, Linux x86-64 on AMD EPYC 7763,
`--release --opt 3`. Two separate binaries call the actual
`blood.parse_lex_for_parse` function. Real-source fixture is the exact
baseline lexer file, SHA-256
`fb83aa5b6fdb248c49f489c4b15b5b3658bfa67aacaea313d0593544f27003cf`.
Every token count and aggregate span/text/newline checksum matched.
One warm-up per binary followed by 11 alternating, CPU-pinned trials.
Input construction excluded. Each workload uses a fresh token vector
per call. Cumulative allocated heap bytes are measured inside the
timed workload (not peak RSS or whole-compiler memory).

| Workload | Tokens | Before capacity | After capacity | Allocated heap reduction |
| --- | ---: | ---: | ---: | ---: |
| Real lexer source | 7,419 | 12,879 | 8,192 | 35.47% |
| Small dense source | 897 | 1,024 | 1,024 | 0% |
| Large dense source | 140,001 | 262,144 | 157,512 | 67.07% |
| Long leading comments | 7 | 360,019 | 8,192 | 97.72% |
| Long trailing comments | 7 | 360,019 | 8,192 | 97.72% |
| Large string literal | 10 | 349,548 | 8,192 | 84.92% |

Both runs had identical allocation and capacity measurements. Timing
is secondary: the second run's median durations (baseline/new) were
11.33/10.23 ms real source, 13.72/15.16 ms small dense, 100.52/93.33 ms
large dense, 14.85/14.01 ms leading comments, 14.83/14.01 ms trailing
comments, 2.54/2.47 ms large literal. The first run had a 7% faster small
dense case and roughly 2% slower literal; the shared cloud host had
background compile/test work, so timing varies and the experiment does
not establish a general compiler-speed improvement. The small dense
allocation count and capacity did not change. Raw per-trial data is in
`results.json` and `results-first-run.json`.

## Validation

- Compiler type-check and lint passed (existing style advice only).
- All 94 native release lexer/parser unit tests passed (zero failures,
  skips or refusals), including phase-two capacity, dense boundary,
  reused-buffer/doc-binding and error-location regression tests.
- No source-language syntax or public API change.

## Reproduce

Prepare two worktrees, one at the baseline commit and the other at the
experiment commit. Copy the `bench/lexer-lab` package into the baseline
and add `"bench/lexer-lab"` to its workspace member list; do not edit the
baseline compiler. Extract the exact fixture from the pinned revision:

    git show 45fc594070fcb69edac710ec90a105c7c2f00c36:compiler/syntax/parse/lex.blood > /tmp/lexer-input.blood

In each checkout use the same seed compiler, Clang, environment and
optimization flags, with separate writable caches:

    blood build --release --opt 3 bench.lexer_lab.main -o /absolute/path/to/before-or-after

Then:

    python3 bench/lexer-lab/compare.py /absolute/path/to/before /absolute/path/to/after --fixture /tmp/lexer-input.blood --out lexer-results.json

Run the regression suite:

    BLOOD_NO_VERDICT_CACHE=1 blood test --release --engine native compiler/syntax/lexer_lab_tests.blood compiler/syntax/parse_lex_tests.blood compiler/syntax/parse_tests.blood compiler/syntax/parse_tokens_tests.blood

Retain a stable production toolchain. This experiment targets the lexer
only and has not established savings on Android or a full application.

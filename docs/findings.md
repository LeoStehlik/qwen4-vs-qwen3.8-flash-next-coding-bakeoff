# What the patches demonstrate

## Partial bulk upserts

Imagine that two rows already have both a name and an age. An update submits a new age for the first row and a new name for the second. Combining the records under a common column list could replace the omitted values with NULL. Supplying an explicit `None` must still clear a value. Both models fixed the distinction and passed the held-out cases covering both SQLite upsert implementations, repeated primary keys across chunks, generators, conversions, default values, and composite or generated keys. [Acceptance suite](../tasks/upsert/acceptance.py)

The implementations differ in a way that a perfect score hides. Qwen4 groups *consecutive* records with the same supplied columns, which keeps the input order while retaining a bulk-write opportunity inside a mixed batch. Flash-Next takes the fast path for a homogeneous batch and falls back to one write per record for a mixed batch. Both passed the original one-statement test for homogeneous input. [Qwen4 implementation and tests](../patches/qwen4/upsert.patch) · [Flash-Next implementation and tests](../patches/flash-next-2p/upsert.patch)

The extra probe preloads 200 rows with two values, then updates one column on the first 100 and a different column on the next 100. A replay with SQLite’s per-statement change counts confirmed **2 statements × 100 rows for Qwen4 and 200 statements × 1 row for Flash-Next**. Every row retained the correct untouched value in both runs. Contiguous groups favor Qwen4's design. Alternating shapes, different batch sizes and actual elapsed database time would be useful follow-ups. [Executable probe](../tasks/upsert/batch_probe.py)

## SQLite CHECK constraints

The schema ticket separates discovering the SQL that defines a constraint from keeping it effective after rebuilding a table. A user can observe the difference by inserting an invalid row after a transform.

| Behavior family | Qwen4 exact | Flash-Next exact | What the tests observed |
|---|---:|---:|---|
| Inspection and decoded options | 8/8 | 6/8 | Both found checks in source order, ownership, names, exact SQL offsets and the expected decoded values. Flash-Next returned tuples for two positive literal-list cases. |
| Table rebuild and enforcement | 0/7 | 7/7 | Flash-Next passed the reorder/enforcement, rename/quoting, collation/cast, newline, two drop scenarios and comment movement cases. Qwen4's submitted patch missed all seven. |

The most consequential difference is the test that attempts invalid inserts after a rebuild. A parsed expression can look correct while the rebuilt database accepts data the original table rejected. Another test drops a column referenced by a surviving check. It requires a `TransformError` and compares both the old schema and old data after the failed operation. These tests exercise effects a developer or database user would notice. [Schema acceptance tests](../tasks/checks/acceptance.py)

The prompt asked for decoded values for a column's literal `IN` list and specified `None` for more general expressions. The reference returns Python lists. Flash-Next returned an ordered tuple with the correct strings or numbers. Callers comparing results to a list can observe the difference, so **13/15 remains its official score**. Allowing either sequence while preserving all value, order and `None` checks gives Flash-Next 15/15 and Qwen4 8/15. The corresponding totals over both tasks are **27/29 vs 22/29 exact** and **29/29 vs 22/29 with the sequence allowance**. Each collected test case contributes one point, regardless of how many assertions it contains. [Secondary grader](../tasks/checks/sequence_probe.py) · [Original brief](../tasks/checks/prompt.txt)

## Time, edits and tests

| Run | First production edit | First test edit | Finished or cut off | Agent-added tests on base | Agent-added tests on submission |
|---|---:|---:|---:|---|---|
| Qwen4 upsert | 10m 50s | 16m 42s | 24m 59s | 15 failed, 8 passed | 23 passed |
| Flash-Next upsert | 4m 34s | 8m 07s | 10m 39s | 15 failed, 3 passed | 18 passed |
| Qwen4 schema | 38m 32s | None observed | 60m cutoff | No tests submitted | No tests submitted |
| Flash-Next schema | 13m 56s | 29m 17s | 36m 40s | Collection error importing the new `Check` type | 50 passed |

Times are rounded. A test edit means an observed edit/write tool call to a test file. The Qwen4 schema patch added 413 lines to the production module before the cutoff. Flash-Next's submission touched the production module, documentation and tests. The 50 new schema tests passed on its patch. Applying those same tests to the original checkout stops at import time, so that comparison cannot establish how many individual assertions would fail on the base. [Aggregate event timeline](../results/progress.csv) · [Per-run tool counts, file changes and test results](../results/scorecard.json)

Both models preserved the full original suite on both tickets. For the schema feature, all 1,385 original tests passed even on the submission that failed every new rebuild case. Regression safety and completion of the requested feature answer different questions.

## What to try next

Two public tasks in one Python project, with one attempt per configuration, support a local deployment choice. They leave run-to-run variance, possible training exposure and transfer to other languages unresolved. Model, reasoning preset, inference engine and speculative decoder all varied together. The results cannot assign Flash-Next's advantage to its second pass alone.

1. Repeat the same blind runs several times per setup and report completion rates and median time. An equal-token-budget comparison would answer a different question from the one-hour deadline.
2. Run Flash-Next one-pass and two-pass on the same weights, engine build, prompt set and hardware. Measure accepted behavior, total coding time and output tokens for each.
3. Add a held-out feature from a second project and language. Specify any public return-type requirement in the prompt before freezing the grader.
4. Time the resulting upsert implementations on disk across contiguous and alternating input shapes. Keep output equality checks alongside throughput.

These are proposed experiments. The four saved submissions and the post-run CPU replays are the available observations.

## GLM follow-up

With reserved checkpoints the 2.60 bpw GLM pack reused 95.32% of SQLite coding prompt tokens and still scored 1/14. In the separate blind review it reproduced a base-only deadlock and approved the known-bad candidate. [SQLite scores, cache controls and limits](glm53-cache-and-coding.md) · [Blind reviewer comparison](glm53-blind-review.md)

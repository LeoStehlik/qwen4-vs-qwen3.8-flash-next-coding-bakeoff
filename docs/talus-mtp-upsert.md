# Qwen4 + Titus with MTP on the SQLite upsert ticket

Qwen3.8 Flash-Next finished the ticket in **10m39s**. Qwen4 + Titus with multi-token prediction (MTP) had a passing implementation at **14m35s** and handed it over at **45m16s**. Replay of that 14m35s patch showed that it already used **two SQL statements, each affecting 100 rows**, for the mixed batch. The remaining **30m41s** included adding regression tests, exercising the CLI and running further checks.

## Same ticket, four runs on Tiercel

All four used OpenCode, a fresh checkout of `sqlite-utils`, the same upsert brief and grader, and two loop passes. Each final patch passed **14/14 hidden acceptance checks**, **157/157 targeted regressions** and **1,519 full-suite tests** with 16 skipped.

| Model and runtime | OpenCode streaming (tok/s) | OpenCode output tokens | First source edit | Handoff | SQL statements × rows per statement |
|---|---:|---:|---:|---:|---:|
| Qwen3.8 Flash-Next · Strata T2 | 34.95 | 16,822 | 4m34s | **10m39s** | 200 × 1 |
| Qwen4 · Talus + Titus T2 · MTP off | 36.37 | 39,266 | 9m03s | 21m54s | 200 × 1 |
| Qwen4 · Talus + Titus T2 · MTP off, repeat | 36.28 | 40,786 | 12m14s | 22m08s | **2 × 100** |
| Qwen4 · Talus + Titus T2 · MTP on | **47.99** | 113,362 | 14m21s | 45m16s | **2 × 100** |

The streaming rate uses the same calculation for every row. We divided OpenCode’s total output and reasoning tokens by the summed time from first to last streamed token in each assistant message. Handoff runs from session creation to its final update. The probe submits one batch of 200 existing rows: the first 100 update one column and the next 100 update another. It traces each SQL execution and uses SQLite’s change counter to measure the rows affected by that statement. All four patches preserved the omitted values. **For this workload, the two 100-row statements are the better implementation.** They do the same work in 198 fewer SQL executions. Database elapsed time was not measured. [Original scorecard](../results/scorecard.json) · [Four-run measurements](../results/titus-t2/talus-mtp-upsert.json)

Future comparisons will give separate verdicts for correctness, batching efficiency and agent completion time. The original 14-case acceptance grade stays as recorded. [Benchmark method](method.md) · [First native Talus patch](../patches/titus-t2/upsert-talus-native-original.patch)

## When the fix was ready

At **14m21s** the MTP run’s first source edit passed **8/14** hidden cases. The second edit, 14 seconds later, passed **14/14** and **157/157** regressions. Replaying those two recorded edits reproduced the source captured independently during the run, byte for byte. Of the 23 cases in the agent’s added tests, 11 failed on the original code and all 23 passed on its submission. [Edit replay and test outcomes](../results/titus-t2/talus-mtp-upsert.json) · [Submitted patch](../patches/titus-t2/upsert-talus-mtp.patch)

Flash-Next had already handed over its passing patch **3m56s before** the MTP run produced its first verified passing edit. Its handoff came **34m37s earlier**, using **85% fewer** reported output tokens. We have Flash-Next’s final grade and first edit time. Its first passing edit was not timed. For comparison, the earlier Talus MTP-off repeat had a captured passing, two-write patch at **12m21s**. [Flash-Next edit timeline](../results/progress.csv) · [Talus MTP-off snapshots](../results/titus-t2/native-repeat/scored-edits.json)

## What MTP changed

On the frozen Talus profile, native decode rose from **36.28 and 36.18 tok/s** to **47.88 tok/s**, a **32% gain** over the mean of the two MTP-off runs. The verifier accepted **69,520 of 168,961** proposed tokens (41.1%). A single response generated **20,194 tokens in 7m01s**, exceeding the **16,822** OpenCode recorded for Flash-Next’s whole task. Talus counted 120,525 generated tokens across 71 completed native requests in the MTP run. OpenCode recorded 113,362 across 70 assistant messages. The table uses the client counters throughout.

The Qwen4 comparison kept the Q4_K_XL weights, Titus T2 adapter, native Talus binaries, context limit, sampling settings and prompt fixed. The MTP profile used the Q8_0 draft head, a five-token verification window, an 8,192-token MTP window and the English draft vocabulary. Suffix and copy drafting stayed off. A separate greedy replay of the 6,144-token opening prompt produced the same 101 output token IDs with MTP on and off. The scored sessions used sampling with engine-selected seeds. The production worker was idle in all 555 health samples during scoring and grading. [MTP configuration, grading and greedy control](../results/titus-t2/talus-mtp-upsert.json)

**For interactive coding on this ticket, Flash-Next T2 gave the quickest passing handoff.** Qwen4 with MTP produced an efficient patch and generated individual tokens faster, but spent more time deciding, testing and checking its work. A single sampled MTP run cannot tell us whether drafting makes the agent more verbose on average. The two-write MTP-off repeat also shows that Qwen4 can find the efficient implementation without drafting.

## Replay the submitted patch

From the repository root with the documented Docker image built, run the held-out and full suites on CPU.

```bash
python3 scripts/replay.py --task upsert --patch patches/titus-t2/upsert-talus-mtp.patch --full --probe
```

[Replay environment and dependencies](reproduce.md)

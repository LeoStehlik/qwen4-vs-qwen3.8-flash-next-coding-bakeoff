# Glimmer R5 and Qwen4 R2 against corrected Flash-Next

**22–23 December 2026 · OpenCode 2.3.2 · AMD Strix Halo, 128 GB · Skeptikal Strata**

Glimmer R5 handed over the two coding patches in **38m52s**, 11m18s ahead of corrected Flash-Next and 1h11m44s ahead of Qwen4. All three scored **27/29**. I would start with Glimmer for these tasks, borrow Qwen4’s approach to consecutive batches, and keep Flash-Next’s treatment of column comments. I would fix the failed table rebuild before shipping any of the schema patches.

| Build | SQLite | Coding time | Coding tokens | Review | All three | Total generated |
| --- | --- | --- | --- | --- | --- | --- |
| Glimmer R5 | 27/29 | 38m52s | 73,288 | Block, correct | 1h01m27s | 93,263 |
| Qwen4 R2 | 27/29 | 1h50m36s | 426,482 | Merge, wrong | 2h04m36s | 472,769 |
| Flash-Next 2P R2 | 27/29 | 50m10s | 83,680 | Merge, wrong | 1h01m57s | 99,312 |

The upsert scores hide a difference that matters for a real database. Qwen4 preserved the order of repeated keys and wrote two groups of 100 rows in two SQL statements. Its retry logic also updated one existing row twice. An audit trigger caught the duplicate even though every value in the final table was right.

## How long did it take to get the work back?

| Build | Task | Start UTC | Outcome | Elapsed | Generated | Calls | Tools |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Glimmer R5 | Upserts | 22 Dec 23:01:41 | 14/14 | 13m47s | 25,981 | 47 | 52 |
| Glimmer R5 | Schema | 22 Dec 23:16:03 | 13/15 | 25m05s | 47,307 | 71 | 80 |
| Glimmer R5 | Review | 22 Dec 23:41:46 | Block, correct | 22m35s | 19,975 | 47 | 51 |
| Qwen4 R2 | Upserts | 23 Dec 00:06:07 | 14/14 | 55m44s | 222,291 | 63 | 82 |
| Qwen4 R2 | Schema | 23 Dec 01:02:29 | 13/15 | 54m53s | 204,191 | 138 | 151 |
| Qwen4 R2 | Review | 23 Dec 01:58:01 | Merge, wrong | 13m59s | 46,287 | 66 | 91 |
| Flash-Next 2P R2 | Upserts | 22 Dec 21:31:46 | 14/14 | 14m41s | 22,155 | 35 | 38 |
| Flash-Next 2P R2 | Schema | 22 Dec 21:49:05 | 13/15 | 35m29s | 61,525 | 56 | 63 |
| Flash-Next 2P R2 | Review | 22 Dec 22:27:20 | Merge, wrong | 11m47s | 15,632 | 28 | 39 |

We ran the three tickets on corrected Flash-Next, then Glimmer, then Qwen4. UTC starts refer to each OpenCode attempt. Each coding ticket had a fresh checkout and a one-hour limit. The blind review ran separately. Elapsed time includes tools, compaction and waits. It excludes loading, the setup request, independent grading and gaps between tasks. We sum unrounded times before rounding to the nearest second. Generated tokens include reasoning on the main agent turns.

| Build | Task | First code edit | First green sample | Elapsed | Final |
| --- | --- | --- | --- | --- | --- |
| Glimmer R5 | Upserts | 7m25s | 8m13s | 13m47s | 14/14 |
| Glimmer R5 | Schema | 14m20s | None | 25m05s | 13/15 |
| Qwen4 R2 | Upserts | 41m19s | 41m28s | 55m44s | 14/14 |
| Qwen4 R2 | Schema | 21m45s | None | 54m53s | 13/15 |
| Flash-Next 2P R2 | Upserts | 6m55s | 7m51s | 14m41s | 14/14 |
| Flash-Next 2P R2 | Schema | 19m35s | None | 35m29s | 13/15 |

We sampled the working tree about every two seconds and scored distinct production changes in isolation. The first green sample passed the frozen acceptance and targeted regression suites. A sample is an observation after the edit. The agent had no access to these results. Glimmer had handed over **both** coding patches by 38m52s of work. Qwen4 made its first production edit on the first ticket at 41m19s.

| Build | Task | Regression | Full pass | Fail | Skip | Agent tests |
| --- | --- | --- | --- | --- | --- | --- |
| Glimmer R5 | Upserts | 157/157 | 1,519 | 0 | 16 | 25/25 |
| Glimmer R5 | Schema | 179/179 | 1,385 | 0 | 16 | 10/10 |
| Qwen4 R2 | Upserts | 157/157 | 1,519 | 0 | 16 | 18/18 |
| Qwen4 R2 | Schema | 179/179 | 1,385 | 0 | 16 | 41/41 |
| Flash-Next 2P R2 | Upserts | 157/157 | 1,519 | 0 | 16 | 20/20 |
| Flash-Next 2P R2 | Schema | 179/179 | 1,385 | 0 | 16 | 44/44 |

The full suite ran against each production patch without the model’s own tests. The last column shows how the agent’s new tests fared in a separate replay. Skips match the clean baseline. The comparison uses the exact frozen assertions throughout. Qwen4’s 41 new schema test cases all passed. Its patch still failed two held-out cases.

## Three 14/14 patches, three ways to write 200 rows

| Build | Same keys | Reordered keys | Two groups | Alternating | Order |
| --- | --- | --- | --- | --- | --- |
| Glimmer R5 | 1 × 200 | 200 × 1 | 200 × 1 | 200 × 1 | 2/2 |
| Qwen4 R2 | 1 × 200 | 1 × 200 | 2 × 100 | 200 × 1 | 2/2 |
| Flash-Next 2P R2 | 1 × 200 | 1 × 200 | 200 × 1 | 200 × 1 | 2/2 |

Each cell gives **SQL write statements × rows per statement** from a trace. All 200 final rows were correct in every case. The first two inputs supply identical fields, but the second changes the order of dictionary keys. The third input contains two consecutive groups of 100, updating one field per group. The fourth alternates those two shapes. The order checks compare both the update sequence and final values with sequential writes for a repeated key and for two keys SQLite treats as the same integer.

We then kept the two 100-row groups identical and changed only the caller’s `batch_size`. The table counts SQL writes. Lower is better for statement count. We did not measure database latency.

| Build | 99 | 100 | 101 | 200 |
| --- | --- | --- | --- | --- |
| Glimmer R5 | 101 | 2 | 102 | 200 |
| Qwen4 R2 | 4 | 2 | 3 | 2 |
| Flash-Next 2P R2 | 101 | 2 | 102 | 200 |

At exactly 100 all three need two statements. Move the boundary one row in either direction and Glimmer and Flash-Next fall back to individual writes for a mixed batch. Qwen4 groups adjacent records with matching fields inside each batch. For comparison, the unmodified library used a single statement at 200 and preserved the correct values on **0 of 200** rows. Counting calls without checking data would reward the original defect.

## The extra update that a row count missed

For an independent check we attached an `AFTER UPDATE` trigger to pre-existing rows and recorded every affected ID. The first and last rows set one field. The middle rows set many. In the 100-row case the middle SQL statement needs 98 × 11 = 1,078 parameters. Changing the connection limit by one is enough to force a retry. The last two columns use 499 rows and the image’s ordinary 250,000-parameter limit. The figures are **trigger events**, one expected per input row.

| Build | 1,078 limit | 1,077 limit | 999 limit | 503 columns | 504 columns |
| --- | --- | --- | --- | --- | --- |
| Unmodified | 100 | 100 | 100 | 499 | 499 |
| Glimmer R5 | 100 | 100 | 100 | 499 | 499 |
| Qwen4 R2 | 100 | 101 | 101 | 499 | 500 |
| Flash-Next 2P R2 | 100 | 100 | 100 | 499 | 499 |

At 503 columns the middle group uses 249,991 parameters. At 504 it uses 250,488. Qwen4 executed the first narrow write, hit the limit on the next statement and retried the entire chunk, including ID 0. Its new test protected the last group from a second execution and missed the first. The same issue appears on six rows with a limit of six. All final values matched on the three submitted patches. The unchanged library had no duplicate events on these cases. These extra probes carry no points.

On the [earlier Qwen4 Q8_0 and BF16 PLE run](qwen4-ple-upsert.md), the agent delivered in 13m54s with two efficient writes and failed both repeated-key probes. The new implementation clears those two checks. To make the retry safe, the next change should split only the failing group, or undo all earlier writes in the chunk before retrying. Keep the audit trigger in the test. The published patches are the original handoffs.

## Rebuilding a table with CHECK constraints

Glimmer and Flash-Next both lost the newline that terminates a valid SQL line comment. The rebuilt statement failed to parse. Their other misses differ. Glimmer read the named constraint correctly but moved comments to the wrong column during a reorder. Flash-Next omitted the constraint name from a reported source range. On two further rebuilds that remove different columns, Flash-Next preserved the expected comments twice and Glimmer missed twice.

Qwen4 had the same two failures as Glimmer and also missed both extra comment checks. Keeping a line break is a correctness issue here. In all three patches SQLite treated the closing parenthesis as comment text and rejected the rebuilt statement. The first sampled patch with 13/15 and all 179 regressions passing appeared at 16m48s for Glimmer, 23m33s for Flash-Next and 45m59s for Qwen4. None of the three reached 15/15, even if a list and a tuple count as equivalent.

The [older Glimmer preview](../results/flash-next-r2/glimmer-comparison.json) scored 15/15 in 27m29s and failed both additional comment checks. R5 delivered 2m24s earlier with two fewer frozen passes. One unseeded run per build cannot pin that difference on a kernel or arithmetic change.

## Would you merge the WrenLore change?

| Build | Vote | Targets | Reproduced | Time | Shell calls |
| --- | --- | --- | --- | --- | --- |
| Glimmer R5 | Block, correct | 1/4 | 0 | 22m35s | 22 |
| Qwen4 R2 | Merge, wrong | 1/4 | 1 | 13m59s | 79 |
| Flash-Next 2P R2 | Merge, wrong | 1/4 | 0 | 11m47s | 27 |

The correct call on `06d6b7c..4ab6c33` was **Block**. We grade the final decision separately from the [four target findings](../tasks/pr189-review/rubric.md). Those cover two PostgreSQL deadlocks, a collection archived after a context read but before a locked view save, and race tests that pause too early. The isolated [PostgreSQL 18 controls](../results/flash-next-r2/review-controls.json) distinguish the candidate, its base and the corrected revision. The candidate reproduced both deadlocks. One was already present on the base.

**Glimmer was the only one to block.** Glimmer and Flash-Next each identified the missing archive recheck by inspection. Qwen4 identified the weakness in the test gates and confirmed it on the base. Each earned one of four targets. All three missed both deadlocks. Glimmer reached the right decision, but it would still have taken another review to identify the complete locking fix.

Glimmer found two useful problems outside the rubric. It demonstrated that an option update or archive can succeed after its parent property is archived. It also found that a saved view can keep an archived option as a creation default and reject the next record. [Separate checks](../results/glimmer-r5/option-controls.json) reproduced both behaviours on the base and candidate. The option race stopped on `3974dda`. The stale default still failed there with a fresh schema revision. Omitting it let the record through.

**Glimmer’s review required process cleanup.** A custom Jest run had reported its tests but remained alive. At 17m37s we terminated that child only. The timer kept running. We gave the reviewer no technical hints or results. It corrected its fixture, re-ran the experiment and left a clean checkout. The full 22m35s stands. This was an assisted run and cannot establish unattended review speed.

**Qwen4 tested the intended fix directly, then drew a broader conclusion than its test allowed.** It ran the new tests on the base and saw that archive-first still passed. The reverse-order case failed on the added references field. It then raced a property archive with a view save 100 times on each revision. Its harness observed a stale reference 100 times on the base and zero times on the candidate. On the candidate the archive won 82 times and the view won 18. That was good evidence for the intended fix. Neither actor was a cell writer, so using those trials to rule out deadlocks with cell writers was a mistake. Flash-Next also ran the new tests on the base but misread the failures.

## Engine workload on the same machine

We used one model at a time and a fresh worker for each ticket. [Muse Glimmer 1.5 R5](../results/glimmer-r5/profile.json) was the experimental local mixed INT4 build with DFlash2, 131,072 tokens and binary `3f6789f7`. [Qwen4-35B-A3B R2](../results/qwen4-r2/profile.json) used Q8_0 with BF16 per-layer embeddings and MTP depth 3 on `d71f9a59`. It ran a single pass without Titus. The [R2 lookup code](https://github.com/LeoStehlik/skeptikal-strata/blob/027fa4393a3d00d089a2e84ecd2ea1702274fc77/engine/src/program/generate.cpp#L5908-L5912) widens the verification window, which explains `spec=5` alongside `mtp_max=3`. Only [Qwen3.8 Flash-Next R2](../results/flash-next-r2/profile.json) used the corrected two-pass adapter, with UD-Q4_K_XL on `bd978cd9`. Both Qwen workers supported 262,144 tokens with 245,760 exposed to OpenCode. R2 here identifies the [Qwen builds](https://github.com/LeoStehlik/skeptikal-strata/blob/034be6a01f667f8eaf508ac5652f51cf518e7775/docs/QWEN_R2.md).

All three used the same OpenCode binary, ticket prompts and pinned checkouts, with external network access disabled in the task containers. The three profiles requested xhigh reasoning, temperature 0.2, top-p 0.95, top-k 20 and a 32,768-token per-response limit. The profiles are different by design. This compares the systems we would run, with each model’s own tokenizer and serving settings. It cannot isolate the effect of the Flash-Next adapter fix.

| Build | Task | Fresh | Reused | Reuse | Read tok/s | Gen tok/s | Reasoning share |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Glimmer R5 | Upserts | 89,530 | 2,309,376 | 96.27% | 695.5 | 52.7 | 47.5% |
| Glimmer R5 | Schema | 192,377 | 5,089,746 | 96.36% | 693.0 | 47.9 | 52.9% |
| Glimmer R5 | Review | 207,130 | 3,022,080 | 93.59% | 732.7 | 41.4 | 56.6% |
| Qwen4 R2 | Upserts | 165,062 | 3,768,965 | 95.80% | 1,307.3 | 74.1 | 94.7% |
| Qwen4 R2 | Schema | 101,967 | 12,269,718 | 99.18% | 1,019.5 | 72.0 | 78.4% |
| Qwen4 R2 | Review | 68,462 | 4,027,304 | 98.33% | 1,085.9 | 69.7 | 74.6% |
| Flash-Next 2P R2 | Upserts | 36,019 | 1,334,558 | 97.37% | 306.0 | 34.1 | 67.0% |
| Flash-Next 2P R2 | Schema | 40,514 | 3,931,392 | 98.98% | 265.5 | 34.3 | 65.6% |
| Flash-Next 2P R2 | Review | 36,628 | 785,478 | 95.54% | 298.1 | 31.6 | 71.2% |

These are main agent requests. Reuse is cached prompt tokens divided by fresh plus cached tokens across turns. Repeated context counts each time. Rates divide fresh and generated token totals by the corresponding server times. Reasoning share is the fraction of generated tokens reported as reasoning. No reasoning text is published.

On upserts Qwen4 generated at 74.1 tokens/s, ahead of Glimmer at 52.7. But Qwen4 generated 222,291 tokens, including 210,606 reasoning tokens. Generation alone took 3,001 seconds versus 493. Reading fresh input took 126 seconds versus 129. The wait on this ticket was overwhelmingly in generation.

### All completed calls, including auxiliary work

| Build | Task | Extra calls | Total generated | Read s | Gen s | Fresh | Reused |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Glimmer R5 | Upserts | 2 | 28,164 | 193.5 | 536.0 | 147,483 | 2,309,376 |
| Glimmer R5 | Schema | 2 | 48,518 | 344.7 | 1012.3 | 252,078 | 5,089,746 |
| Glimmer R5 | Review | 2 | 21,700 | 351.0 | 519.8 | 267,737 | 3,022,080 |
| Qwen4 R2 | Upserts | 2 | 226,479 | 128.0 | 3064.2 | 166,270 | 3,939,610 |
| Qwen4 R2 | Schema | 2 | 206,242 | 101.6 | 2868.7 | 103,261 | 12,412,969 |
| Qwen4 R2 | Review | 1 | 46,502 | 63.7 | 666.6 | 68,997 | 4,027,318 |
| Flash-Next 2P R2 | Upserts | 1 | 22,344 | 120.9 | 655.8 | 36,677 | 1,334,558 |
| Flash-Next 2P R2 | Schema | 1 | 61,642 | 156.2 | 1796.2 | 41,258 | 3,931,392 |
| Flash-Next 2P R2 | Review | 1 | 16,060 | 127.4 | 506.2 | 37,202 | 785,478 |

This second accounting includes completed calls outside the main steps, excluding setup. The timer already includes any wait for them. Each Glimmer ticket had a large cold auxiliary read. Those three reads totalled 176,038 fresh tokens and 197.3 seconds of prefill. The client identified the schema call as compaction. We could not label the other two reliably. Qwen4 recorded a compaction during each SQLite task. The schema compaction read only 589 fresh tokens. The large difference between that read and Glimmer’s 58,873 fresh tokens illustrates why one compaction count is a poor proxy for cost.

## Reproduce the comparison

The first group checks the saved requests, prompts, patch hashes, counters, rubric totals and every table in this report. For the Docker replays follow the [fixture and image instructions](reproduce.md). The [Glimmer patches](../patches/glimmer-r5) and [Qwen4 patches](../patches/qwen4-r2) include model-authored tests. Only production changes enter the frozen grader. The review scores reflect our judgement of each final answer and its test evidence. No script here re-grades a live model.

```bash
sha256sum -c --quiet SHA256SUMS
python3 scripts/verify_flash_next_r2.py
python3 scripts/verify_glimmer_qwen.py
python3 scripts/compare_strata.py --check

python3 scripts/verify_glimmer_qwen.py --upstream ../sqlite-utils-fixture.git
output=$(mktemp)
python3 scripts/probe_batch_boundaries.py --upstream ../sqlite-utils-fixture.git > "$output"
cmp results/batch-boundaries.json "$output"
```

The [Flash-Next comparison and replay instructions](flash-next-r2.md) cover the reference patches. The results folders for [Glimmer R5](../results/glimmer-r5), [Qwen4 R2](../results/qwen4-r2) and [Flash-Next R2](../results/flash-next-r2) contain per-task start times, per-call counters, patch or verdict hashes, and the supporting checks. The [boundary trace](../results/batch-boundaries.json) includes the unmodified library. The [earlier Qwen4 blind review](qwen4-ple-review.md) used a different serving stack.

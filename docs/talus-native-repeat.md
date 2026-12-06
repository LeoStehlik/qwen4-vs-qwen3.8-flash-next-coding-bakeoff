# Talus and Titus two-pass repeat on Tiercel

6 December 2026. A second native Talus run solved the frozen sqlite-utils bulk-upsert ticket in **22m08s**. The first solved it in **21m54s**. Both used the same saved Talus server, HIP library, model, adapter, profile and OpenCode 2.3.2 harness. The fresh run started after an isolated tool-call smoke test and an engine restart. Each session started on sqlite-utils at `8c3da23` with the same [upsert task](../tasks/upsert), a one-hour limit and a separate hidden grader. Coding time runs from session creation through the last OpenCode update. Model loading and external grading are excluded.

| Operating configuration | Hidden checks | Coding time | First source edit | OpenCode output tokens | Native decode tok/s | SQL writes for 200 mixed rows |
|---|---:|---:|---:|---:|---:|---:|
| Native Talus, Dec 5 | 14/14 | 21m54s | 9m03s | 39,266 | 36.3 | 200 |
| Talus CLI behind the corrected Strata frontend, Dec 5 | 1/14 | 60m cutoff | None | 118,020 | 35.2 | — |
| Native Talus repeat, Dec 6 | 14/14 | 22m08s | 12m14s | 40,786 | 36.2 | 2 |

## What the agent produced

The first production patch captured at 12m21s already passed all 14 hidden cases and all 157 regression tests. The final patch passed those again, as well as the full suite (1,519 passed, 16 skipped). The agent’s own tests passed 24/24 against its implementation and 12/24 against the starting code. The candidate made its first successful source edit at 12m14s. Snapshot timing was sampled every eight seconds. Source-edit timing uses OpenCode’s completion event. SQL write count measures batching on one data fixture.

## Where the extra time went

Across completed native generations, the first winning run spent 79.5 seconds on prompt processing and 18m03s decoding. The slow run spent 86.6 seconds on prompt processing and 58m09s decoding. Its longest turn generated 32,768 tokens in 15m49s and emitted zero tool-call openers. All 27 tool actions completed, and the final checkout had no tracked source changes. The repeat spent 82.3 seconds on prompt processing and 18m48s decoding. Separate native and OpenCode token totals appear in the JSON because they count different events.

## Why these were different experiments

The one-hour arm reused the Talus CLI but changed the HTTP frontend to Strata, the prefill setting to 4,096 and the sampler seed to 1700 plus the backend request ordinal (1702 for the first task request). The native configuration allows the prefill chunk size to grow to 16,384. Without an explicit seed, Talus takes a native monotonic clock reading for sampling. Neither historical nor repeated native score used a client seed. A separate capture of the fresh OpenCode request matched the prior capture after substituting its calendar date. Only two input token positions changed in the native rendering. For the same fixed December 5 request, Strata preserved thirteen optional strict=false fields in the tool definitions, adding 65 input tokens.

## Controlled first-decision replays

Each condition started a fresh Talus CLI. The diagnostic used the actual opening token IDs and the same temperature (0.2), top-p (0.95), top-k (20), two-pass adapter and hardware. Generation was capped at 256 tokens. All first tool calls finished inside that cap. The probe only decoded the opening response. No tool ran.

| Arm | Input tokens | Prefill | Seed | Output tokens | Emitted tools | First 12 hex digits of output hash |
|---|---:|---|---:|---:|---|---|
| native | 6,144 | auto:16384 | 1702 | 64 | shell | `d4fe31eb1038` |
| seed | 6,144 | auto:16384 | 1703 | 103 | shell, glob | `59a135128d79` |
| schema | 6,209 | auto:16384 | 1702 | 64 | shell | `d4fe31eb1038` |
| chunk | 6,209 | 4096 | 1702 | 64 | shell | `d4fe31eb1038` |
| date | 6,144 | auto:16384 | 1702 | 64 | shell | `e52a3621ddec` |
| native repeat | 6,144 | auto:16384 | 1702 | 64 | shell | `d4fe31eb1038` |

The stored 64-token opening from the slow run has hash prefix `d4fe31eb1038`. At seed 1702 the native and Strata-rendered prompts produced this exact opening, including with a 4,096 prefill chunk. The cold native repeat produced the same bytes. Changing only the seed to 1703 produced 103 tokens and requested both shell and glob. Changing only the calendar date altered the response tokens while preserving the choice of a single shell tool. These controls cover only the opening decision. Determining why the original session never edited would require controlling later tool results and subsequent sampling as well. Two successful native runs establish repeatability for this task and configuration. More independent tasks and seeds would be needed to estimate a general success rate.

## Serving after the experiment

Tiercel’s persistent Qwen3.8 Flash-Next service was restored. The live process used the Fateev adapter at two passes. An authenticated request from Kobe’s configured OpenCode provider returned the expected answer at 2026-12-06T12:45:40+00:00.

[Recorded results](../results/titus-t2/native-repeat/results.json) · [Generated patch](../patches/titus-t2/upsert-talus-native-repeat.patch) · [Independent final grade](../results/titus-t2/native-repeat/grade.json) · [Scored source snapshots](../results/titus-t2/native-repeat/scored-edits.json) · [First-decision controls](../results/titus-t2/native-repeat/first-call-probes.json)

The [native Strata follow-up](strata-native-repeat.md) runs the same task and compares both engines directly on the long generation.

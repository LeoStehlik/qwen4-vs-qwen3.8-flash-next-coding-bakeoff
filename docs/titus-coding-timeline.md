# Tiercel coding timeline — Qwen4, Titus and Qwen3.8 Flash-Next

**Native Talus + Titus with MTP off finished the SQLite upsert twice in about 22 minutes.** The 1/14 Talus run used Strata’s frontend and a fixed seed schedule. Our native Strata + Titus rerun produced a 14/14 patch by 31m00s and continued testing and reviewing until the one-hour cutoff.

These are the 17 scored OpenCode coding sessions from 4–6 December 2026 on Tiercel’s 128 GB Strix Halo. All clock times are **CET (UTC+1)** in 24-hour format. The main table shows clock times to the minute. **T2** means two passes. At a cutoff, the grader scored the working tree the agent had left.

| # | Date | Start → stop, CET | Model and serving setup | Coding task | Score | Elapsed |
|---:|---|---|---|---|---:|---|
| 1 | Dec 4–5 | 23:35 → 00:00 | Qwen4, llama.cpp + MTP | SQLite upsert | 14/14 | 24m59s |
| 2 | Dec 5 | 00:02 → 00:13 | Qwen3.8 Flash-Next, Strata T2 | SQLite upsert | 14/14 | **10m39s** |
| 3 | Dec 5 | 00:15 → 00:51 | Qwen3.8 Flash-Next, Strata T2 | SQLite schema constraints | 13/15 | 36m40s |
| 4 | Dec 5 | 00:52 → 01:52 | Qwen4, llama.cpp + MTP | SQLite schema constraints | 8/15 | 60m cutoff |
| 5 | Dec 5 | 12:11 → 13:11 | Qwen4, our first Strata + Titus port | SQLite upsert | 1/14 | 60m cutoff |
| 6 | Dec 5 | 13:18 → 14:18 | Qwen4, same first Strata + Titus port | SQLite schema constraints | 0/15 | 60m cutoff |
| 7 | Dec 5 | 14:43 → 15:03 | Qwen4, native Talus, stock model | SQLite upsert | 14/14 | 20m37s |
| **8** | **Dec 5** | **15:05 → 15:27** | **Qwen4, native Talus + Titus T2** | **SQLite upsert** | **14/14** | **21m54s** |
| 9 | Dec 5 | 16:40 → 17:40 | Qwen4, stock Strata, seeded control | SQLite upsert | 14/14 | 60m cutoff |
| 10 | Dec 5 | 17:51 → 18:33 | Qwen4, Strata + Titus, initial FP32 and tokenization fixes | SQLite upsert | 1/14 | 41m55s |
| 11 | Dec 5 | 18:45 → 19:45 | Qwen4, original Strata + Titus port, seeded control | SQLite upsert | 1/14 | 60m cutoff |
| 12 | Dec 5 | 20:02 → 21:02 | Qwen4, repaired Strata + Titus, seeded | SQLite upsert | 8/14 | 60m cutoff |
| **13** | **Dec 5** | **21:21 → 22:21** | **Qwen4, Talus engine behind Strata’s frontend, seeded** | **SQLite upsert** | **1/14** | **60m cutoff** |
| 14 | Dec 5 | 22:39 → 22:59 | Qwen4, repaired Strata + Titus | WrenLore clipboard | 11/13, type check failed | 20m cutoff |
| **15** | **Dec 6** | **13:19 → 13:41** | **Qwen4, native Talus + Titus T2 rerun** | **SQLite upsert** | **14/14** | **22m08s** |
| **16** | **Dec 6** | **13:51 → 14:51** | **Qwen4, our native Strata + Titus T2**, adaptive prefill, no fixed seed | **SQLite upsert** | **14/14** | **Passing at 31m00s, 60m cutoff** |
| **17** | **Dec 6** | **18:46 → 19:31** | **Qwen4, native Talus + Titus T2 with MTP** | **SQLite upsert** | **14/14** | **45m16s** |

## Leo’s verdict

Our Strata + Titus implementation for looped Qwen4 still doesn’t seem reliable enough for day-to-day coding. If we use looped Qwen4, I’d use **native Talus + Titus**. It did a consistently good job on the upsert ticket, finishing both MTP-off runs with 14/14 in about 22 minutes.

**Our Strata implementation of Qwen3.8 Flash-Next in a two-pass loop is still my first choice on Tiercel.** On the same ticket it scored 14/14 in **10m39s**, over twice as fast as either native Talus + Titus MTP-off run. That’s the comparison behind my choice. The separate batching probe showed an advantage for the second Talus patch, which handled the 200 mixed rows in two writes. The first Talus patch and the Flash-Next patch each used 200. [Original coding comparison](https://github.com/LeoStehlik/qwen4-vs-qwen3.8-flash-next-coding-bakeoff/blob/2ea1d681d11ccfb6b11d233f54ed9b32402abe79/README.md)

## First edit, first passing patch and end of session

| Run | First source edit | First captured 14/14 patch | Session ended |
|---|---|---|---|
| **#8 · Native Talus original** | 15:14:13, **9m03s in** | Final patch graded. Earlier snapshots unavailable. | 15:27:03 |
| **#15 · Native Talus repeat** | 13:31:23, **12m14s in** | 13:31:30, **12m21s in** | 13:41:17 |
| **#16 · Our native Strata repeat** | 14:20:59, **29m33s in** | 14:22:26, **31m00s in** | 14:51:25 |
| **#17 · Native Talus with MTP** | 19:00:42, **14m21s in** | 19:00:56, **14m35s in** (edit replay) | 19:31:37 |

The first-edit timestamps come from completed OpenCode edits. In runs #15 and #16 we also captured source changes every eight seconds and graded them independently after the agent stopped. In #16 the three successive patches scored 1/14, 8/14 and 14/14. The last of those passed all 157 targeted regressions and used two SQL writes. The final patch passed 1,519 full-suite tests, with 16 skipped. [Strata snapshots, grades and timings](https://github.com/LeoStehlik/qwen4-vs-qwen3.8-flash-next-coding-bakeoff/blob/2ea1d681d11ccfb6b11d233f54ed9b32402abe79/results/titus-t2/strata-native-repeat.json)

Run #17’s second source edit passed every hidden and targeted regression check. It already handled 200 mixed rows in two writes. The agent spent another **30m41s** adding tests and checking its work. [MTP comparison with Flash-Next and both native Talus baselines](talus-mtp-upsert.md)

## Why the Talus and Strata times differ

**Run #13 changed the serving path.** It used the Talus inference binary behind the corrected Strata HTTP frontend, a fixed per-request seed schedule and 4,096-token prefill chunks. Native Talus runs #8 and #15 used Talus’s own frontend, an engine-selected seed and adaptive prefill up to 16,384 tokens. In #13 the agent generated 118,020 recorded tokens and made no source edit. The unmodified checkout already passed one hidden case. [Talus rerun and controls](https://github.com/LeoStehlik/qwen4-vs-qwen3.8-flash-next-coding-bakeoff/blob/2ea1d681d11ccfb6b11d233f54ed9b32402abe79/docs/talus-native-repeat.md)

**Run #16 spent most of its first-edit delay generating.** By the time Strata made its first source edit, OpenCode had recorded 47,084 output tokens, compared with 18,036 and 24,147 in the native Talus runs. One Strata response took 15m50s to generate 26,887 tokens and then successfully issued a file read. At the fresh Talus run’s measured speed, the extra token count accounts for about 10m28s of the 17m19s first-edit gap. Slower decode accounts for about 6m07s, with another 43 seconds in prefill. [Native Strata breakdown](https://github.com/LeoStehlik/qwen4-vs-qwen3.8-flash-next-coding-bakeoff/blob/2ea1d681d11ccfb6b11d233f54ed9b32402abe79/docs/strata-native-repeat.md)

**The other tickets tested different behavior.** The schema scores use the original 15-case contract. On the WrenLore clipboard ticket the repaired port passed 11 of 13 runtime checks. It missed the fallback for a browser with an empty clipboard object and changed the public fallback’s return type. The separate TypeScript contract check caught that change. [Schema grading](https://github.com/LeoStehlik/qwen4-vs-qwen3.8-flash-next-coding-bakeoff/blob/2ea1d681d11ccfb6b11d233f54ed9b32402abe79/docs/findings.md) · [Clipboard grading](https://github.com/LeoStehlik/qwen4-vs-qwen3.8-flash-next-coding-bakeoff/blob/2ea1d681d11ccfb6b11d233f54ed9b32402abe79/docs/titus-t2.md)

## Diagnostic replays and return to service on 6 December

| Time, CET | What ran | Result |
|---|---|---|
| 13:42–13:44 | Six short Talus opening-prompt replays | Changing only the seed changed the first tool choice. Changing the tool-schema serialization or prefill chunk size preserved the original response at the tested seed. |
| 13:49 | Strata startup check before #16 | The standard launcher dropped the Titus flags. The check caught it before OpenCode received the task. The scored process was verified at two passes. |
| 14:54–15:01 | Fixed-seed replays of the long turn through Strata and Talus | On the same cold 38,303-token input, Strata issued a shell call in a 131-token response and Talus issued a grep call in 183 tokens. Changing only Strata’s sampling filter order preserved all 131 output tokens. |
| 15:01–15:03 | Strata replay with the prefix cache warmed | It reused 37,033 tokens, the same count as the live turn, and issued a tool call within a 169-token response. The original seed and exact cache history remain unknown. |
| 15:05 | Authenticated OpenCode request from Kobe | Tiercel was serving Qwen3.8 Flash-Next on our Strata build with the Fateev adapter at two passes. |

The large cold prompt took 113 seconds to process on Strata and 33 seconds on Talus. During the live 26,887-token response, prefix reuse reduced Strata’s prefill to 4.2 seconds. These short replays help explain the timing and are counted separately from the 17 coding sessions. [Same-input replay evidence](https://github.com/LeoStehlik/qwen4-vs-qwen3.8-flash-next-coding-bakeoff/blob/2ea1d681d11ccfb6b11d233f54ed9b32402abe79/docs/strata-native-repeat.md)

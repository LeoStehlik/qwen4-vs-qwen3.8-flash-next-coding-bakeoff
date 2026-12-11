# What changed when GLM could reuse its context?

On December 11, 2026, the repaired engine reused **95.32%** of prompt tokens on a real SQLite coding run. GLM still submitted an empty patch after **82m43s** and scored **1/14**. The same setup then completed a blind WrenLore merge review without a deadline. It wrote seven PostgreSQL probes, reproduced a genuine deadlock on the base commit and recommended **Merge**. The candidate introduced a different deadlock that GPT-6.1-Sol at high reproduced and correctly blocked. [Blind review and prior model results](glm53-blind-review.md)

## Three SQLite runs

All three used OpenCode 2.3.2 and the same frozen sqlite-utils checkout and prompt. The model was **turboderp/GLM-5.3-Flash-exl3**, branch `sc_2.60bpw`, revision `24781209f2862a939cc21e01d256c943bd1a58a3`. Tiercel has a Ryzen AI Max+ 395, Radeon 8060S (gfx1151) and 128 GB unified RAM. Sampling used temperature 0.2, top-p 0.95 and top-k 20, with speculative depth 3. Recorded times below start when the client started the task. [Pinned weights](https://huggingface.co/turboderp/GLM-5.3-Flash-exl3/tree/24781209f2862a939cc21e01d256c943bd1a58a3) · [Frozen prompt](../tasks/upsert/prompt.txt)

| Setup | Start (UTC) | Time | Acceptance | Recorded output on completed coding calls | SQL statements × rows | Correct rows |
|---|---|---:|---:|---:|---|---:|
| GLM, Crucible v0.44.3 | 07:01:06 | 60m cutoff | 1/14 | 18,356 | 1 × 200 | 0/200 |
| GLM, v0.44.6 + first cache patch | 16:16:59 | 60m cutoff | 1/14 | 29,127 | 0 writes; binding error | 0/200 |
| GLM, reserved checkpoints | 18:21:10 | 82m43s, operator stop | 1/14 at 60m, 80m and stop | 38,197 | 1 × 200 | 0/200 |
| Qwen3.8 Flash-Next, Strata two-pass | earlier run | 10m39s | 14/14 | 16,822 | 200 × 1 | 200/200 |
| Qwen4, Talus/Titus two-pass, native repeat | earlier run | 22m08s | 14/14 | 40,786 | 2 × 100 | 200/200 |

The first and third GLM checkouts were unchanged. One acceptance case already passed on untouched sqlite-utils. The second run produced a patch but bound 300 values to 200 placeholders, so SQLite rejected it before it wrote a row. It also regressed compound-primary-key upserts (156/157 targeted tests, 1,518 passes, one failure and 16 skips in the full suite). The final run passed all 157 targeted tests and all 1,519 non-skipped tests in the full suite, yet all 200 probe rows still had incorrect values. Statement count measures batching only after the stored values are checked. [Initial run](glm53-crucible-upsert.md) · [Second run and trace](../results/glm53-crucible/upsert-cache-starved/result.json) · [Second-run patch](../patches/glm53-crucible/upsert-cache-starved.patch) · [Final grades and SQL trace](../results/glm53-crucible/upsert-reserved/grade.json)

| GLM coding calls only | Completed calls | Cached / cumulative prompt tokens | Weighted prefill / decode (tok/s) | Median first token |
|---|---:|---:|---:|---:|
| Original | 19 | 0 / 494,826 | 429.25 / 15.97 | 127.06s, client first content |
| First cache patch | 25 | 0 / 853,378 | 461.5 / 17.3 | 72.39s, server |
| Reserved checkpoints | 44 | 1,835,008 / 1,925,170 | 311.19 / 17.00 | 4.11s, server |

On the third run the first call was cold and all 43 follow-ups hit. An additional OpenCode compaction read 36,427 tokens cold and generated 12,098. It occupied the single slot for 13m48s. The next coding call queued for 13m47s, restored 52,224/54,327 tokens and spent 6.90s in prefill. The final canceled call generated another 23,136 tokens according to the engine. Total output including compaction and that canceled call was **73,431**, excluding title generation. Calls that ended before HTTP usage arrived are excluded from throughput and reuse denominators. No other client contributed model requests during scoring. Some CPU-only regression checks shared the host. [Aggregate usage](../results/glm53-crucible/upsert-reserved/usage.json) · [Per-call timings](../results/glm53-crucible/upsert-reserved/turns.json)

## Why the first cache fix mattered, and why it needed a second

The original GLM backend needed cross-request capture and restore of both recurrent KDA state and latent MLA KV, plus compatible MTP state. The first upstream fix restored 3,968/4,096 tokens on a 128-token prefill grid. It also restored a shallow tool prefix with enough host headroom. But in the second SQLite run, all 24 consecutive request pairs preserved the preceding prompt token for token and **none** hit. Eligible host memory measured 1.54–1.92 GiB during 17 prefills. A control using the production admission logic refused a new checkpoint at 1.75 GiB against an 8 GiB reserve and accepted the same capture at 12 GiB. Token-prefix drift could not explain these observed misses. [Original issue](https://github.com/jaedync/crucible-strix-halo/issues/61) · [Merged state capture and restore, PR #62](https://github.com/jaedync/crucible-strix-halo/pull/62)

The second fix reserves two 768 MiB buffers at startup on an opted-in single slot, leaving 512 MiB of the 2 GiB budget for ordinary caching. A live branch can advance its deepest completed prefill boundary in the same allocation. If startup admission refuses the reserve, the full budget stays with the ordinary cache. The matched trials used the initial reservation build `e682717` on v0.44.6 plus `4a7b495`. The upstream revision additionally protects a shared prompt boundary. Both fixes merged on December 11. [Merged reserved-checkpoints change and validation, PR #64](https://github.com/jaedync/crucible-strix-halo/pull/64)

| Same input on the 114,688-context, 512-token-chunk, one-slot profile | Cached / prompt | Server TTFT | Output |
|---|---:|---:|---:|
| A, exact repeat, first patch | 6,144 / 66,042 | 184.48s | 161 tokens |
| A, exact repeat, reserved | 65,536 / 66,042 | 1.62s | 161 tokens |
| B, tool extension, reserved, bypass | 0 / 66,996 | 204.49s | 266 tokens |
| B, same request, reserved, auto | 65,536 / 66,996 | 4.85s | 266 tokens |

The warm and cold B runs returned identical normalized greedy output. Default and exact GPU fixtures compared continuation logits byte for byte. Editing an early token gave a cold miss in the synthetic branch test, then a hit on repeat. A fresh authenticated OpenCode read returned the exact file value, reusing 5,632/5,724 prompt tokens. Compare the matched replays to judge the cache fix: the scored trajectories were unseeded, and the second SQLite run used 245,760 context and 2,048 prefill rows. [Matched per-request measurements and output digests](../results/glm53-crucible/matched-cache-replay.json)

Live OpenClaw traffic corroborated the result. Session A started cold at 59,402 prompt tokens and 179.76s TTFT. Its next turn restored 59,392/60,818 (97.7%) in 4.99s TTFT. After traffic from session B, A still restored 65,536/66,070 at 2.13s. B's own turns restored 24,064/25,416 and 25,088/26,360. These were serial turns on one serving slot. A third branch can evict an older one. Simultaneous production streams, long-term retention, and a real 245,760-token warm replay remain open. On the tested pack a 768 MiB buffer fits the 104,448-token boundary on a 512-token grid. That upper bound comes from size arithmetic.

## Reproduce the submitted SQLite grades

Use the repository's [replay environment](reproduce.md). Score the two unchanged checkouts with `python3 scripts/replay.py --task upsert --patch /dev/null --full`. For the middle run, substitute `patches/glm53-crucible/upsert-cache-starved.patch` for `/dev/null`. The test source revision is `8c3da23ae856055a67bb5325364e52fde8074ec4`. Replaying an empty patch should produce 1/14. For a fresh model comparison, measure both time to a correct patch and the SQL statement shape of the resulting implementation, and record any compaction or canceled stream separately.

Before publication both submitted states were replayed on CPU from the pinned upstream revision. The independent replays matched the recorded acceptance, targeted and full-suite counts, skips and identities of every failure. After the experiment GLM was selected for ongoing Discord use. That operational choice is independent of the two coding grades.

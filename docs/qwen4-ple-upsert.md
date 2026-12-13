# SQLite bulk upserts — Qwen4 Q8_0 with BF16 PLE vs Q8 PLE and Flash-Next

**Qwen4 with BF16 PLE handed off in 13m54s, 9m14s faster than the preceding Q8 PLE run. It still lost the last update on a repeated key.** Flash-Next two-pass finished in 10m39s and preserved update order in both extra checks. It remains the coding pick on this ticket.

## Delivery and SQL batching

| Configuration | Handoff | Generated tokens | Frozen checks | SQL writes for 200 rows | Extra order checks |
|---|---:|---:|---:|---:|---:|
| Qwen3.8 Flash-Next, Strata two-pass | **10m39s** | **16,822** | 14/14 | 200 × 1 | 2/2 |
| Qwen4 Q8_0, Q8 PLE · 12 Dec | 23m08s | 93,236 | 14/14 | 2 × 100 | 0/2 |
| Qwen4 Q8_0, BF16 PLE · 13 Dec | 13m54s | 55,428 | 14/14 | 2 × 100 | 0/2 |

The batching probe traces actual SQLite statements on two consecutive groups of 100 distinct keys and verifies the stored values. Both Qwen4 patches batch that input efficiently. Flash-Next writes one row at a time on this fixture. The count alone does not measure database latency.

## The update that went missing

Start with `id=1, a=0, b=0`. Apply these three records in one batch.

```python
[{"id": 1, "a": 1}, {"id": 1, "a": 2, "b": 2}, {"id": 1, "a": 3}]
```

The BF16 candidate groups all records with the same supplied columns. It writes the first and third records together, then applies the middle record last. That overwrites the intended final value of `a`. The table shows the values of `(a, b)` after each update, captured by a SQLite trigger.

| Implementation | All three keys are integer 1 | Middle key is the string "1" |
|---|---|---|
| Sequential reference and Flash-Next | (1,0) → (2,2) → (3,2) | (1,0) → (2,2) → (3,2) |
| Qwen4 Q8 PLE | (3,2) | (3,0) → (2,2) |
| Qwen4 BF16 PLE | (1,0) → (3,0) → (2,2) | (1,0) → (3,0) → (2,2) |

Each extra check requires both the final row and the sequence of updates to match sequential execution. Q8 PLE got the final row right with identical integer keys but collapsed three events into one. BF16 PLE got the final row wrong even with identical keys. Both failed when SQLite resolved the string and integer to the same primary key. Repeating without the trigger gave the same final values.

**Why 14/14 missed this.** The frozen repeated-key test writes `name`, then `age`, then `name` again. The model’s own test used the same pattern with `a` and `b`. Reordering those writes can preserve both final values. The separate diagnostic makes the middle update write both columns so the last writer matters. The frozen score stays unchanged.

A practical fix would batch consecutive records with the same supplied columns and flush when the shape changes. That retains the two large statements on the 200-row fixture and preserves input order on the alternating example. This is a proposed change, outside the scored runs.

## What happened before handoff

| Measure | Q8 PLE | BF16 PLE |
|---|---:|---:|
| First sampled production edit | 15m36s | 6m24s |
| First sampled patch passing the frozen 14 | 16m08s | 6m48s |
| Model calls / tool calls | 45 / 47 | 48 / 58 |
| Prefill, tokens/s | 764.76 | 786.18 |
| Generation, tokens/s | 78.57 | 76.82 |
| Input served from cache | 99.09% | 98.32% |
| Responses at the 32,768-token limit | 1 | 0 |

The BF16 run generated **40.5% fewer tokens** despite more tool calls. Its generation rate was slightly lower. The first 14/14 snapshot was byte-identical to the production patch at handoff. The agent spent much of the remaining time on tests, documentation and verification. It documented input-order preservation without testing the overlapping writes above.

The BF16 agent reproduced the original bug on both upsert backends. Of its 22 new test cases, 15 failed on the original code and all 22 passed on its candidate. Independent replay used only the production diff and recorded **14/14 acceptance, 157/157 targeted regressions, 1,519 full-suite passes and 16 skips**. The batch and ordering probes remain separate from that score.

## Controls and timing

Both Qwen4 runs used the Q8_0 backbone on patched llama.cpp Vulkan with MTP on a 128 GB AMD Strix Halo. The second configuration supplied a BF16 override for the per-layer token embedding tensor. Each used the same OpenCode harness, frozen prompt, isolated checkout of `sqlite-utils` at `8c3da23` and one-hour budget. These are single runs without a fixed seed. The time difference cannot be attributed to PLE precision alone.

Handoff uses the last recorded agent session update. Production samples were taken every eight seconds and timed from the first visible event. Throughput uses matched evaluation time across 93 model calls. Each step matched an engine request by uncached input and output token counts. Cache reuse counts repeated prefixes across requests.

## Evidence and replay

[BF16 PLE production patch](../patches/qwen4-vulkan-q8/upsert-bf16-ple.patch) · [Grades, trigger traces and paired timings](../results/qwen4-vulkan-q8/upsert-bf16-ple.json) · [Earlier order traces](../results/qwen4-vulkan-q8/order-probe.json) · [Flash-Next and original Qwen4](../results/scorecard.json) · [Prior Q8 PLE run](qwen4-vulkan-q8.md#bulk-upserts-and-write-order) · [Agent prompt](../tasks/upsert/prompt.txt)

Use the [replay environment](reproduce.md) and a local clone of `sqlite-utils` containing the pinned revision. These commands apply only the candidate production diff, run the frozen checks and batch probe, then print the two order traces. Compare the bulk and sequential entries in the JSON. The order probe emits observations and exits successfully even when they differ.

```bash
fixture=../sqlite-utils-fixture.git
patch=patches/qwen4-vulkan-q8/upsert-bf16-ple.patch
python3 scripts/replay.py --upstream "$fixture" --task upsert --patch "$patch" --full --probe
python3 scripts/replay_upsert_order.py --upstream "$fixture" --patch "$patch"
```

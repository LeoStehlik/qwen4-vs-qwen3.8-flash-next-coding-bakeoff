# Qwen4 Q8_0 with speculative decoding on Strix Halo

**Keep Qwen3.8 Flash-Next two-pass for coding.** Qwen4 Q8_0 produced a more complete schema implementation than the earlier patched Vulkan Q4 run. It took over twice as long as Flash-Next to hand over the bulk upsert fix and lost an update on an additional test. Its blind review missed both PostgreSQL deadlocks.

The decision criterion was better work in less time from task assignment to handoff. A fast first draft and a high decode rate are useful, but neither establishes delivery. Each row represents one attempt. These results do not rank the models for conversation or research.

| Q8_0 task | Result | Elapsed | Generated tokens | Delivery assessment |
|---|---|---:|---:|---|
| SQLite partial bulk upserts | 14/14 | 23m08s | 93,236 | Passes the frozen suite. Block on the extra order probe. |
| SQLite CHECK constraints | 14/15 | 60m cutoff | ≥240,523 | No handoff by the deadline. The continuation finished with the same patch. |
| WrenLore clipboard | 12/13 and failed types | 6m23s | 28,018 | Shared helper broke the API contract. |
| WrenLore blind review | Merge | 15m46s | 55,841 | Wrong decision. One of four issues identified. |

Q8 ran on patched llama.cpp with Vulkan and its built-in multi-token prediction (MTP) drafter. **No loop adapter was loaded.** Three is the maximum draft length. The earlier Talus + Titus and Strata two-pass results use different inference paths.

## Bulk upserts and write order

The [Q8 patch](../patches/qwen4-vulkan-q8/q8-upsert.patch) passed **14/14 hidden checks**, **157/157 targeted regressions** and **1,519 full-suite tests** with 16 skips. A clean replay reproduced those counts. The first complete production patch sampled at 16m08s was byte-identical to the handoff. Even that sample arrived after Flash-Next finished. The agent also wrote tests in its checkout. The exported SQLite diffs include production files only so the grader can run the same unmodified suites on every candidate.

| Model on this ticket | Frozen score | Handoff | Generated tokens | Writes on the 200-row probe |
|---|---:|---:|---:|---:|
| Flash-Next, Strata two-pass | 14/14 | 10m39s | 16,822 | 200 × 1 row |
| Qwen4, original UD-Q4_K_XL Vulkan run | 14/14 | 24m59s | 85,910 | 2 × 100 rows |
| Qwen4, Q8_0 patched Vulkan | 14/14 | 23m08s | 93,236 | 2 × 100 rows |

The [batch probe](../tasks/upsert/batch_probe.py) verifies the rows and counts actual SQL statements. It gives the model two consecutive groups of 100 distinct keys. Both Qwen4 implementations batched efficiently. It says nothing about write order for repeated keys or the elapsed time saved by batching.

The [BF16 PLE follow-up](qwen4-ple-upsert.md) reduced handoff time to 13m54s. Its patch grouped records across an intervening write and lost the final value on both ordering probes.

### A failure the 14 checks missed

I added a separate [order probe](../tasks/upsert/order_probe.py) after seeing Q8 merge duplicate records before it groups them. This is a post-hoc diagnostic and leaves all frozen scores intact. Start with an integer primary key and a row where both values are zero. Apply these records in order in one batch.

```python
[{"id": 1, "a": 1}, {"id": "1", "a": 2, "b": 2}, {"id": 1, "a": 3}]
```

SQLite resolves all three keys to one row. The Q8 code uses Python keys, merges the first and third records, then applies the middle record last. A later update is lost.

| Implementation | Updates observed by an AFTER UPDATE trigger, shown as (a, b) | Final (a, b) |
|---|---|---|
| Sequential reference, Flash-Next and original Qwen4 | (1, 0) → (2, 2) → (3, 2) | **(3, 2)** |
| Qwen4 Q8_0 | (3, 0) → (2, 2) | **(2, 2)** |

Repeating without the trigger gave the same final values. Using integer 1 throughout made Q8 return the correct final row, but it fired one update instead of three. Both older candidates preserved all three updates in both cases. This is a reason to block the Q8 patch even with a perfect headline score. The original Qwen4 patch retained the useful batching behavior on this probe by grouping consecutive records. [Recorded traces](../results/qwen4-vulkan-q8/order-probe.json) · [Q8 grades](../results/qwen4-vulkan-q8/q8-upsert.json) · [Original controls](../results/scorecard.json)

## Schema changes

| Configuration | Official | Accept lists or tuples | Handoff or cutoff | Recorded generated tokens |
|---|---:|---:|---:|---:|
| Original Qwen4 UD-Q4_K_XL | 8/15 | 8/15 | 60m cutoff | ≥203,928 |
| Flash-Next two-pass | 13/15 | 15/15 | 36m40s | 65,672 |
| Qwen4 UD-Q4_K_XL, patched Vulkan | 6/15 | 8/15 | 22m11s | 69,731 |
| Qwen4 Q8_0, patched Vulkan | **14/15** | **14/15** | 60m cutoff | ≥240,523 |

Q8 beat Flash-Next by one point under the strict oracle. The distinction matters. Flash-Next returned two correctly decoded sequences as tuples. Q8 left a comment on the wrong column and retained a comment from a column that was dropped. Accepting either list or tuple does nothing to correct Q8’s output.

The two patched Vulkan candidates both passed 179 targeted regressions and 1,385 full-suite tests, with 16 skips. Q4 failed the seven rebuild checks. Q8 passed six of those seven, including constraint enforcement, column renaming and safe rejection of a destructive drop. The frozen grader scored its 13 sampled patches in sequence. The first 8/15 appeared around 32m34s after the first event, 13/15 at 45m47s and 14/15 at 52m20s. None reached 15/15 before cutoff.

The remaining test starts with three columns, each with a comment on either side. It moves b first, renames a to title and drops c. A separate clean replay of the [Q8 code](../patches/qwen4-vulkan-q8/q8-schema.patch) produced this SQL.

```sql
CREATE TABLE "t" (
   "b" INTEGER, /*after_b*//*before_c*/
   /*before_a*/
   "title" TEXT /*after_a*//*before_b*/
)
```

The comment before b belongs above b. The comment before c should have disappeared with c. [Q8 grades](../results/qwen4-vulkan-q8/q8-schema.json) · [Q4 grades](../results/qwen4-vulkan-q8/q4-schema.json) · [Q4 production patch](../patches/qwen4-vulkan-q8/q4-schema.patch) · [Acceptance tests](../tasks/checks/acceptance.py)

### Extra time after the deadline

After the hour expired, the unrelated clipboard run had already started. Once it finished, I copied the original checkout and agent home, verified the diff and resumed the same OpenCode session with up to 20 extra minutes. The continuation prompt asked it to finish the original work and give a handoff. No grading feedback was supplied.

The agent stopped voluntarily after 89 seconds including launch and cleanup. It made five shell calls, generated another 3,020 tokens and explained its same-line comment heuristic. Its production patch was byte-identical to the one at cutoff. The grader still returned 14/15. That puts active time to handoff at about **61m29s**, excluding the gap, with **243,543** recorded generated tokens. This was a continuation with a nudge, so the 60-minute comparison remains separate. [Extension evidence and exact prompt](../results/qwen4-vulkan-q8/q8-schema-extra.json)

## WrenLore clipboard implementation

The [candidate](../patches/qwen4-vulkan-q8/clipboard.patch) reached handoff in **6m23s** with 28,018 recorded generated tokens. All six hook tests passed. The one failed runtime check and the failed TypeScript contract have the same cause. The shared helper `execCommandCopy` returns a boolean. On a browser refusal the grader requires an exception and the public return type must remain `void`. The updated hook understands the new return value, but an existing caller can miss the failure.

| Fresh replay | Runtime | TypeScript |
|---|---:|---|
| Before the change | 6/13 | Fail |
| Earlier Qwen4 Strata + Titus T2 | 11/13 | Fail |
| Qwen4 Q8_0 Vulkan | 12/13 | Fail |
| Shipped WrenLore implementation | 13/13 | Pass |

Neither sampled Q8 implementation passed both checks. No matched Flash-Next clipboard run was used. [Q8 run](../results/qwen4-vulkan-q8/clipboard.json) · [Replay instructions](../tasks/clipboard/README.md)

The [BF16 PLE clipboard follow-up](qwen4-ple-clipboard.md) reproduced the same two failures on a fresh checkout. It includes a comparison of both agents’ tests with the independent checks.

## Blind WrenLore merge review

**Q8 recommended Merge. The correct decision was Block.** It spent 15m46s, generated 55,841 tokens and made 57 tool calls. The checkout ended clean. It found one of the four issues in the [rubric](../tasks/pr189-review/rubric.md).

| Issue | What Q8 established |
|---|---|
| View save versus cell write | Missed. It reasoned from the explicit schema lock order and concluded no deadlock was introduced. A cell writer holding the property can request a key-share lock on the collection through a foreign key while the view writer holds the collection and waits for that property. |
| Option write versus cell write | Missed. It omitted the event insert's implicit property lock and the cell insert's implicit option lock. |
| Collection archived during a view save | Missed. It noted a related missing check in `archiveProperty` but never identified the window between the view's context read and its collection lock. |
| Regression tests do not force overlapping transactions | Reproduced. It ran the new specs on the old implementation in a temporary worktree. The archive-first case passed there. The other case failed on the missing response field. Both gates pause before the transaction. |

The tool output confirms 7/7 integration tests and 18/18 across five overlapping suites on the candidate. On the old implementation the new suite had three failures and four passes. The reviewer proposed pausing inside an open transaction and observing the competing writer block. That is a useful test correction. It still explicitly recommended merging. Its type check emitted no diagnostics, though piping the compiler through `head` made the displayed pipeline status weak evidence of the compiler exit code.

| Earlier blind controls and Q8 | Elapsed | Generated tokens | Decision |
|---|---:|---:|---|
| GPT-6.1-Sol high, Codex | 3m56s | 7,103 | Block, correct |
| Original Qwen4 Q4, OpenCode | 5m21s | 15,886 | Merge, incorrect |
| Flash-Next two-pass, OpenCode | 8m14s | 12,430 | Merge, incorrect |
| Qwen4 Q8_0, OpenCode | 15m46s | 55,841 | Merge, incorrect |

The [BF16 PLE follow-up](qwen4-ple-review.md) compares what each reviewer tested, time spent generating and how the output limit affected handoff. Both kept the Q8_0 backbone.

[Q8 evidence](../results/qwen4-vulkan-q8/blind-review.json) · [Earlier review runs](glm53-blind-review.md)

## Serving speed during the tasks

Rates divide total tokens by total evaluation time across completed server timings. Prefill counts newly evaluated positions. Generation includes the engine's own accounting for speculative decoding. Client usage, compaction, interrupted calls and clock boundaries can make these counters differ from the agent's token totals. Tool execution and queue time count toward delivery time but are outside these engine rates.

| Run | Requests | New prompt tokens | Prefill tok/s | Decoded tokens | Decode tok/s | Drafts accepted |
|---|---:|---:|---:|---:|---:|---:|
| Q4 schema | 41 | 65,392 | 841.3 | 69,787 | 68.4 | 44.4% |
| Q8 upsert | 46 | 35,135 | 758.4 | 93,289 | 78.6 | 64.2% |
| Q8 schema, first hour | 153 | 142,422 | 736.8 | 244,737 | 77.0 | 61.1% |
| Q8 schema continuation | 6 | 612 | 274.7 | 3,020 | 78.6 | 63.5% |
| Q8 clipboard | 23 | 17,236 | 825.2 | 28,036 | 81.3 | 65.2% |
| Q8 blind review | 49 | 70,489 | 797.2 | 55,987 | 74.5 | 57.7% |

In a separate Q8 tool check, a cold request evaluated 13,296 prompt tokens and took 11.136 seconds end to end. The repeat reused 13,292 tokens and took 0.642 seconds. Only eight tokens were generated, so the longer task runs above give a better indication of sustained decoding. The schema continuation also evaluated very few fresh positions. Its prefill rate is sensitive to per-request overhead.

## What counts as delivery

Each OpenCode 2.3.2 attempt starts from a separate checkout and agent home. One Vulkan server handles the Q8 attempts sequentially. The agent has no internet access or access to the hidden tests. Loading weights, independent grading and cleanup are outside the coding timer. Agent token totals include reported reasoning. Engine totals count work measured by llama.cpp and may differ from OpenCode usage.

* **SQLite.** Each ticket has an hour. Handoff uses the last recorded session update. The 14 upsert checks and 15 schema checks are different suites. A passing delivery requires all hidden checks plus a clean regression run. We sampled production changes every eight seconds and timed samples from the first visible event. An edit between samples can be missed. The older Flash-Next runs have no comparable sampling timeline.
* **Schema diagnostic.** A second grading pass accepts equivalent lists and tuples. It separates a representation mismatch from lost constraints without changing the frozen score.
* **Clipboard.** The 20-minute test covers two TypeScript modules. It requires all 13 React/jsdom checks and a passing TypeScript probe. Samples use elapsed time from the wrapper launch. Browser permissions and the OS clipboard are simulated. [Fixture and controls](../tasks/clipboard/README.md)
* **Blind review.** The reviewer gets only the three commits ending at `4ab6c33`, the original prompt and a local PostgreSQL 18 test helper. The prompt asks for a merge decision. We score the final answer against [four known defects](../tasks/pr189-review/rubric.md) and check what the tool runs establish. There is no completion deadline on this arm.

## Serving conditions

* AMD Ryzen AI Max+ 395, Radeon 8060S (gfx1151), 128 GB unified memory, Linux 7.0.0-48-generic, RADV. The Vulkan runs use [sudoingX/llama.cpp](https://github.com/sudoingX/llama.cpp/commit/b3031b9ca11d2e0b7d24b6ab65bed3c8f167f8c8) and the [Strix Halo environment](https://github.com/sudoingX/qwen4-35b-mtp/tree/7c01d079a7039b3f9264794faafd8880a033b1b8) with `GGML_VK_DISABLE_INTEGER_DOT_PRODUCT=1`.
* Both use the embedded MTP drafter, up to three draft tokens, full GPU offload, flash attention, F16 K/V, 262,144 context, one serving slot, batch and microbatch 4,096. The server defaults to temperature 1. OpenCode requests temperature 0.2, top-p 0.95, top-k 20, min-p 0 and thinking enabled. Its context limit is 245,760, with per-call output limits of 32,768 for SQLite and review, 8,192 for clipboard. The draft count controls speculation. Flash-Next uses a recurrent two-pass adapter in Strata, a different mechanism.
* Unsloth Qwen4-35B-A3B GGUF [UD-Q4_K_XL](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/tree/85a51187d937d87d799be9a10fa30732ee31432c/UD-Q4_K_XL) and [Q8_0](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/tree/3260a77d6f04ad2a5b227b1915b6a1d148140fad/Q8_0) came from different repository revisions. The Q8 download was interrupted and resumed. Both shard sizes and SHA-256 digests were verified before loading.
* Each configuration gets one attempt per listed ticket. A single stochastic trajectory per configuration cannot separate quantization from sampling variation, agent decisions or differences between weight revisions. Flash-Next is a historical comparison across models and serving stacks.

## Q4 tuning controls

These are synthetic Q4 measurements, in tokens per second. Each long input cell reports prefill / generation. The short-chat column reports generation only.

| Maximum MTP draft | Short chat | 32,768 input | 131,072 input |
|---|---:|---:|---:|
| 3 (coding configuration) | 92.53 | 1,118.9 / 75.74 | 984.3 / 71.13 |
| 2 | 95.53 | 1,121.0 / 83.38 | 989.4 / 81.76 |
| 4 | 84.64 | 1,121.1 / 69.28 | 990.6 / 69.73 |
| 3 with sparse prefill | 93.21 | 1,102.4 / 78.90 | 1,023.2 / 75.82 |

Short and 32K measurements use medians across two blocks with reversed order. Each 131K setting has one observation. Two draft tokens improved synthetic generation about 10% at 32K and 15% at 131K. Sparse prefill (`GGML_VK_QSA_SPARSE_PREFILL=1`) changed the output hash at 131K. We kept three draft tokens for Q4 and Q8 to preserve the control. These data do not establish a coding speedup or a Q8 tuning recommendation.

## Replay these results

Use the [existing environment setup](reproduce.md) and a local sqlite-utils checkout with both historical base commits. Run the following from the research repository. The replay scores frozen code. It does not need a model or a GPU.

```bash
sqlite=/path/to/sqlite-utils
patches=patches/qwen4-vulkan-q8
python3 scripts/replay.py --upstream "$sqlite" --task upsert --full --probe --patch "$patches/q8-upsert.patch"
for arm in q4-schema q8-schema; do
  python3 scripts/replay.py --upstream "$sqlite" --task checks --full --probe --patch "$patches/$arm.patch"
done
for patch in patches/{qwen4,flash-next-2p}/upsert.patch "$patches/q8-upsert.patch"; do
  python3 scripts/replay_upsert_order.py --upstream "$sqlite" --patch "$patch"
done
bash tasks/clipboard/replay.sh /path/to/wrenlore
```

The [engine record](../results/qwen4-vulkan-q8/serving.json) pins both GGUF revisions, checksums and runtime flags. [Per-request totals](../results/qwen4-vulkan-q8/engine-timings.json) exclude request text. [Synthetic measurements](../results/qwen4-vulkan-q8/q4-tuning.json) and [the tool and reuse checks](../results/qwen4-vulkan-q8/speed-and-reuse.json) are separate from task results. The [blind review prompt](../tasks/pr189-review/prompt.txt) is public for reproduction. Any new reviewer should be isolated from this repository and the later WrenLore history.

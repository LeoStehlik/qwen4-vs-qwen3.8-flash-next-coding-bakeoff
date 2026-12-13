# Qwen4 Q8_0 with Q8 and BF16 PLE on a blind WrenLore review

**The clearest difference was what the reviewer tested.** With Q8 PLE, Qwen4 proposed a test that would force two database transactions to overlap. With BF16 PLE, it built and ran one. Both reviews found the same coverage gap, missed three production defects and voted Merge. The correct decision was Block.

The useful questions for this benchmark are how quickly the reviewer produces evidence, what it tries to disprove and whether its conclusion follows from its tests. The merge vote is one check on that process. One concurrency problem tells us little about general coding ability.

## Performance on the same candidate

| Measure | Q8 PLE · 12 Dec | BF16 PLE · 13 Dec |
|---|---:|---:|
| Time to verdict | 15m46s | 36m17s |
| Generated tokens | 55,841 | 141,756 |
| Model calls | 48 | 67 |
| Tool calls, including retries | 57 | 67 |
| Shell calls | 22 | 38 |
| Prefill, tokens/s | 801.02 | 795.77 |
| Generation, tokens/s | 74.46 | 76.17 |
| Input served from cache | 97.38% | 98.54% |
| Longest response, tokens | 6,126 | 32,768 |
| Responses cut off at the output limit | 0 | 1 |
| Known findings established | 1/4 | 1/4 |

**Why the extra 20m51s?** Generation accounted for 18m31s, or 90% of the difference. Prefill added 18 seconds. The remaining 1m42s includes tool execution, scheduling and other time outside the matched engine calls. BF16 PLE decoded 2.3% faster and generated 2.54 times as much output.

| Where wall time went | Q8 PLE | BF16 PLE |
|---|---:|---:|
| Evaluating new input | 1m27s | 1m45s |
| Generating output | 12m30s | 31m01s |
| Time outside matched engine evaluations | 1m49s | 3m31s |

## What the reviewer established

**Q8 PLE, 9m01s.** The reviewer ran the candidate tests on the old implementation in a temporary checkout. Four passed and three failed. One race test passed without the fix. The other failed because the old error response lacked a field. Both tests paused the first writer before its transaction began. The reviewer recommended pausing inside the transaction.

**BF16 PLE, 18m11s.** In a disposable copy, the reviewer disabled both collection locks while leaving the new transaction reads intact. All six new specs passed. That isolated the missing test coverage more precisely than reverting the entire implementation.

**BF16 PLE, 26m52s to 27m15s.** The reviewer paused a view save after it read the properties inside its transaction, started an archive, then released the save. With locks enabled the archive was rejected. With both locks disabled, both writes committed and the view referenced an archived property. Only the modified copy showed corruption. A one-second wait made this probe sensitive to scheduling. A stronger regression test would verify the database lock wait directly.

**BF16 PLE, 29m00s to 36m17s.** After verifying cleanup, the reviewer used 32,768 tokens in one response without a tool call or verdict. That step spent 6m49s generating and ended at the output limit. OpenCode continued and the next 1,562 tokens delivered the answer. This is a measurable cost after the last experiment. The logs do not establish what the model considered internally.

## Where the reasoning fell short

Both reviews demonstrated why the original tests could miss a race. Neither established that the new locking order was safe. The BF16 reviewer nevertheless reported that there were no cycles. Its experiment covered a property archive competing with a view save. The two deadlocks involve a third operation, a cell write, and implicit foreign-key locks.

For future runs, record time to the first discriminating test, the last experiment that changes the evidence, and the final handoff. Keep the four findings and vote visible. A model can improve the quality of one experiment while leaving the most consequential paths unexplored.

## Controls and interpretation

On 12 and 13 December 2026 both runs used Qwen4-35B-A3B Q8_0 on a 128 GB AMD Strix Halo. PLE refers to the per-layer token embedding tensor. The second configuration supplied a BF16 override for that tensor via `LLAMA_ARG_SHARD`. The backbone remained Q8_0. The [serving configuration](../results/qwen4-vulkan-q8/serving.json) and [override checksum and timings](../results/qwen4-vulkan-q8/ple-review.json) identify the files and build.

Both runs used the same OpenCode 2.3.2 runner, PostgreSQL 18, three visible commits ending at `4ab6c33`, the same [blind prompt](../tasks/pr189-review/prompt.txt) and the [same four findings](../tasks/pr189-review/rubric.md). The reviewer had no access to the eventual fixes. Both candidate checkouts finished clean. The one-pass Vulkan setup used MTP with up to three draft tokens, thinking enabled, temperature 0.2, top-p 0.95 and top-k 20. The output cap was 32,768 per call. There was no overall deadline.

Each configuration ran once with no fixed seed. The second run left Discord available. These observations cannot isolate a causal effect of PLE precision. The [original Q8 report](qwen4-vulkan-q8.md#blind-wrenlore-merge-review) and [earlier controls](glm53-blind-review.md) give the additional context. GPT-5.6-Sol also voted Merge on this candidate.

## Checking the numbers

The [step table](../results/qwen4-vulkan-q8/ple-review.json) contains usage, elapsed times, finish reasons and tool counts. Each OpenCode step matched exactly one engine request in sequence by newly evaluated input and generated token counts. One other request in the Q8 window and two in the BF16 window were excluded from rates. The previous Q8 server table counted all 49 requests in its window, which explains the small difference in throughput here. End-to-end times include the full interval in both cases.

Rates divide total tokens by total evaluation seconds. Cache reuse divides cached tokens by all input tokens across calls, counting shared prefixes each time they appear. These are aggregate traffic measurements. They do not measure unique context length or separate hidden reasoning from other output.

Run this from the repository root to recalculate the performance table.

```python
import json
from pathlib import Path

record = json.loads(Path("results/qwen4-vulkan-q8/ple-review.json").read_text())
for name, run in record["runs"].items():
    rows = [dict(zip(record["step_columns"], row)) for row in run["steps"]]
    def total(field):
        return sum(row[field] for row in rows)

    fresh, cached = total("uncached_input"), total("cached_input")
    output = total("generated")
    prefill, decode = total("prefill_ms") / 1000, total("decode_ms") / 1000
    elapsed = run["run"]["elapsed_s"]
    print(name, len(rows), total("tool_calls"), output, round(elapsed, 2))
    print("prefill, decode, other seconds", *(round(t, 3) for t in
          (prefill, decode, elapsed - prefill - decode)))
    print("tokens/s", round(fresh / prefill, 2), round(output / decode, 2))
    print("cache %", round(100 * cached / (fresh + cached), 2))
    print("max output", max(row["generated"] for row in rows))
    print("limit stops", sum(row["finish_reason"] == "length" for row in rows))
```

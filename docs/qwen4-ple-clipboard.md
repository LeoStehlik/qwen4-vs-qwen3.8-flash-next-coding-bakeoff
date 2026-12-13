# WrenLore clipboard task — Qwen4 Q8_0 with Q8 and BF16 PLE · 13 December 2026

**Both Qwen4 patches scored 12/13 and failed the TypeScript contract.** BF16 PLE produced the first edit 40 seconds earlier and used 4.2% fewer tokens, but handed off 16 seconds later. Neither delivered a fully passing patch within its run.

## What the tests missed

The prompt asked the agent to keep the existing public API. The shared helper `execCommandCopy(text)` had a `void` return type. The fallback needed to signal a browser refusal even to callers that ignore return values. Both agents changed the helper to return a boolean and updated the React hook to inspect it. All six independent hook checks passed.

The BF16 agent called this backward-compatible. Its own refusal test and the independent check show the disagreement. These assertions run with the browser stubbed to refuse the copy.

```js
// BF16 PLE agent's test
assert.equal(execCommandCopy('hello'), false);

// Independent runtime check
assert.throws(() => execCommandCopy('refused'), Error);
```

A caller that ignores the return value can still treat a refused copy as a success. The helper should throw on refusal and remove the temporary textarea in a `finally` block. The separate fire-and-forget editor function can catch that failure. Both candidates cleaned up the textarea correctly.

The independent type probe also checks `const fallback: void = execCommandCopy('sample')`. Both patches produced `Type 'boolean' is not assignable to type 'void'`. The BF16 agent attempted standalone compiler checks, encountered unresolved imports and never demonstrated compatibility with this caller.

## Time to handoff

| Measure | Q8 PLE · 12 Dec | BF16 PLE · 13 Dec |
|---|---:|---:|
| First sampled production edit | 4m00s | 3m20s |
| Both modules edited by | 4m08s | 3m28s |
| Handoff | 6m23s | 6m39s |
| Generated tokens | 28,018 | 26,832 |
| Model calls / tool calls | 22 / 23 | 23 / 26 |
| Prefill, tokens/s | 841.79 | 696.14 |
| Generation, tokens/s | 81.37 | 77.67 |
| Input served from cache | 97.43% | 98.55% |
| Responses at the 8,192-token limit | 2 | 1 |
| Agent tests, including public smoke | 18/18 | 19/19 |
| Independent runtime checks | 12/13 | 12/13 |
| Public TypeScript contract | Fail | Fail |

The two runs spent almost the same time generating, 344.3s and 345.5s. BF16 PLE evaluated fewer fresh input tokens, 9,577 versus 16,537, and spent 13.8s on prefill versus 19.6s. Time outside the matched engine evaluations grew from about 19s to 39s. This includes tool execution and scheduling. There is no evidence here that higher embedding precision improved the delivered fix.

The BF16 run had its final implementation in place by 3m28s. Its last production edit at 6m25s restored a trailing newline. The extra time went into verification and handoff, but the tests encoded the same assumption as the patch. A better check would exercise an unchanged caller that ignores the return value.

## Independent replay

| Source | Runtime checks | TypeScript |
|---|---:|---|
| Original WrenLore snapshot | 6/13 | Fail |
| Earlier Qwen4 Q4 on Strata + Titus, two passes | 11/13 | Fail |
| Qwen4 Q8_0 with Q8 PLE | 12/13 | Fail |
| Qwen4 Q8_0 with BF16 PLE | 12/13 | Fail |
| Shipped WrenLore fix | 13/13 | Pass |

A fresh replay applied each production patch to the original source and reproduced the table. The models’ own suites were rerun separately. The independent grader used React and jsdom with simulated clipboard behaviour. Real browser permission prompts and OS clipboard integration remain untested.

## Controls

Both Vulkan runs kept the Qwen4-35B-A3B Q8_0 backbone. Only the second configuration supplied a BF16 override for the per-layer token embedding tensor. The same OpenCode 2.3.2 runner on Kobe used an isolated checkout of two TypeScript modules from WrenLore `32a905e`, one smoke test and a 20-minute limit. The shipped control was `3f6044b`. Neither agent had the hidden tests or the shipped fix. Tiercel served the model on AMD Strix Halo with llama.cpp Vulkan and MTP. One run per configuration cannot separate sampling variation from the effect of precision.

Handoff uses the last recorded session update. Production edits were sampled every eight seconds. Rates match each OpenCode call to a server request by uncached input and output tokens in order. The earlier server-wide Q8 table includes one extra request. The 45 matched calls here exclude unrelated requests from model rates while retaining all wall time.

## Evidence and reproduction

[Prompt and replay instructions](../tasks/clipboard/README.md) · [Runtime checks](../tasks/clipboard/judge/grade.cjs) · [TypeScript probe](../tasks/clipboard/judge/types.cjs) · [Q8 PLE patch](../patches/qwen4-vulkan-q8/clipboard.patch) · [BF16 PLE patch](../patches/qwen4-vulkan-q8/clipboard-bf16-ple.patch) · [Per-call timings, scores and patch hashes](../results/qwen4-vulkan-q8/clipboard-ple.json) · [Serving configuration](../results/qwen4-vulkan-q8/serving.json) · [Earlier blind review comparison](qwen4-ple-review.md)

To repeat the independent replay, run `tasks/clipboard/replay.sh /path/to/wrenlore` from this repository with the documented dependencies. A successful replay confirms the recorded failures as well as the passing control.

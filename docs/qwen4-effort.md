# Qwen4 at 102 tokens a second, still counting zeroes

**23 December 2026 · OpenCode 2.3.2 · Skeptikal Strata Qwen4 R2 · one Strix Halo**

Qwen4 had found the upsert tests on its ninth tool action. Then it searched 37 other files for `upsert`. One command listed the matches. Another counted them. There were none.

I watched it ask the same two questions **176 times in a row**. Every round required another 438 generated tokens. This was the fastest of our four runs. We stopped it after 16m48s with an empty diff.

We had turned thinking off to find out how much sooner we'd get a patch.

## The same SQLite ticket, four runs

The [ticket](../tasks/upsert/prompt.txt) asks for efficient partial updates. When I omit a field I want its existing value left alone. When I supply a null I want the value cleared. Repeated keys complicate both the implementation and the grading.

| Build and effort | First code edit | First passing sample | Handoff or stop | Generated | Reasoning included | Decode tok/s | Acceptance |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen4 xhigh | 41m19s | 41m28s | 55m44s | 222,291 | 210,606 | 74.06 | 14/14 |
| Qwen4 low | 10m14s | 10m28s | 22m00s | 79,280 | 67,196 | 70.25 | 14/14 |
| Qwen4 off | None | None | Stopped 16m48s | 81,095 | 0 | 101.80 | No patch |
| Glimmer R5 | 7m25s | 8m13s | 13m47s | 25,981 | 12,353 | 52.72 | 14/14 |

A passing sample cleared both the 14 acceptance cases and 157 targeted regressions. We graded snapshots separately. The agent didn't see the held-out results. Handoff includes the work it did afterwards. In the low run the production code stayed the same for the last 11m32s. The agent wrote tests and documentation and checked its patch. Fourteen of 24 new test cases failed on the base version. All 24 passed with its change.

**Low saved 33m44s despite decoding a little more slowly.** The gap in reasoning output was 143,410 tokens. Calls completed by the first passing sample already accounted for 131,092 of those. Low still spent 24,132 reasoning tokens on a single call.

## The same setting went the other way on review

We gave low the [same blind review](../tasks/pr189-review/prompt.txt) as the other three runs. The job was to decide whether to merge a change. The [rubric](../tasks/pr189-review/rubric.md) called for Block. We score that decision separately from the four target findings.

| Build | Review time | Generated | Reasoning included | Decode tok/s | Vote | Targets |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| Qwen4 low | 24m25s | 83,420 | 69,835 | 69.68 | Merge | 0/4 |
| Qwen4 xhigh | 13m59s | 46,287 | 34,526 | 69.70 | Merge | 1/4 |
| Flash-Next R2, two passes | 11m47s | 15,632 | 11,124 | 31.56 | Merge | 1/4 |
| Glimmer R5 | 22m35s | 19,975 | 11,300 | 41.38 | Block | 1/4 |

Low spent **625.44 seconds longer** than xhigh, calculated before rounding the two clocks. It generated twice as many reasoning tokens. The two Qwen decode rates differ by 0.02 tok/s. Low noticed the tests stopped short of establishing the relevant ordering, then predicted both tests would pass on the base. [The control](../results/qwen4-r2/review.json) showed only one did.

A zero on the four targets hides one useful observation. Low noticed a creation default that still referred to an archived option. It also ran the original tests and tried twelve races between a view save and a property archive. Those exercises never introduced the cell writer the rubric was looking for. We left the score at zero.

Glimmer made the only correct decision **in this set**. It missed three targets. [Later repeats](glimmer-r5-r6.md#one-pr-eight-decisions) include a Glimmer R5 vote to merge the same change. One vote is a poor hiring policy for a reviewer.

![Low took less time on the SQLite ticket and more on the blind review](figures/effort.svg)

## Three green patches, three write traces

| Extra probe | xhigh | Low | Glimmer R5 |
| --- | ---: | ---: | ---: |
| SQL writes for 200 records with the same fields | 1 | 1 | 1 |
| Same fields, varying key order | 1 | 1 | 200 |
| Two consecutive runs of 100, different fields | 2 | 200 | 200 |
| Same two runs, explicit batch size 100 | 2 | 101 | 2 |
| Trigger firings for 100 inputs at a 1,078-variable limit | 100 | 100 | 100 |
| Trigger firings after lowering the limit to 1,077 | **101** | 100 | 100 |

The first surprise was low's 101 writes. It batched the first hundred, carried the old column list forward and treated each record in the second group as partial. The second surprise was worse. One fewer SQLite variable forced a retry in the xhigh patch. A previously completed update ran twice. The final row values looked fine.

I'd take the consecutive batching from xhigh, retry only the failing group and count trigger firings in the tests. The original 14/14 stays on all three scorecards. These probes came afterwards. [Original limits](../results/batch-boundaries.json) · [Low results and trigger counts](../results/qwen4-r2-effort/upsert.json) · [Low patch](../patches/qwen4-r2-effort/upsert.patch)

## A cache hit can make a bad loop very efficient

Calls 31 through 206 generated 77,088 tokens in 749.71 seconds of decoding, **102.8 tok/s**. Those calls occupied 893.87 seconds on the wall clock. The same search pair also appeared at step 29. Counting that earlier occurrence gives 177 pairs, with 59,477 of 60,890 proposed draft tokens accepted. Each call generated fresh output. Only 4,094 new input tokens were needed during the consecutive streak.

We tested a warning after the fact. Compare each completed group of tools by name, arguments, status and result. Keep duplicate calls, ignore the order in which parallel tools finish and skip empty groups. Three identical groups in succession would have raised the first warning at step 33, **2m03s** in. The other three upsert runs never tripped it. A legitimate polling job could. I'd have the client ask whether the last action produced new information before paying for another identical step. No such intervention ran during the test.

## What low meant here

The one-pass Qwen4 worker was `d71f9a59`, with Q8_0 weights, BF16 per-layer embeddings, INT8 KV and MTP depth 3. On the [R2 server](https://github.com/LeoStehlik/skeptikal-strata/blob/027fa4393a3d00d089a2e84ecd2ea1702274fc77/terminal/serve/frontend.py#L826-L847), low and xhigh both opened a thinking block. Our 32,768-token reply limit left both a 24,576-token thinking allowance by default. Changing effort changed the instruction. Off closed the block. The test deliberately retained temperature 0.2, top-p 0.95, top-k 20 and zero presence penalty, which differ from the pack's suggested non-thinking sampler. We did not test that alternative.

Each run started from a clean checkout, with a 245,760-token OpenCode context on Qwen4 and no fixed sampling seed. Low and off ran separately with other models resident. The earlier xhigh worker had the machine to itself. A 40-second gap in host sampling during low review left the client and worker counts intact. Auxiliary model calls, loading, warm-up and external grading are outside the token totals. The clock includes tools and tests. The interrupted final stream in off supplied no usage. We can't say whether it would have recovered before the hour limit.

## Recheck it

Run from the repository root with Python 3. The first command reads the saved calls and [anonymous step identities](../results/qwen4-r2-effort/step-shapes.json). Equal integers identify the same action and result within one run. No prompts from private sessions, tool payloads or model reasoning text are included. The optional second command uses the [existing offline grading image](reproduce.md) and a local sqlite-utils clone containing `8c3da23a`. It applies the implementation to fresh copies, runs the frozen grader and checks the SQL traces. It does not rerun inference or grade the review automatically.

```sh
python3 -B scripts/verify_effort.py
python3 -B scripts/verify_effort.py --upstream /path/to/sqlite-utils
```

[Low review counters](../results/qwen4-r2-effort/review.json) · [Off counters](../results/qwen4-r2-effort/off.json) · [Why 49 tok/s beat 73 across both tickets](time-to-handoff.md)

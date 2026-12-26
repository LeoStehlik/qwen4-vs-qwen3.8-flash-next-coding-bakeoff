# How 49 tokens a second beat 73 by more than an hour

**22–26 December 2026 · Skeptikal Techie · AMD Ryzen AI Max+ 395, Radeon 8060S, 128 GB · OpenCode**

I asked Francis, my coding agent, to get Glimmer to 70 tokens a second. Double prefill while you're at it, mate. Keep it just as clever.

Then I asked how fast it actually ran on the last two jobs. Glimmer had managed **49.47 tok/s**, against **73.05** for Qwen4. Both scored 27/29 on the same pair of SQLite tickets. Glimmer handed the work back **1h11m44s earlier**.

![Time to handoff across two SQLite tickets, split into prompt processing, generation and remaining time](figures/handoff.svg)

| Tested worker | Calls | Generated, including reasoning | Decode seconds | Pooled tok/s | Handoff |
| --- | ---: | ---: | ---: | ---: | ---: |
| Glimmer R5, mixed prefill | 118 | 73,288 | 1,481.54 | 49.47 | 38m52s |
| Flash-Next R2, two passes | 91 | 83,680 | 2,441.87 | 34.27 | 50m10s |
| Qwen4 R2, xhigh | 201 | 426,482 | 5,838.29 | 73.05 | 1h50m36s |

The tickets were [partial upserts](../tasks/upsert/prompt.txt) and [schema changes with CHECK constraints](../tasks/checks/prompt.txt). Each ran in a fresh checkout with one hour per ticket. All three builds passed 14/14 and 13/15. Look at [their implementation differences](glimmer-r5-qwen4-r2.md) before calling them equivalent. A 13/15 patch still needs work.

## Ninety-two quick calls and twenty-six expensive ones

OpenCode reported reasoning separately from the other generated tokens. We grouped each **complete call** by whether reasoning accounted for at least half the response. The speed includes everything the worker generated on that call. We didn't put a stopwatch on hidden reasoning.

| Worker | Below half reasoning | Half or more reasoning |
| --- | ---: | ---: |
| Glimmer | 92 calls · 81.09 tok/s | 26 calls · 35.89 tok/s |
| Flash-Next | 57 calls · 37.79 tok/s | 34 calls · 32.87 tok/s |
| Qwen4 | 109 calls · 78.70 tok/s | 92 calls · 72.35 tok/s |

Glimmer's two groups generated nearly the same number of tokens. The lighter calls produced 36,082 in 444.95 seconds. The other 26 produced 37,206 in 1,036.59 seconds. Those 26 calls took **70% of generation time**. Giving each request equal weight would make a three-second call as important as a three-minute call.

For the rate I actually paid for, add the tokens and divide by the sum of decode seconds.

```text
(36,082 + 37,206) / (444.95 + 1,036.59) = 49.47 tokens/s
```

There is a clue in the draft counts. Glimmer accepted 49.81% of proposed tokens on lighter calls and 21.27% on heavier ones. DFlash-2 suggests a continuation and the target model checks it. An early disagreement buys fewer committed tokens for the work of checking a batch. Content, call length and context also differ between these groups. These logs alone can't isolate the effect of reasoning.

## Give the faster model twice the speed

Qwen4 generated **5.82 times** as many tokens. Its 370,777 reasoning tokens alone were more than five times Glimmer's entire output. To see the scale of that gap, keep the exact sequence of calls and every other second on the clock.

| Counterfactual on these two tickets | Handoff |
| --- | ---: |
| Qwen4 at twice its measured decode throughput | 1h01m57s |
| Glimmer at twice its measured prefill throughput | 35m29s |
| Glimmer at 70 tok/s decode | 31m37s |
| Glimmer at 70 tok/s with twice the prefill throughput | 28m14s |

These are arithmetic estimates. We subtract the measured time for the phase being replaced and add its hypothetical duration. Doubling a whole engine, changing the model or altering a decoding policy can change the work itself. The [Qwen4 reasoning experiment](qwen4-effort.md) is a good example. A lighter instruction cut the upsert run from 55m44s to 22m00s and increased review time by more than ten minutes. We have no corresponding low-effort schema run.

## We did try a faster decoder

When we looked at 1,546 first disagreements, the target wanted the assistant's second choice 539 times. We tried letting a second continuation use some of the same verification batch. The trade was an extra chance at a longer accepted run against the cost of checking a losing branch.

| Fixed reasoning workload | Tokens/s | Drafts accepted | Committed tokens per step |
| --- | ---: | ---: | ---: |
| R5 | 53.58 | 29.5% | 4.94 |
| Faster CPU selection and variable draft width | 57.07 | 43.6% | 4.94 |
| Same settings with a second continuation | 60.46 | 35.7% | 5.43 |

The last row accepts a **smaller fraction** of the proposals than the middle one and finishes sooner. Offering a rival increases the denominator. The useful unit is how much correct output we commit for the time spent. The second path alone added 5.94% to reasoning throughput. The full set of changes added 12.84%.

With the same 36,351 generated tokens on 67 recorded agent requests, the full candidate cut decode time from 709.12 to 642.28 seconds. With independent agents solving both SQLite tasks, the handoff saving was **7.3 seconds**. One new patch passed all 14 upsert cases but repeated writes in 52 of 104 extra traces. The old worker reproduced the faulty output when given the same inputs. There was no basis for blaming one decoder branch. [The full investigation](glimmer-r5-r6.md) includes the SQL fix, the repeat runs, the mixed review outcomes and our decision to park R6.

## Which numbers still apply?

This comparison used Glimmer **R5 with mixed prefill**, Qwen4 R2 and corrected Flash-Next R2. [Glimmer R5.2 changed the default](https://github.com/LeoStehlik/skeptikal-strata/tree/f55a28b7fa34eba6270416e3033d5db2b338b1b2/docs/bench-results/2026-12-25-glimmer-r52-gfx1151) after a separate precision test. R5.3 carries the native worker and server changes. Neither inherited these coding scores. R6 never became the default.

We used a single 128 GB Linux Strix Halo machine, one worker at a time for the original comparison, and OpenCode 2.3.2. The timer includes tests and tool use, excludes initial loading and external grading, and counts each ticket independently. Main-call rates exclude auxiliary requests. The residual in the chart is wall time less measured prefill and decode. It includes orchestration and elapsed time outside those measurements. We didn't measure it as pure tool time. Tokenizers differ between models, so the token totals describe what each engine actually processed on these jobs.

My first questions now are when the first passing patch appeared, what the agent did between that point and handoff, and whether the patch still holds up when I watch every write.

[Rebuild the arithmetic](../scripts/verify_effort.py) with `python3 -B scripts/verify_effort.py`. [Glimmer calls](../results/glimmer-r5/) · [Flash-Next calls](../results/flash-next-r2/) · [Qwen4 calls](../results/qwen4-r2/) · [Fixed decoder trials](../results/glimmer-r6/decoder/) · [Blind review evidence](glimmer-r5-qwen4-r2.md#would-you-merge-the-wrenlore-change)

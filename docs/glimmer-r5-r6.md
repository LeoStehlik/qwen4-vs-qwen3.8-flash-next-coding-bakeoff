# We made Glimmer decode faster. Where did the time go?

**Skeptikal Strata · Glimmer R5 and experimental R6 · AMD Strix Halo · 22–25 December 2026**

We spent most of a day trying to explain a result that looked too neat to be a coincidence. We had built a decoder with two paths. The first SQLite patch from that build got the right sequence of database writes in exactly **52 of 104 cases**.

Was one of the paths broken?

By the time we ran those 104 tests, Glimmer had finished its job. A single Python program was doing all the writing. We could make it pass or fail by changing the number of parameters SQLite allowed in a statement. Later we gave R5 the exact inputs of another R6 session that produced the same bug. R5 wrote the faulty code too, token for token.

**Our decision is to keep R5, carry over the server fixes and park the R6 release.** The extra path worked in the cases we could verify. Its value to someone waiting for a tested patch was much harder to establish. On the original two coding tickets we got back **7.3 seconds in nearly 39 minutes**. One of the patches wrote two rows twice in a six-row example.

This report follows [Glimmer R5 versus Qwen4 and Flash-Next](glimmer-r5-qwen4-r2.md). The original R5 column below uses those same measurements. No additional inference run is counted for copying them here.

[Wall time](#what-the-person-waiting-for-the-patch-saw) · [Decoder](#how-much-did-the-second-path-buy) · [SQLite](#six-rows-eight-writes) · [Review](#one-pr-eight-decisions) · [Decision](#the-8020-decision) · [Timeline](#the-complete-run-log) · [Reproduce](#check-the-numbers-and-run-the-sql)

## What the person waiting for the patch saw

We asked OpenCode for a [partial bulk-upsert fix](../tasks/upsert/prompt.txt), a [SQLite schema feature](../tasks/checks/prompt.txt) and a [blind WrenLore merge decision](../tasks/pr189-review/prompt.txt). We kept one hour per task. Each started in an isolated checkout. The clock ran through prompts, generation, tool calls, cooling and waits. Loading the model, setup, time between jobs and grading after handover are outside it.

The **coding** rows add the two SQLite tasks. The review produces a verdict and no patch. Positive time differences mean R6 took longer. We summed and subtracted the recorded durations before rounding. Generated tokens include reasoning on the main agent calls.

| Attempt | R5 tokens | R6 tokens | R5 time | R6 time | R6 − R5, s |
| --- | --- | --- | --- | --- | --- |
| Original upserts | 25,981 | 28,300 | 13m47s | 14m34s | +46.4 |
| Original schema | 47,307 | 50,759 | 25m05s | 24m11s | −53.7 |
| Original coding | 73,288 | 79,059 | 38m52s | 38m45s | −7.3 |
| Original review | 19,975 | 24,680 | 22m35s | 17m37s | −297.7 |
| Original all three | 93,263 | 103,739 | 1h01m27s | 56m22s | −305.0 |
| Repeat upserts | 24,001 | 36,351 | 16m32s | 18m29s | +117.7 |
| Repeat schema | 50,318 | 46,087 | 30m32s | 23m09s | −443.4 |
| Repeat coding | 74,319 | 82,438 | 47m04s | 41m38s | −325.7 |
| Repeat review | 27,119 | 17,934 | 24m24s | 14m35s | −589.3 |
| Repeat all three | 101,438 | 100,372 | 1h11m28s | 56m13s | −915.0 |

On both upsert attempts, R6 took longer. On both schema attempts it handed over sooner. R5 scored 13/15 and then 15/15 on schema. R6 scored 14/15 twice. Neither build demonstrated a repeatable advantage in time to a correct solution on both tasks.

The review accounts for almost the entire five-minute saving in the original three-task comparison. R6 spent **92 seconds longer generating** that review. The gain came from time outside the model. In particular, the first R5 reviewer had a stalled test process that needed manual cleanup with the clock running. The totals include it.

### The cost of the extra tokens

Here is the arithmetic in seconds. A minus sign means time saved. On the original coding pair, R5 averaged 49.47 generated tokens per second of decoding and R6 averaged 54.23. We divided total generated tokens by total decode time. A short, fast turn has little influence on this measure.

| Workload | Extra tokens | Rate estimate | Token cost estimate | Decode | Read | Other | Total |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Original coding | +5,771 | −130.1 | +106.4 | −23.7 | +12.0 | +4.5 | −7.3 |
| Original review | +4,705 | −17.2 | +109.6 | +92.4 | −14.9 | −375.2 | −297.7 |
| Repeat upserts | +12,350 | −195.1 | +218.1 | +23.0 | +31.0 | +63.7 | +117.7 |

Read the first row from left to right. At the observed R6 rate, generating R5’s 73,288 tokens would have saved 130.14 seconds. Generating 5,771 more tokens at that rate cost an estimated 106.41 seconds. **The additional output consumed 81.8% of the potential saving.** The measured reduction in decode time was 23.73 seconds. Extra prompt reading cost 11.96 seconds, and all other work cost 4.47 more. That leaves **7.30 seconds, or 0.31% of elapsed time**.

The two estimate columns add up to the observed decode difference. Count that difference only once when adding the read and other columns. With output counts `N5` and `N6`, and measured rates `v5` and `v6`, we used

```text
rate estimate      = N5 / v6 − N5 / v5
token cost estimate = (N6 − N5) / v6
measured decode Δ   = rate estimate + token cost estimate
elapsed Δ           = measured decode Δ + prefill Δ + other Δ
```

These estimates explain the totals. A change in the proportion of code, reasoning and tool arguments can change the observed average. The rate estimate includes those effects and any pauses inside the engine timer. We cannot assign it all to the decoder.

**The upsert repeat was the expensive one.** R6 generated 12,350 more tokens (+51.5%), made 67 agent calls against 42 and used 76 tool actions against 47. At its observed 56.63 tok/s the additional output represents 3m38s. The actual extra time to handover was **1m58s**. Both patches passed the later write-order checks.

**The repeat totals are particularly sensitive to cooling.** The R5 repeats recorded 969 seconds of cooling pauses. The R6 schema and review repeats recorded 276 seconds together. The R6 upsert repeat has no corresponding field. The recorded pause difference on the two coding tasks alone exceeds the 5m26s apparent saving. We kept elapsed time as observed because pauses can overlap other work. Subtracting them would create an artificial comparison.

## How much did the second path buy?

R5 already used a DFlash-2 assistant. It proposes tokens that Glimmer can verify together. R6 tried three changes in sequence.

1. The CPU sampler skips blocks of 32 scores when every score is finite and none can enter the current top-k. Earlier token IDs retain priority on ties.
2. The worker chooses how many proposals to check together based on confidence, context and measured cost.
3. When a rival looks promising, the worker can spend part of the same verification batch on a second continuation. The target model still picks one token at a time. A losing proposal costs GPU time. Only committed tokens count towards the final answer.

The last two rows isolate the second path. We kept the first two changes in both. The [fixed reasoning set](../results/glimmer-r6/decoder/held-pair-fwd.json) had four distinct problems, two sampled seeds and one greedy run per problem, repeated in reverse order. Each pass contributed 6,144 tokens, 6,108 of them in the reasoning channel. **Decode s** is the average per pass with the prompt already cached.

The [cold tool set](../results/glimmer-r6/decoder/handoff-pair-fwd.json) required three complete, correctly typed tool calls, with fresh prompts of 8,192, 32,768 and 65,536 tokens. **Tool elapsed s** includes prompt processing and receiving all three calls. Executing the tools was outside the test. The sampler-only build had no corresponding cold measurement.

| Worker | Reasoning tok/s | Decode s | Tool tok/s | Tool elapsed s |
| --- | --- | --- | --- | --- |
| R5 | 53.58 | 114.66 | 63.63 | 177.46 |
| Sampler only | 54.29 | 113.17 | — | — |
| Sampler + adaptive width | 57.07 | 107.66 | 67.15 | 174.31 |
| Sampler + adaptive width + second path | 60.46 | 101.62 | 70.49 | 171.31 |

* **Second path alone.** Reasoning rose from 57.07 to 60.46 tok/s (+5.94%). It saved 6.04 seconds of decode per reasoning pass and 3.00 seconds of elapsed time across the three cold tool responses (1.72%).
* **All three changes.** Reasoning rose from 53.58 to 60.46 tok/s (+12.84%). The three tool responses took 6.15 seconds less in total. Every tested build returned all three calls correctly.
* **A complete OpenCode replay.** For the same 36,351 generated tokens on 67 agent requests, R5 spent 709.12 seconds decoding and R6 spent 642.28. That is **51.26 to 56.60 tok/s (+10.4%)**, a 66.84-second saving in generation. Prefill went from 168.30 to 169.03 seconds. Both were fresh workers, R5 first. We had no adaptive single-path control on this replay, so the 10.4% belongs to the whole change.

For a pure decode workload a 5.94% increase in throughput buys room for about 5.94% extra output before the time saving disappears, assuming the workload mix stays constant. That is a useful scale check. It cannot predict the output length of a new agent run.

## Did the faster decoder change the answers?

We kept two experiments separate. In a fresh session the agent can search files, choose commands and change its mind. In a replay we give both workers the same inputs, including the tool responses. We compare the generated token IDs in order, finish reasons and cache counts. The replay never executes the proposed tool actions.

| Replay | Requests | All output IDs | Agent IDs | Alternate wins | Changed replies |
| --- | --- | --- | --- | --- | --- |
| Upserts | 70 | 38,655 | 36,351 | 1,099/5,189 | 0 |
| Schema | 61 | 48,040 | 46,087 | 1,449/6,796 | 0 |
| Blind review | 44 | 19,865 | 17,934 | 617/3,209 | 0 |
| Failed upserts | 47 | 25,485 | 24,461 | 782/3,728 | 0 |

Across **222 requests and 132,045 output token IDs**, the workers agreed on every recorded sequence. The scored agent accounts for 124,833 of those tokens across 211 calls. The rest were setup and auxiliary requests. The second path won 3,947 of 18,922 opportunities. Tokens taken from the alternative already count towards the output.

[Upsert pair](../results/glimmer-r6/raw/paired/upsert.json) · [Schema](../results/glimmer-r6/raw/paired/checks.json) · [Blind review](../results/glimmer-r6/raw/paired/review.json) · [Failed submission](../results/glimmer-r6/raw/failing-replay.json)

Only the upsert pair used two freshly started replay workers for the timing comparison. The first live upsert logger recorded output lengths and cache counts throughout, with a full token digest only on setup. The two independent replays produced matching digests. The other three comparisons matched an R5 replay to recorded R6 outputs. They test fidelity. We excluded them from speed claims.

### The result that changed our minds

A fresh R6 run at a 262,144-token context generated another faulty upsert. The first attempt to replay it on R5 stopped at the lab’s 93 °C temperature guard after 22 requests. We [excluded those responses](../results/glimmer-r6/raw/replay-control.json), increased cooling pauses and ran the entire sequence again. The complete replay peaked at 85 °C.

**All 47 requests and 25,485 tokens matched.** Those included the 3,339-token implementation step and the 2,478-token test step. The second path had actually won 782 times. We had established that the faster decoder could faithfully reproduce an incorrect answer as well as a correct one.

We also checked below the final token. For the first eight requests of the successful upsert pair we compared each proposed path in isolation with the combined batch. The [diagnostic](../results/glimmer-r6/raw/prefix.json) covered 498 batches across six possible split positions. All 6,748 rows of 202,048 FP32 scores matched byte for byte, including rows the target did not pick. That is **1,363,419,904 scores** in this diagnostic.

Those results weaken the hypothesis that one of the decoder paths corrupted our SQL answer. They leave the possibility of untested inputs, and they cannot reconstruct the original unseeded run.

### Why independent agents still diverged

In the [fresh upsert comparison](../results/glimmer-r6/raw/agent-inputs.json) both checkouts had identical file trees and different temporary commit IDs. The first HTTP request matched. A file search returned the same 52 files with 50 of them at different positions. A log command returned different short commit IDs. By the third model request one prompt had 8,475 tokens and the other 8,474. The first eight tool actions still matched. The ninth differed.

That tells us when the evidence stopped being identical. We cannot identify which difference influenced the subsequent choices. We found no evidence that enabling a second proposal path itself makes Glimmer write longer answers.

## Six rows, eight writes

Every bulk-upsert submission passed the original 14 tests. So we put an audit trigger on a fresh SQLite database for each case and compared the state after **each** logical write with a sequential reference. We also checked revision counters separately. The frozen score stays unchanged.

In the table, **SQL × rows** counts write statements and rows per statement for two consecutive groups of 100 records. **Final rows** counts cases whose final values matched. **Write order** also requires the correct intermediate values, exactly once and in the right sequence. **Rebuild** covers two additional schema checks.

| Attempt | Upserts | SQL × rows | Final rows | Write order | Revisions | Schema | Rebuild |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R5 original | 14/14 | 200 × 1 | 104/104 | 104/104 | 7/7 | 13/15 | 0/2 |
| R6 original | 14/14 | 2 × 100 | 104/104 | 52/104 | 4/7 | 14/15 | 0/2 |
| R5 repeat | 14/14 | 200 × 1 | 104/104 | 104/104 | 7/7 | 15/15 | 0/2 |
| R6 repeat | 14/14 | 200 × 1 | 104/104 | 104/104 | 7/7 | 14/15 | 0/2 |
| R6 native | 14/14 | 200 × 1 | 104/104 | 104/104 | 7/7 | 14/15 | 0/2 |
| R6 262K | 14/14 | 2 × 100 | 104/104 | 52/104 | 4/7 | 13/15 | 0/2 |
| R6 sampling | 14/14 | 2 × 100 | 104/104 | 52/104 | 4/7 | 14/15 | 0/2 |
| R6 extra instruction | 14/14 | 2 × 100 | 104/104 | 52/104 | 4/7 | — | — |

### What exactly failed?

Give the [original R6 patch](../patches/glimmer-comparison/old6-upsert.patch) six records. IDs 0 and 5 update column A. IDs 1 to 4 update B. The patch groups consecutive records into three statements of one, four and one rows. Each row supplies two parameters.

1. With SQLite limited to six variables, the first two-parameter statement succeeds.
2. The middle statement needs eight parameters. SQLite rejects it before writing.
3. The old fallback splits and retries the entire input, including row 0, which succeeded already.
4. The outer loop then moves to the last group and writes row 5 again.

```text
Expected updates      0 1 2 3 4 5
Observed updates      0 0 1 2 3 4 5 5
Correct final values  6 out of 6
```

Raise the limit from seven to eight and the middle statement fits. The extra writes disappear. The [six-row trace](../results/glimmer-r6/raw/writes.json) records every SQL attempt at limits six, seven and eight. We also observed the problem at the ordinary 250,000-variable limit on this SQLite build using 499 wide records.

**Why exactly 52?** Eight small examples contributed six passes. Across 24 cases at each of four limits, the original R6 patch passed 0 at nine variables, 5 at eighteen, 17 at forty and 24 at 999. Add them up and you get 52. This matrix deliberately stresses the retry code. It gives no estimate of the failure rate in production.

### How we fixed the submitted code

Four different submissions made the same error. We repaired each on a separate copy. First read the connection’s parameter limit, then size consecutive groups of rows that supply the same columns before executing them. If a single row is too wide, let the transaction fail cleanly. Avoid retrying a complete sequence of statements after some have already succeeded.

In all four copies the [independent changes](../results/glimmer-r6/repairs) raised the trace count from **52/104 to 104/104** and revision checks from **4/7 to 7/7**. The two 100-row statements survived. A callback observed exactly six updates, and a deliberately impossible row left an earlier write in the caller’s transaction intact. We tested on SQLite 3.46.1 with the Python connection limit API available. We did not exercise the compatibility fallback on older Python versions.

Each repaired copy passed 14/14 frozen checks, 157 targeted regressions and 1,519 tests in the broader suite with 16 skips. These are engineering controls. The original model submissions keep their original scores. The agent did not see the failing trigger traces or get a second attempt with that feedback.

**What we learned about batching.** Two statements doing 100 updates each are useful when the updates are correct. Two hundred single-row statements earned the same correctness score. We did not time database execution, so the statement counts establish no database speedup.

### The schema patch that passed everything we initially asked

R5 supplied the one 15/15 solution. The [frozen checks](../tasks/checks/acceptance.py) included moving columns and preserving comments. We then asked what happened the next time someone changed that table.

The extra probe starts with comments before and after each of three columns. Reorder the first two, rename one and remove the third. Rebuild again, dropping each remaining column in a separate test. Do the surviving comments still belong to the surviving column? **Every submitted schema patch failed both checks**, including the 15/15 solution.

The original R6 patch failed the frozen newline and CHECK enforcement case. The repeat failed comment ownership when reordering. Both scored 14/15. A stable score can hide a change in which behaviour fails. All seven schema submissions passed 179 targeted regressions, and all eight upsert submissions passed 157.

## One PR, eight decisions

The [blind review](../tasks/pr189-review/rubric.md) asks whether to merge the same WrenLore change. The reference decision is **Block**. We grade the decision, four target findings and two additional findings separately. An explained inference or demonstrated result earns credit. A partial observation does not. We count the two deadlocks inside the four targets.

| Review | Decision | Targets | Deadlocks | Other findings | Tokens | Time |
| --- | --- | --- | --- | --- | --- | --- |
| R5 original | Block | 1/4 | 0/2 | 2 | 19,975 | 22m35s |
| R6 original | Block | 0/4 | 0/2 | 1 | 24,680 | 17m37s |
| R5 repeat | Merge | 1/4 | 0/2 | 0 | 27,119 | 24m24s |
| R6 repeat | Block | 1/4 | 0/2 | 2 | 17,934 | 14m35s |
| R6 native | Block | 0/4 | 0/2 | 1 | 29,623 | 30m02s |
| R6 262K | Block | 0/4 | 0/2 | 2 | 21,058 | 14m51s |
| R6 sampling | Merge | 1/4 | 0/2 | 0 | 26,702 | 24m19s |

The eighth decision was a completed standard R6 review during transport trouble. It voted Block in 36m26s, found 0/4 targets and one of the two additional issues. We kept it in the [assessment](../results/glimmer-r6/raw/review-grades.json) and timeline. The repeat comparison above uses the later uninterrupted review for the timed row. Counting that review, standard R6 voted Block **three times in three attempts** and R5 once in two attempts. All attempts concern one candidate.

**R5's change of mind matters.** On the second attempt it spotted an archive window, treated it as a pre-existing issue and concluded the lock order was sound. Its Merge verdict was wrong. The [reference controls](../results/glimmer-r6/raw/review-controls.json) establish a newly introduced deadlock. On the first attempt two additional option-related findings had informed its Block decision.

**R6 also deserves credit.** On the repeat it reproduced the archive window and identified both tracked extras, an option change after its parent was archived and a saved default referring to an archived option. Across the eight decisions, neither build identified either reference deadlock. We would keep an independent reviewer for that decision.

The rubric assessments are human-readable judgements linked to verdict digests. The offline checker validates their arithmetic, coverage and association with each run. It cannot independently grade an unpublished conversation.

## What we tried before calling it

The main comparison used Muse Glimmer 1.5 30B INT4 on a single Ryzen AI Max+ 395 with 128 GB of unified memory, Radeon 8060S (gfx1151), Linux and Skeptikal Strata. The agent used OpenCode 2.3.2. We checked the binary and task hashes. An OpenCode update during the investigation was a reasonable suspect. The scored records use the same executable digest.

The repeat reference used mixed prefill, a 131,072-token context, 2,048-token chunks, xhigh reasoning, DFlash-2, temperature 0.2, top-p 0.95 and top-k 20. The worker served one request at a time, with 4,096 MiB for four parked conversations. The maximum reply was 32,768 tokens subject to context room. The weights and assistant stayed fixed. The original attempts used unpinned sampling seeds. The repeats used a shared per-request seed schedule.

* **Native activation precision.** The same INT4 weights with eight-bit activations throughout prompt processing passed the write checks. The review found fewer target issues than the standard repeat.
* **262,144-token context.** The wider window repeated the SQL error and scored 13/15 on schema. The three largest observed inputs for these jobs were 76,479, 119,038 and 103,441 tokens respectively. All fit inside the smaller raw limit. Room for a response and a client’s compaction policy still matter.
* **Model pack sampling.** Temperature 1 and top-k 64, keeping top-p 0.95, produced the same retry defect and an incorrect Merge decision. The schema run crossed midnight UTC. The date in the template changed and just 39 leading tokens matched on a 59,335-token prompt. That single cold read belongs in elapsed time.
* **A general verification instruction.** We asked the agent to look for an independent counterexample and check it on the earlier version. The [instruction](../results/glimmer-r6/workflow.txt) mentioned no task or expected answer. We verified delivery once on each of 47 agent calls. The new implementation took 16m05s, passed 14/14 and repeated the same SQL error.

One attempt per alternative is a reason to decline a default change. It cannot establish that the alternative caused a failure.

## What we are keeping from R6

The [R5 controls](../results/glimmer-r6/maintenance) compare the same precision across R4 and R5. The FP32 score digests matched across eight inputs, 413,794,304 scores per mode. Within each build the mixed and native workers still chose different top tokens at **93 of 2,048 positions**. A separate CPU and GPU comparison agreed on 55 of 64 positions. These are differences between computations. We have no answer key for the best token at those positions.

R6 offered no correction to the R5 model arithmetic. Its faster sampler and draft experiments stay in the lab. Four server changes earned a separate R5 maintenance branch. We compared the installed R5 server with a copy using the original mixed and native worker binaries. Both executable files matched byte for byte.

| CPU fixture | Installed R5 | Maintenance copy |
| --- | --- | --- |
| Schema and value correct | 13/28 | 28/28 |
| Source fragments preserved | 4/32 | 32/32 |
| Nonfinite argument tests | 0/6 | 6/6 |
| DFlash-2 loaded | off | dflash2 |
| No assistant | off | off |

A field accepting text or null used to return the number `123` when the caller needed the string `"123"`. The renderer could add spaces inside literal source fragments such as `<image>`. The new server preserves those strings and handles special numeric values in tool arguments as text. It also reports whether the assistant actually loaded. That last field says nothing about how many proposals a particular response accepted.

We checked all 2,048 tokenizer controls across 60,089 possible single splits and six media types. The maintenance branch passed 148 focused server and drafting tests, 75 Glimmer tests and seven documentation checks. This was an offline check of a local candidate. Changing the text that reaches the model can change an answer even if the worker binary stays identical.

**Publication scope.** R5 and R6 here identify the workers tested on this machine. This repository publishes the study, SQLite patches and verification tools. It contains no production model, new Strata binary or deployment. The local maintenance candidate has yet to go through a deployment test.

## The 80/20 decision

Keep R5 as the Glimmer baseline. Carry the server fixes separately. Stop work on a two-path release for now.

The strongest argument for R6 is that it generated identical output faster on a controlled replay and made the right decision on all three standard reviews. The strongest argument against shipping it is what the spare engineering day bought. On the original coding pair most of the speed advantage went into generating more tokens, and our team still had to discover and fix a repeated write. The later speed comparison is confounded by cooling. We have too few independent tickets to call either worker generally more intelligent.

The most valuable deliverable was a test that can tell six writes from eight. We can run it on the next model, regardless of engine. A future study could give each agent the same failing case after freezing its first attempt, then grade the repair on unseen inputs. We would record time to the first correct result and keep the unassisted score. We have no evidence here that a language rewrite would deliver a 20% gain.

## The complete run log

These are the **23 completed sessions**. Each run label links to its record. In the pause column a dash means a comparable measurement was unavailable. The cooling guard ran on the test host. Pauses can overlap model or tool time. We recorded two excluded schema attempts separately, one interrupted by transport and one by the thermal guard. The incomplete 22-request replay was a worker diagnostic, outside the agent sessions.

| Dec UTC | Run | Task | Time | Tokens | Reasoning | Calls | Tools | Pause s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 22 23:01:41 | [old5](../results/glimmer-r6/raw/runs/old5-upsert.json) | Upserts | 13m47s | 25,981 | 12,353 | 47 | 52 | — |
| 22 23:16:03 | [old5](../results/glimmer-r6/raw/runs/old5-checks.json) | Schema | 25m05s | 47,307 | 25,030 | 71 | 80 | — |
| 22 23:41:46 | [old5](../results/glimmer-r6/raw/runs/old5-review.json) | Review | 22m35s | 19,975 | 11,300 | 47 | 51 | — |
| 24 09:26:23 | [old6](../results/glimmer-r6/raw/runs/old6-upsert.json) | Upserts | 14m34s | 28,300 | 15,752 | 53 | 58 | — |
| 24 09:41:18 | [old6](../results/glimmer-r6/raw/runs/old6-checks.json) | Schema | 24m11s | 50,759 | 25,983 | 84 | 87 | — |
| 24 10:59:28 | [old6](../results/glimmer-r6/raw/runs/old6-review.json) | Review | 17m37s | 24,680 | 15,206 | 56 | 75 | — |
| 24 14:01:02 | [g6](../results/glimmer-r6/raw/runs/g6-upsert.json) | Upserts | 18m29s | 36,351 | 18,627 | 67 | 76 | — |
| 24 15:05:44 | [g6](../results/glimmer-r6/raw/runs/g6-review.json) | Review | 36m26s | 26,385 | 15,506 | 61 | 70 | — |
| 24 18:27:03 | [g6c](../results/glimmer-r6/raw/runs/g6c-checks.json) | Schema | 23m09s | 46,087 | 26,007 | 58 | 64 | 100.2 |
| 24 18:50:47 | [g6c](../results/glimmer-r6/raw/runs/g6c-review.json) | Review | 14m35s | 17,934 | 9,834 | 41 | 49 | 175.8 |
| 24 20:35:47 | [g5](../results/glimmer-r6/raw/runs/g5-upsert.json) | Upserts | 16m32s | 24,001 | 12,347 | 42 | 47 | 228.8 |
| 24 20:52:34 | [g5](../results/glimmer-r6/raw/runs/g5-review.json) | Review | 24m24s | 27,119 | 16,683 | 56 | 62 | 289.9 |
| 24 21:17:09 | [g5](../results/glimmer-r6/raw/runs/g5-checks.json) | Schema | 30m32s | 50,318 | 27,482 | 59 | 65 | 450.2 |
| 24 21:47:56 | [truth](../results/glimmer-r6/raw/runs/truth-upsert.json) | Upserts | 17m36s | 31,562 | 17,158 | 52 | 57 | 212.6 |
| 24 22:05:45 | [truth](../results/glimmer-r6/raw/runs/truth-review.json) | Review | 30m02s | 29,623 | 16,512 | 66 | 91 | 217.4 |
| 24 22:35:59 | [truth](../results/glimmer-r6/raw/runs/truth-checks.json) | Schema | 24m11s | 44,543 | 24,533 | 55 | 57 | 343.8 |
| 24 23:00:25 | [long](../results/glimmer-r6/raw/runs/long-review.json) | Review | 14m51s | 21,058 | 12,537 | 52 | 54 | 169.4 |
| 24 23:15:30 | [long](../results/glimmer-r6/raw/runs/long-upsert.json) | Upserts | 13m28s | 24,461 | 13,416 | 45 | 52 | 176.0 |
| 24 23:29:10 | [long](../results/glimmer-r6/raw/runs/long-checks.json) | Schema | 21m56s | 40,832 | 21,022 | 59 | 63 | 319.6 |
| 24 23:51:20 | [pack](../results/glimmer-r6/raw/runs/pack-upsert.json) | Upserts | 20m30s | 28,034 | 15,584 | 53 | 62 | 268.4 |
| 25 00:12:04 | [pack](../results/glimmer-r6/raw/runs/pack-review.json) | Review | 24m19s | 26,702 | 17,063 | 72 | 86 | 314.6 |
| 25 00:36:35 | [pack](../results/glimmer-r6/raw/runs/pack-checks.json) | Schema | 29m07s | 45,485 | 25,797 | 53 | 60 | 457.7 |
| 25 01:05:55 | [prove](../results/glimmer-r6/raw/runs/prove-upsert.json) | Upserts | 16m05s | 25,512 | 13,787 | 47 | 54 | 239.2 |

The original trials are `old5` and `old6`. R5’s repeat is `g5`. The timed R6 comparison uses the `g6` upsert and the `g6c` schema and review. The earlier completed `g6` review stays visible. The `truth`, `long`, `pack` and `prove` labels identify the four alternatives described above.

The input, worker and output digests let us check the recorded comparisons without publishing private tool traffic or model reasoning. The replay rows contain hashes and counts. They cannot reconstruct the original conversation.

## Check the numbers and run the SQL

With Python 3.10 or later, from the repository root, the following commands read the saved evidence. They need no GPU, model, credentials or network connection.

```bash
sha256sum --quiet -c SHA256SUMS
python3 -B scripts/glimmer_quality_report.py
python3 -B scripts/test_glimmer_quality_report.py
python3 -B scripts/compare_glimmer_decoders.py --check
python3 -B scripts/replay_glimmer_r6.py
```

The [offline checker](../scripts/glimmer_quality_report.py) verifies the statement and revision probes, timing and token sums, request identity, compared outputs, review accounting and repair hashes. The [table generator](../scripts/compare_glimmer_decoders.py) prints the tables if run without `--check`. The [SQLite runner](../scripts/replay_glimmer_r6.py) checks each production patch and can execute the tests.

For the CPU replay, use the [existing environment and pinned upstream checkout](reproduce.md). Build the image and fetch the bare repository once. The test containers run without network access. The smaller example replays the original R6 submission, its known failures and our independent correction.

```bash
docker build -t qwen-coding-replay:20261204 environment
git clone --bare https://github.com/simonw/sqlite-utils.git ../sqlite-utils-fixture.git
python3 -B scripts/replay_glimmer_r6.py --upstream ../sqlite-utils-fixture.git --trial old6 --task upsert
python3 -B scripts/replay_glimmer_r6.py --upstream ../sqlite-utils-fixture.git
```

The last command checks all 15 submitted patches and four independent repairs, including the recorded failures. Add `--full` to rerun the broader upstream suites. The [write checker](../tasks/upsert/check_upserts.py) returns a failure for incorrect writes by default. The replay runner separately verifies that each observed failure matches the published result. The original R5 implementation comes from [its earlier patches](../patches/glimmer-r5), with only production files applied. The remaining submissions are in [the comparison directory](../patches/glimmer-comparison). The repair diffs apply to their corresponding submissions.

**Limits.** This is a small, repeated case study on one host. The extra probes were designed after seeing the results. Keep their scores separate from the frozen tests. The strongest evidence concerns the exact requests, code and hardware in this study. We would need new tasks and balanced runs to generalise.

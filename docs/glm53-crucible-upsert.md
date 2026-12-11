# GLM-5.3-Flash on the SQLite bulk-upsert ticket

On 11 December 2026, GLM-5.3-Flash on Crucible reached the one-hour cutoff with an empty patch. OpenCode completed 28 tool calls. Its three writes created temporary reproduction scripts, and it made no edit to the checkout. The starting revision already passed one of the 14 acceptance cases. **The score was 1/14.** After **this first run**, Tiercel temporarily returned to Qwen4 on Talus + Titus. The later investigation and two additional SQLite runs are documented in the [follow-up report](glm53-cache-and-coding.md). [Run evidence](../results/glm53-crucible/upsert.json)

## Same ticket, same deadline

| Model and engine | Acceptance | Coding time | Generated tokens¹ | SQL statements × rows per statement | Correct rows in probe |
|---|---:|---:|---:|---|---:|
| GLM-5.3-Flash, Crucible 0.44.3 | 1/14 | 60m00s cutoff | ≥18,356 | 1 × 200 (unmodified baseline) | 0/200 |
| Qwen3.8 Flash-Next, Strata two-pass | 14/14 | 10m39s | 16,822 | 200 × 1 | 200/200 |
| Qwen4, Talus + Titus two-pass, first native run | 14/14 | 21m54s | 39,266 | 200 × 1 | 200/200 |
| Qwen4, Talus + Titus two-pass, native repeat | 14/14 | 22m08s | 40,786 | 2 × 100 | 200/200 |

¹ OpenCode usage includes reasoning. The final GLM request was interrupted before it returned usage. Weight loading, tool smoke testing and grading were outside the scored clock. [Qwen scorecard](../results/scorecard.json) · [Native Talus repeat](talus-native-repeat.md)

The held-out grader found 13 failures, including omitted columns being overwritten during partial upserts. The unchanged checkout passed 157/157 targeted regressions and 1,519 existing tests, with 16 skipped. The official batch probe stopped on a wrong stored value. A separate trace on that checkout counted one write affecting 200 rows and checked all 200 results. Every row had an incorrect value. The known-good upstream implementation passed 14/14 and stored all 200 rows correctly in two writes of 100. [Probe fixture](../tasks/upsert/batch_probe.py) · [Grades, trace counts and positive control](../results/glm53-crucible/upsert.json)

To reproduce the GLM submission grade on CPU, build the image from the [replay guide](reproduce.md) and score an empty patch. This reproduces the acceptance and regression results, including the identities of the 13 failed cases.

```bash
python3 scripts/replay.py --task upsert --patch /dev/null --full
```

## What the engine did

The agent ran from 07:01 to 08:01 UTC against the frozen prompt and checkout. It used OpenCode 2.3.2, a 128 GB Strix Halo, Crucible v0.44.3 and the verified `sc_2.60bpw` EXL3 pack. A separate tool smoke test read a file and returned its exact random contents. The experiment used one inference slot, a 245,760-token context, a 2,048 MiB conversation cache, 2,048-token prefill chunks and MTP with `spec=3`. Thinking was on, temperature was 0.2, top-p was 0.95 and top-k was 20. [Frozen prompt](../tasks/upsert/prompt.txt) · [Pinned checkpoint](https://huggingface.co/turboderp/GLM-5.3-Flash-exl3/tree/24781209f2862a939cc21e01d256c943bd1a58a3) · [Versioned GLM engine notes](https://github.com/jaedync/crucible-strix-halo/blob/v0.44.3/docs/GLM5.md)

| Measurement | Observed |
|---|---:|
| Completed main coding requests | 19 |
| Cumulative prompt tokens across these requests | 494,826 |
| Cached prompt tokens | 0 |
| Recorded generated tokens, including reasoning | 18,356 |
| Tokens reported as reasoning | 15,495 |
| Aggregate engine prefill / decode | 429.25 / 15.97 tok/s |
| Median time to first streamed content at the client | 127.06s |
| Waits for tool-reply preparation | 19, totaling 19m49s |
| Longest such wait | 110.1s |

All 19 completed main requests reported a cache miss. Each reported a 5,638-token shared prefix and zero cached tokens. Crucible also prepared previous tool replies for potential reuse, and all 19 completed preparations reported zero cached tokens. The table excludes the separate title-generation request. The wait total is measured time spent waiting for that work. How much disabling it would save requires an A/B run. This single trial leaves open how GLM would perform with working prefix reuse. [Per-turn measurements](../results/glm53-crucible/upsert.json)

## Investigation plan recorded after the first run

The [follow-up](glm53-cache-and-coding.md) gives the measured results and remaining limits.

1. **Measure a known reusable prefix.** In an isolated window, start the pinned engine and pack with the settings above. Send a fixed long prompt, then send a second request preserving the first turn and appending a short follow-up. Record a cold control and several warm repeats. Repeat with a real OpenCode read-tool round trip. Keep tool schemas, system prompt, conversation identity and slot stable. Record rendered prefix overlap, cached and processed tokens, time to first streamed content, and whether the answer uses the tool result correctly.
2. **Isolate tool-reply preparation.** Replay the same tool exchange with the v0.44.3 default and with `--extend-tool-tails 0`. Restart between conditions and warm the first turn identically. Compare second-turn latency, cached tokens and tail-wait time separately. A shorter wait with zero cached tokens would identify avoidable work while leaving the reuse failure open.
3. **Trace the first miss.** If the simple follow-up hits and the tool follow-up misses, compare the token IDs and session identity at the assistant/tool boundary. If both miss despite a matching prefix, check whether Crucible can save and restore the GLM slot state, how large that state is relative to the 2,048 MiB cache, and whether it is evicted. Compare a warm continuation with cold replay for correctness before attributing the miss to a particular component.
4. **Rerun the frozen ticket once reuse is repeatable.** Look for repeated warm tool turns that preserve the answer, reuse the shared prefix and process fewer tokens with lower latency. Then use the original one-hour harness and report time to first source edit, time to first passing patch, acceptance score, recorded tokens and statement sizes **with stored-value correctness**. Until then, Tiercel stays on its current serving configuration.

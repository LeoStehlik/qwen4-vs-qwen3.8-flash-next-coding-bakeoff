# How the comparison was run

The question was whether OpenCode could leave a working implementation in an existing codebase within an hour. A review can earn credit for recognizing a bug without fixing it. Here the deliverable was a patch that the grader could apply to a clean checkout and execute.

## Tickets and controls

Both tickets come from `sqlite-utils`. The two upstream changes give us a known working implementation for calibrating each grader. The agent got a prose brief and the source tree immediately before the upstream fix. Both models saw exactly the same prompt and snapshot for a given ticket.

| Ticket | Starting commit | Upstream positive control | Acceptance on start → control |
|---|---|---|---:|
| Preserve omitted fields in bulk upserts | [8c3da23](https://github.com/simonw/sqlite-utils/commit/8c3da23ae856055a67bb5325364e52fde8074ec4) | [9d62418](https://github.com/simonw/sqlite-utils/commit/9d624188ef046b69872e708cc8dc3556e19fba26) | 1/14 → 14/14 |
| Inspect and preserve SQLite CHECK constraints | [f726ea4](https://github.com/simonw/sqlite-utils/commit/f726ea4a65c3ce9eaff67057908ee8f2fe7f81e0) | [b37b8cf](https://github.com/simonw/sqlite-utils/commit/b37b8cf8c83515a022e7ec0b1599004bb2f7eb55) | 0/15 → 15/15 |

The upsert brief asked for data integrity, ordered single-pass processing and efficient native writes for homogeneous batches. The schema brief required an inspection API and preservation of constraints during table rebuilds, including enforcement after rename or reorder and atomic failure on a destructive drop. The one passing upsert case on the starting revision was homogeneous batching. [Upsert prompt](../tasks/upsert/prompt.txt) · [Schema prompt](../tasks/checks/prompt.txt)

## Inference and agent setup

One AMD Ryzen AI Max+ 395 with 128 GB of unified memory and a Radeon 8060S served one model and one session at a time. OpenCode 2.3.2 and the SQLite tests ran on a separate x86-64 Linux host. The two passes refer to repeated computation through part of Flash-Next on that single APU.

| Setting | Qwen4 | Qwen3.8 Flash-Next |
|---|---|---|
| Weights | Qwen4-35B-A3B, Unsloth UD-Q4_K_XL | Qwen3.8-Flash-Next, Unsloth UD-Q4_K_XL |
| Engine | llama.cpp b12995, Vulkan, Q8_0 K/V | Strata 0.2.23 HIP, loop port at `6f09a62` |
| Reasoning | Thinking enabled, native default high | Thinking enabled, xhigh |
| Inference acceleration | Native MTP, at most two draft tokens | DFlash2, two-pass loop adapter at `6dd1db3` |
| Engine context limit | 245,760 tokens | 262,144 tokens |

Both OpenCode configurations advertised 245,760 context tokens and a per-response output limit of 32,768. The common request settings were temperature 0.2, top-p 0.95, top-k 20, min-p 0, presence penalty 0 and repeat penalty 1. Sampling used no fixed seed. The Flash-Next launch verified the effective engine arguments included both the adapter and two passes. Quantized weight revisions, shard hashes, runtime options and the adapter checksum are recorded separately. [Serving manifest](../environment/serving.json) · [Flash-Next loop deployment research](https://github.com/LeoStehlik/qwen3.8-strix-halo/tree/main/experiments/strata-flash-next-loop)

### Which Strata build the benchmark used

The Flash-Next attempts used the **Skeptikal Techie (Leo) HIP build** at `6f09a62`. It includes upstream cache fixes #7382 and #7346, the AMD port of Alexey Fateev’s adapter, and checkpoint identities that include the adapter fingerprint, pass count and LoopCD weight. The executable matched the fork’s gfx1151 release by SHA-256. The trained adapter and matching JSON are separate artifacts. [Fork and build differences](https://github.com/LeoStehlik/Strata#what-i-adapted) · [Engine release](https://github.com/LeoStehlik/Strata/releases/tag/tiercel-loop-gfx1151-v1) · [Pinned adapter files](https://huggingface.co/alesha-pro/Looped-Qwen3.8-Flash-Next/tree/6dd1db3e9e66ae80e29cfc816f604cc0960e0cec)

For each Flash-Next ticket we loaded the adapter with `--loop-passes 2` and kept that setting for the whole attempt. The optional API picker also exposes one-pass and three-pass modes. Alternating pass counts on a shared worker had previously caused 101–144 second reloads. Those mode switches were outside this coding comparison. [Mixed-client trace](https://github.com/LeoStehlik/qwen3.8-strix-halo/blob/main/experiments/strata-flash-next-loop/interleaved-clients-2026-12-02.md)

## What the agent could see

Each attempt started in a newly initialized Git repository made from the pinned source archive. It contained one initial commit, the project's existing tests and the local development tools. Each attempt also got a fresh OpenCode home. The container used `--network none` and reached only the selected model through a mounted Unix socket. The held-out tests, upstream solution, other attempts and their scores were outside the container. Every run used the same standalone automatic tool permissions and proceeded without hints or manual steering.

The four attempts ran on December 4–5, 2026 UTC. The order was Qwen4 upsert, Flash-Next upsert, Flash-Next schema, Qwen4 schema. The inference service started fresh for each attempt. The one-hour external deadline started with the agent container after model readiness. An expired run was stopped and its existing working-tree patch was saved and scored.

## How to read the measurements

- **Coding time** is the interval from session creation to its final recorded update for a completed run. The timed-out attempt is charged the full 3,600 seconds. Its last session update was at 3,472.8 seconds. Model loading and external grading are excluded.
- **Generated tokens** sum OpenCode's reported output and reasoning tokens for assistant messages. Usage from the last interrupted call can be missing. Model tokenizers and serving implementations can differ.
- **First observed edit** is the first successful OpenCode edit or write tool call targeting the production package. The aggregate trace also marks the first such test-file edit where one occurred. The measure can miss changes made via shell commands.
- **Exact acceptance** uses the suite frozen before generation. The original related tests and full suite run on each base snapshot with only the candidate's production changes applied. Model-added tests get a separate run against the base and candidate so that modifying an existing test cannot improve the independent score.
- **Additional probes** examine two questions discovered after inspecting the submissions. The bulk-upsert probe reports SQL statement executions and the number of rows affected per statement for two consecutive groups with different supplied columns. The other accepts either a list or tuple for the same correctly decoded values. Both are published separately from the original scores. [Additional probes and interpretation](findings.md)

For future bulk-write tasks, specify the batch shape in the brief and freeze the batching check before generation. Report **statements × rows per statement** alongside correctness and time to handoff. On this 200-row fixture, prefer **2 × 100** over **200 × 1** when both preserve values, defaults and input order. Count SQLite statement executions, including individual executions inside a driver’s `executemany()`. Measure database elapsed time separately if claiming a runtime speedup.

The original Python environment used Python 3.13.5 and SQLite 3.46.1. The targeted regression suites passed 157 upsert tests and 179 schema tests on the starting revisions and both submitted patches. The corresponding upstream controls passed 168 and 191 tests because those revisions include additional tests. Each published full-suite comparison uses its own starting revision. [Results with failed case names and test counts](../results/scorecard.json) · [CPU replay](reproduce.md)

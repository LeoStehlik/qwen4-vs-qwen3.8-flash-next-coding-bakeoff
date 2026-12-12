# GLM-5.3-Flash on Strix Halo: quality before throughput

12 December 2026 · Leo Stehlik and Francis · Research proposal, not benchmark results. Parked until the Qwen4 Q8_0 coding benchmarks finish and Leo resumes this work.

**Decision:** retain sc_2.60bpw as the control. Establish whether higher precision improves the work delivered before investing in kernels specific to this pack. The Qwen4 Q4 versus Q8_0 conversation prompted the question; it does not establish a quantisation effect for either model.

## What we know

- On the Ryzen AI Max+ 395 / Radeon 8060S (gfx1151), 128 GiB unified memory, [PR 62](https://github.com/jaedync/crucible-strix-halo/pull/62) restored KDA, MLA and MTP state. [PR 64](https://github.com/jaedync/crucible-strix-halo/pull/64) reserved two 768 MiB checkpoints within the 2 GiB cache budget for a single slot. The 66,996-token tool replay fell from 204.49 to 4.85 seconds to first token with identical 266-token greedy output. That measures avoided work, not faster cold prefill.
- [Our coding run](https://github.com/LeoStehlik/qwen4-vs-qwen3.8-flash-next-coding-bakeoff/blob/main/docs/glm53-cache-and-coding.md): 114,688 context, 512-row chunks, spec 3, 95.32% prompt reuse, weighted 311.19 prefill and 17.00 decode tok/s. Operator stopped at 82m43s, empty patch, 1/14. Compaction alone occupied the slot for 13m48s. In the [blind review](https://github.com/LeoStehlik/qwen4-vs-qwen3.8-flash-next-coding-bakeoff/blob/main/docs/glm53-blind-review.md), GLM reproduced the base deadlock but missed the replacement cycle. Eight of nine reviewers voted Merge. Neither failure isolates weight precision.
- The [model](https://huggingface.co/turboderp/GLM-5.3-Flash-exl3/tree/sc_2.60bpw) has 320B parameters, 18B active. Crucible handles top-8 of 288 experts, hybrid KDA and sparse MLA/DSA, mHC and a single MTP layer. Strata's tuning approach is useful; its speedups are not transferable estimates.

## First experiment: does precision change the verdict?

Published EXL3 safetensor totals, not peak resident memory, from [the release branches](https://huggingface.co/turboderp/GLM-5.3-Flash-exl3/refs):

- sc_2.60bpw: 101.44 GiB, current control.
- 3.05bpw: 116.58 GiB. Different pack family; check compatibility separately.
- sc_3.10bpw: 119.16 GiB. Only 8.84 GiB nominally left for OS, runtime, workspace, context and checkpoints. Verify loader support and peak allocation before attempting a short-context single-slot run.
- sc_4.10bpw: 156.21 GiB. Cannot reside entirely in 128 GiB.

Replay frozen SQLite and blind review tasks with repeated matched trials. Hold engine revision, prompt, template, tools, sampling, reasoning budget, context, cache and stopping policy fixed. If a smaller context is necessary, rerun the control at that same limit. Record truncation, compaction, peak memory, swap, correct rows, acceptance tests, review evidence, tokens and wall time to a correct handoff. Report failures and operator stops separately. An official API run can provide an external reference, not a controlled precision comparison: backend, weights and serving policy may differ.

If quality improves but the pack cannot sustain the workload, inspect existing per-tensor precision first. At a fixed 101–105 GiB budget, test reallocating bits among routing, shared/routed experts, attention, KDA projections, mHC and MTP where supported. Calibrate separately from held-out tasks. Test whether draft acceptance changes enough to offset added traffic. If there is no repeatable quality gain, keep the control and investigate task behaviour independently.

## Single-stream performance programme

The proposed doubling is **600 to 1,200 cold prefill and 17 to 34 committed decode tok/s**. The 600 is a planning baseline, not the measured coding average. Intermediate probes: 800–900 prefill and 25 then 30 decode. No forecasts.

1. Reproduce the baseline. [Crucible's GLM guide](https://github.com/jaedync/crucible-strix-halo/blob/main/docs/GLM5.md) reports v0.44.0 single-stream code at 15.07 AR, 22.70 MTP1 and 28.29 MTP3 (78.6% acceptance) over just 80 tokens. v0.44.7 reports 534–565 cold prefill and 41.67 MTP3 across **four** streams. Neither measures our long, sampled single-stream workload.
2. Sweep spec 0/1/2/3 at 4K, 16K, 32K, 64K and 100K on code, reasoning and tool output. Log acceptance by draft position, committed tokens per cycle, draft/verify cost, rollback and adaptive backoff. Compare greedy parity separately from sampled task quality. Only then try deeper adaptive drafts, lookup plus MTP for repeated code/XML, or tree verification.
3. Profile actual DRAM bytes per committed token, occupancy, stalls and time in EXL3 unpack, routing, expert multiplication, intermediate writes, synchronisation, attention and verification. At nominal 256 GB/s the traffic ceilings are 15.06 GB/token at 17 and 7.53 at 34, before contention. Measure expert overlap across verification rows before trying fused weight reuse.
4. For prefill, profile existing grouped kernels first. v0.44.7 already includes MALL-strip, split MoE, Split-V KDA, FlashMLA and fused MoE/mHC; reported prefill gains over v0.44.6 were 0.48–1.74%. Test expert-centric tiling and unpack reuse, larger cold chunks versus finer warm boundaries, and CPU overlap only if shared bandwidth permits. Preserve checkpoint compatibility and measure suffix recomputation.
5. Gate changes on matched cold/warm 66,996-token replay, exact-mode parity, cache correctness, memory headroom and repeatable time to correct delivery. Keep one slot. Reject aggregate throughput gains that slow the operator.

No model swap, API run or engine change is part of this note.

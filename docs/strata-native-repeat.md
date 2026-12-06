# Native Strata + Titus T2 on the SQLite upsert task

6 December 2026. A fresh coding session used the corrected Skeptikal Techie Strata v0.2.27 Qwen4 GGUF engine and its own HTTP server on the 128 GB Ryzen AI Max+ 395. The task, grading image, one-hour limit, model, adapter, thinking effort, context and sampling parameters match the native Talus repeat. Each engine renders its own tool schemas and draws its own sampling seed.

| Serving configuration | Hidden checks | Coding time | First source edit | OpenCode output tokens | Decode tok/s | Writes for 200 mixed rows |
|---|---:|---:|---:|---:|---:|---:|
| Native Talus, Dec 5 | 14/14 | 21m54s | 9m03s | 39,266 | 36.3 | 200 |
| Native Talus, Dec 6 | 14/14 | 22m08s | 12m14s | 40,786 | 36.2 | 2 |
| Corrected Strata, seeded, Dec 5 | 8/14 | 60m cutoff | 53m55s | 90,498 | 29.0 | 200 |
| Corrected native Strata, fresh, Dec 6 | 14/14 | 60m cutoff | 29m33s | 83,915 | 27.3 | 2 |

The Strata candidate passed all 14 hidden cases and all 157 regressions by **31m00s**. OpenCode continued working to the one-hour cutoff. Native Talus finished its two sessions in approximately 22 minutes. The largest observed difference was how many tokens each agent generated before making an edit. The measured first-edit breakdown and same-input replays follow below.

## How the run was verified

The startup check inspected the running executable and arguments, the Titus T2 core range (layers 12–27), BF16 adapter arithmetic, temperature-first sampling and all 10,240 resident experts. The engine check caught the standard control launcher silently dropping the adapter flags on AMD GGUF before the scored session. An exec-only launcher then passed the verified native arguments to Strata. It carried no token parser, sampler or seed override. The initial single-pass boot received no coding request.

The December 5 seeded Strata run used 4,096-token prefill chunks and seed 1700 plus the native request number. This run used adaptive prefill up to 16,384 tokens and let the engine select its seed. A difference in scores on one ticket cannot isolate the effect of either setting or rank the models generally.

The grader applied the final diff to a fresh checkout. Production-source snapshots were taken every eight seconds and graded separately after the session. Decode speed is weighted by generated tokens and includes only native generations that finished and logged a timing. OpenCode counts and native token counts use different boundaries.

## Independent result

The final patch passed **14/14** held-out cases and **157/157** targeted regressions. The full suite recorded 1,519 passes and 16 skips. Completed engine generations used 2m39s for prompt processing and 54m50s for decode. The longest generated 26,887 tokens.

The first captured source change appeared at 29m39s and scored 1/14. The artifacts include the independently graded timeline and SQL write counts.

The first captured patch to pass all 14 hidden checks and all 157 regressions was at **31m00s** and used **2 writes** on the batching probe. The agent subsequently continued testing and reviewing.

The agent's added tests passed 29/29 on the candidate and 10/29 on the unmodified base.

After scoring, Tiercel resumed its Qwen3.8 Flash-Next two-pass service and an authenticated request through Kobe’s configured OpenCode provider succeeded.

[Native Talus repeat](talus-native-repeat.md) · [Frozen task](../tasks/upsert) · [Machine-readable results](../results/titus-t2/strata-native-repeat.json)

## Where the delay occurred

| Run, through its first source edit | Tool calls before edit | OpenCode tokens | Prompt processing | Decoding | Weighted decode |
|---|---:|---:|---:|---:|---:|
| Talus original | 18 | 18,036 | 45 s | 491 s | 36.7 tok/s |
| Talus repeat | 24 | 24,147 | 56 s | 662 s | 36.5 tok/s |
| Strata | 19 | 47,084 | 99 s | 1,658 s | 28.4 tok/s |

Strata spent 15m50s on one 26,887-token response, then successfully asked OpenCode to read a file. The interval included 26,815 reasoning tokens. At native Talus’s observed throughput through its first edit, the additional output through the Strata edit accounts for about 10.5 minutes of the difference. Strata’s lower decode speed accounts for another 6.1 minutes, and the difference in prefill time accounts for 42 seconds. This arithmetic keeps Talus’s rate fixed when estimating the cost of additional tokens.

## Same-input engine replay

We reconstructed the actual long-turn prompt from the fresh OpenCode history. The first 17 reconstructed conversation lengths match the served sequence, including the 38,303-token request. Each native executable received the same token IDs, without an HTTP renderer, a tool executor or a per-engine prompt template. Both used seed 1702 with temperature 0.2, top-p 0.95 and top-k 20. The second input extends that same prompt with the recorded assistant response, stopping 64 tokens before the reconstructed end of reasoning. Each continuation was capped at 512 tokens. These fixed-seed replays are separate from the unseeded coding trial.

| Input | Engine / sampler | First token after input | Output IDs | Thinking close at | Tool opener at | Tool names |
|---|---|---:|---:|---:|---:|---|
| Start of long turn (38,303 tokens) | Native Strata | 6820 | 131 | 84 | 85 | shell |
| Start of long turn (38,303 tokens) | Native Talus | 6820 | 183 | 99 | 130 | grep |
| Start of long turn (38,303 tokens) | Strata, Talus filter order | 6820 | 131 | 84 | 85 | shell |
| Near the eventual read (65,053 tokens) | Native Strata | 220 | 84 | 11 | 26 | read |
| Near the eventual read (65,053 tokens) | Native Talus | 220 | 166 | 64 | 108 | read |

Offsets are zero based. A dash means the marker did not appear before the response ended or reached the cap. Only emitted protocol markers count as a tool call. All raw prompts and hidden reasoning stay out of the public artifacts.

At the start of the long turn, the two engines produced 21 identical initial output tokens. Their raw next-token distributions differed by 0.040 in total variation (0 is identical, 1 means no probability mass in common). Their first-token top-ten lists shared 9 entries.
Near the eventual read, the two engines produced 4 identical initial output tokens. Their raw next-token distributions differed by 0.000 in total variation (0 is identical, 1 means no probability mass in common). Their first-token top-ten lists shared 9 entries.

The Strata Titus sampler applies temperature before top-p. The Talus binary tested here applies it after top-p. The third arm changes only the Strata filter order. Both stock stacks also make different numerical choices inside the model. In particular, past operator tests compare the Strata adapter directly with the published Titus plugin, while the independent Talus port implements another recurrent-entry scaling rule. A coding wall time cannot distinguish among these mechanisms. [Strata sampler selection](https://github.com/LeoStehlik/Strata/blob/fe1b1fb448462475d0563813e8b4248ece303ede/engine/src/program/generate.cpp#L19709) · [Talus sampler](https://github.com/aiordanescu/talus-public/blob/c3b7e597b4641f0a8494b22bb47d51c26a590f4e/src/kernels/cuda/sampler.cu#L383) · [Operator checks](https://github.com/LeoStehlik/Strata/blob/fe1b1fb448462475d0563813e8b4248ece303ede/docs/QWEN4_TITUS_T2_RESULTS.md)

The sampler-only arm shared 131 opening tokens with the default Strata arm and 21 with Talus. Its maximum difference from default Strata in raw first-position logits was 0. The effects described here apply to the bounded continuations and the two recorded inputs.

Switching Strata to Talus’s filter order reproduced **all 131 Strata tokens exactly**, including the shell call. Native Talus chose grep. This rules out filter ordering as the cause of the different opening response in this replay. The engines agreed on the most likely first token and diverged during subsequent generation.

In a separate fixed-seed Strata check we loaded the shared prefix, then sent the same 38,303-token request. The engine reused 37,033 tokens (the live turn reused 37,033). The warmed replay emitted 169 tokens and first emitted a tool opener at 103. The cold replay emitted 131 tokens and first emitted a tool opener at offset 85. The first-position raw distributions shifted by 0.053 in total variation and retained the same most likely token. Both replays reached a tool call quickly. The synthetic prefix recreates the number of tokens reused. The original seed and the precise sequence of cached states remain unknown.

On the identical cold 38,303-token input, Strata processed the prompt in 113.0 seconds (339.0 tokens/s). Talus took 33.3 seconds (1148.8 tokens/s). Talus logged an active gfx1151 hipBLASLt tuning table and matrix-core prompt attention. No isolated timing test here attributes the difference to either optimization. On the original 26,887-token live response, Strata reused 37,033 tokens and spent only 4.2 seconds on prefill. The remaining 15m50s was decoding.

[Submitted Strata patch](../patches/titus-t2/upsert-strata-native-repeat.patch)

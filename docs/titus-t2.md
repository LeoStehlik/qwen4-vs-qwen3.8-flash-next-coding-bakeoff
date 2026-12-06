# Qwen4 Titus T2 on Strix Halo

5 December 2026 · OpenCode 2.3.2 · Ryzen AI Max+ 395, Radeon 8060S, 128 GB unified memory

The repaired Strata implementation scored **8/14** on the frozen SQLite implementation ticket. The original port scored **1/14** with the same seed schedule. On a second ticket, extracted from WrenLore, it scored **11/13** and failed a separate TypeScript contract. Both repaired runs produced working changes and reached their wall-clock limits. Two-pass Qwen3.8 remains the production choice on Tiercel. Its measured comparison was on SQLite. We have no Flash-Next run on the clipboard ticket.

The [6 December native Talus repeat](talus-native-repeat.md) reproduces the original 14/14 result and examines why a differently configured run took an hour.

The [native Strata repeat](strata-native-repeat.md) uses the corrected Strata engine with adaptive prefill and no fixed coding seed. Its short diagnostic runs both engines on the same recorded inputs.

## SQLite mixed-column bulk upserts

The same prompt, source revision, hidden grader and one-hour cap were used throughout. The seeded arms shared the initial task IDs, seed schedule (1702 for the first task turn), temperature 0.2, top-p 0.95 and top-k 20. The matched Talus arm used the corrected Strata HTTP frontend, the same GGUF and 4,096-token prefill chunks. All five seeded arms passed the 157 existing regressions, including runs that left the source untouched. Times below measure the coding session. Output counts are those OpenCode recorded.

| Seeded arm | Hidden checks | First source edit | Wall time | Output tokens | SQL writes for 200 rows |
|---|---:|---:|---:|---:|---:|
| Stock Qwen4 on Strata | 14/14 | 40m13s | 60m cutoff | 125,730 | 2 |
| Original Strata Qwen4 T2 port | 1/14 | None | 60m cutoff | 90,932 | — |
| Strata T2 with initial FP32 and tokenization fixes | 1/14 | None | 41m55s | 64,992 | — |
| Repaired Strata Qwen4 T2 | **8/14** | **53m55s** | 60m cutoff | 90,498 | 200 |
| Talus Qwen4 T2 with matched frontend | 1/14 | None | 60m cutoff | 118,020 | — |

The repaired patch handled mixed-column inputs on the modern upsert path. All six remaining failures were in the legacy implementation. The stock run finished its patch before the deadline and used two SQL writes for the same batch. The grader evaluated the working tree at timeout. [Seeded results, test names and counters](../results/titus-t2/upsert.json) · [Repaired patch](../patches/titus-t2/upsert-repaired.patch) · [Stock patch](../patches/titus-t2/upsert-stock.patch)

| Earlier run on the same ticket, seed unrecorded | Hidden checks | Wall time | Output tokens | SQL writes |
|---|---:|---:|---:|---:|
| Qwen3.8 Flash-Next T2, Strata v0.2.23 | **14/14** | **10m39s** | **16,822** | 200 |
| Stock Qwen4, Talus frontend | 14/14 | 20m37s | 52,090 | 2 |
| Qwen4 T2, Talus frontend | 14/14 | 21m54s | 39,266 | 200 |

The earlier Talus T2 run spent 18m03s decoding. The matched Talus T2 run spent 58m09s decoding. Their underlying rates were close (36.3 and 35.2 tok/s). The matched run generated 122,916 tokens across completed engine requests versus 39,302 earlier. The first task input also differed (6,209 versus 6,144 tokens), and the earlier frontend used automatic prefill chunks up to 16,384. We cannot assign the extra generation to a single change. These engine counters include auxiliary requests and cover different events from OpenCode’s usage reporting. One trajectory per configuration is too few to rank backend quality. [Original Flash-Next setup](method.md)

To replay the two SQLite patches independently, build the existing benchmark container as described in the README and run these commands from the repository root. Each works on a fresh checkout of the frozen SQLite parent.

```bash
python3 scripts/replay.py --task upsert --patch patches/titus-t2/upsert-repaired.patch
python3 scripts/replay.py --task upsert --patch patches/titus-t2/upsert-stock.patch
```

## A smaller TypeScript implementation

The second task isolated two source modules from WrenLore’s shipped clipboard fix. The prompt required the React hook to fall back when a browser denied a write, report the final error once, clear stale state, and preserve the public API. The agent got a public smoke test. An independent grader ran 13 React/jsdom checks and a separate TypeScript contract. The task used high thinking and an 8,192-token output limit per main request.

| Clipboard implementation | Runtime checks | TypeScript API contract |
|---|---:|---|
| Unchanged WrenLore parent | 6/13 | Fail |
| Repaired Strata Qwen4 T2 candidate | **11/13** | **Fail** |
| Shipped WrenLore implementation | 13/13 | Pass |

The candidate made its first edit at **10m31s**, passed the public smoke test and recorded **31,938** output tokens in **20m00s** before timeout. It cleaned up temporary textareas, handled rejected writes with fallback and cleared stale hook state. Two behaviors still failed. The exported fallback returned a boolean and silently returned false on browser refusal, changing its public void contract. The hook also tried to call a missing writeText method on a browser that exposed an empty clipboard object. The latter case should have fallen back. These findings come from isolated modules in jsdom. The run did not exercise a physical clipboard. [Prompt, grader and replay](../tasks/clipboard/README.md) · [Candidate patch](../patches/titus-t2/clipboard.patch) · [Score and hashes](../results/titus-t2/clipboard.json)

## What the engine investigation established

We fixed the recurrent normalization, restored the trained BF16 rounding boundaries, aligned Qwen’s segmented input encoding and corrected the sampler’s filtering order. The server now recognizes a structural tool delimiter during reasoning and respects an absent thinking budget. On a cold 98,313-token replay the corrected parser delivered the recorded 179-byte read call. The tokenization fix matched all 113,330 aggregate input IDs across nine captured requests.

The released PyTorch adapter passed 72 operator checks in each of FP32 and BF16 directly on the Radeon 8060S. In BF16, 34,037,431 of 34,037,760 output elements were identical. Substituting the reference operators into the same GPU backbone preserved the next token on **10/10** input prefixes and the entire six-token continuation on **8/10**. Against an independent full FP32 forward of the same GGUF, stock and repaired T2 each matched only **7/9** short-prefix argmaxes and both exceeded the strict KL threshold. Divergence was measurable before the first loop. These results validate specific fixes and place a limit on the parity claim. Direct end-to-end equivalence with the author’s H100 FP8 deployment remains unverified. [Engine report](https://github.com/LeoStehlik/Strata/blob/e675aa5c4b245513a9f0024ee655a652880f44aa/docs/QWEN4_TITUS_T2_RESULTS.md) · [Numerical receipts and comparison thresholds](https://github.com/LeoStehlik/Strata/blob/e675aa5c4b245513a9f0024ee655a652880f44aa/engine/tools/titus_gguf/gfx1151-reference-results.json)

## Serving regressions

The completed `python tools/check --only py-serve` run passed **2,714** tests in 15m06s, with **0 failures and 27 skips**. The final docs check identified two Titus environment settings missing from the engine register. After adding their entries, all seven docs checks and all 17 register tests passed. The broader repository check had five failures also reproduced on its baseline. Three were light-theme tests, one covered HIP package selection and one covered the keep-symbols tool. In a separate attempt with PyTorch available, the optional group collected no runnable cases because the DFlash2 lab fixture was absent and the Trellis checks are standalone scripts. [Test receipt and skip reasons](../results/titus-t2/regressions.json)

## Production serving after the trials

At 22:14 UTC, Tiercel was serving Qwen3.8 Flash-Next UD-Q4_K_XL on the published v0.2.27 Flash-Next loop binary. The native process loaded Fateev’s checkpoint at 6dd1db3, reported two passes and 210 active LoRA hooks, and used a dedicated T2 spill directory. The persistent user service was enabled and active. From Kobe, a request using OpenCode’s configured default model and credentials returned HTTP 200 and the expected arithmetic answer. It listed one model and reported a 262,144-token context. This was an availability check. The earlier coding score was measured on v0.2.23. [Deployment verification and hashes](../results/titus-t2/production.json) · [Flash-Next engine release](https://github.com/LeoStehlik/Strata/releases/tag/tiercel-flash-next-v0.2.27)

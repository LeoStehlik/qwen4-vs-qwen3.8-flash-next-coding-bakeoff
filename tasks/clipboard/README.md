# Clipboard fallback in WrenLore

The coding agent received the two original TypeScript modules, a public smoke test and the frozen prompt. It had 20 minutes in OpenCode. The grader exercised the real hook in React and jsdom plus an independent TypeScript API contract. Browser permission decisions and OS clipboard integration were simulated. The shipped code is a positive control for this exact slice. [Upstream implementation](https://github.com/wrenlore/wrenlore/pull/154) · [Agent prompt](prompt.txt) · [Public smoke test](smoke.cjs) · [Runtime checks](judge/grade.cjs) · [Type probe](judge/types.cjs)

For a replay, use a WrenLore Git checkout that contains both revisions and has its pnpm dependencies installed. The measured dependency tree included TypeScript 5.7.2, React and React DOM 18.3.1, @types/react 18.3.12 and jsdom 25.0.1. From the research repository run the command below. It extracts fresh source for each arm, applies the saved candidate diff, and runs all checks in offline containers. Pre-pull the image if needed. For the original environment or another compatible Linux image, set NODE_IMAGE and optionally NODE_BINARY to the absolute path of a Linux Node 24.22.1 executable.

```bash
tasks/clipboard/replay.sh /path/to/wrenlore
```

The expected runtime scores are 6/13 before the fix, 11/13 for the Strata + Titus candidate, 12/13 for each Q8_0 Vulkan variant (Q8 PLE and BF16 PLE), and 13/13 for the shipped change. Only the shipped version passes the TypeScript probe. The public test alone passed on the Strata + Titus candidate. [Candidate patch](../../patches/titus-t2/clipboard.patch) · [Recorded results](../../results/titus-t2/clipboard.json)


The [Q8_0 candidate](../../patches/qwen4-vulkan-q8/clipboard.patch) changes the shared helper from a void function that should signal refusal by throwing into a boolean function. The React hook handles that return value, but callers relying on the original contract can silently miss a failed copy. [Q8_0 results](../../results/qwen4-vulkan-q8/clipboard.json)

The [BF16 PLE patch](../../patches/qwen4-vulkan-q8/clipboard-bf16-ple.patch) repeats the same contract change. The replay verifies the specific browser refusal failure and the boolean-to-void diagnostic in both Vulkan variants. [Paired results](../../docs/qwen4-ple-clipboard.md) · [Machine-readable evidence](../../results/qwen4-vulkan-q8/clipboard-ple.json)

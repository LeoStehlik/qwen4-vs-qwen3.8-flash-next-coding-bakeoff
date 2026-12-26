# Qwen4, Qwen3.8 Flash-Next and Muse Glimmer on real coding tasks

## December 26 · Why the faster model took an extra hour

**[How 49 tokens a second beat 73](docs/time-to-handoff.md)**. Glimmer R5 handed back two SQLite patches in 38m52s. Qwen4 R2 needed 1h50m36s. Both scored 27/29. We counted all 426,482 tokens Qwen4 generated and split time by reasoning share across the three workers. Glimmer used the historical mixed worker in these runs.

**[Qwen4 at 102 tok/s, still counting zeroes](docs/qwen4-effort.md)**. Low effort saved 33m44s on the upsert and took 10m25s longer on the blind review. With thinking off the agent repeated one pair of searches 176 times without editing a file. We regraded the low patch, counted SQL writes and tested when a loop warning would have fired.

[Recompute both studies or replay the patch on CPU](docs/reproduce.md#december-26--reasoning-effort-and-time-to-handoff)

## December 25 · Glimmer R5 versus R6

**10.4% faster at decoding the same OpenCode sequence. Just 7.3 seconds saved across two independent coding tickets.** The original R6 upsert passed 14/14 and stored the right final values in all 104 follow-up examples. In 52 it repeated writes. Given identical inputs from another failing run, R5 wrote the same faulty code. We are keeping R5 and the server fixes separately.

[Read the investigation and the release decision](docs/glimmer-r5-r6.md) · [23 completed sessions](docs/glimmer-r5-r6.md#the-complete-run-log) · [Reproduce the SQL results](docs/glimmer-r5-r6.md#check-the-numbers-and-run-the-sql)

## December 23 · Two SQLite patches and one blind PR review

**Glimmer R5 was fastest on the two SQLite tasks and the only one to vote Block.** Each build scored 27/29. Glimmer finished the coding in 38m52s, corrected Flash-Next two-pass R2 in 50m10s and Qwen4 R2 in 1h50m36s. Qwen4 batched 200 updates in two statements and preserved repeated-key order, but an audit trigger caught a duplicate update on retry. All three reviewers missed both deadlocks. Glimmer’s review included a manual cleanup of a stalled test process with the clock running.

[All nine runs, timers, SQL traces and review findings](docs/glimmer-r5-qwen4-r2.md) · [Rebuild the tables](scripts/compare_strata.py)

## Original Qwen4 and Flash-Next comparison

**In the original comparison, two-pass Flash-Next was the better OpenCode coding agent on these two tickets. Qwen4 produced the better batching implementation.** On a single 128 GB AMD Strix Halo machine, Flash-Next finished a SQLite data-loss fix and a schema feature in **47m 19s combined**. Qwen4 solved the data-loss ticket in 24m 59s. After one hour on the feature, it could inspect a constraint but could still lose that constraint when rebuilding the table.

This experiment scores code that runs. Each model received the same two independent tickets from Simon Willison’s `sqlite-utils`, a fresh checkout for each attempt, and one hour per ticket. The held-out tests ran after the agent stopped. [Bulk-update work upstream](https://github.com/simonw/sqlite-utils/pull/970) · [Schema feature upstream](https://github.com/simonw/sqlite-utils/pull/835)

## December 22 · Flash-Next after the adapter fix

Both two-pass builds scored 27/29 on SQLite. R2 took 50m10s versus 47m19s, and only the newer patch failed to rebuild a valid table. Both recommended merging the faulty PR. R2 took 11m47s to decide, up from 8m14s. [Compare the handoffs, SQL statements and review findings](docs/flash-next-r2.md).

## December 16 · New Strata packages

[Which engine goes with which benchmark?](docs/strata-gfx1151-2026-12-16.md) The new [Skeptikal Techie Strata v0.2.32 builds](https://github.com/LeoStehlik/Strata/releases/tag/skeptikal-techie-v0.2.32-gfx1151) cover Qwen4 Q8_0 with BF16 PLE and Qwen3.8 Flash-Next T2 on AMD Strix Halo. The [new measurements](https://github.com/LeoStehlik/qwen-strix-halo/tree/main/experiments/strata-gfx1151-2026-12-16) measure serving speed and cache reuse. The task results below retain their original engines.

## Results

| Ticket | Model as served | Exact acceptance | Coding time | Generated tokens | Original suite passed |
|---|---|---:|---:|---:|---:|
| Partial bulk upserts | Qwen4-35B-A3B | 14/14 | 24m 59s | 85,910 | 1,519 |
| Partial bulk upserts | Qwen3.8 Flash-Next, 2 passes | 14/14 | **10m 39s** | **16,822** | 1,519 |
| SQLite `CHECK` constraints | Qwen4-35B-A3B | 8/15 | 60m cutoff | ≥203,928 | 1,385 |
| SQLite `CHECK` constraints | Qwen3.8 Flash-Next, 2 passes | **13/15** | **36m 40s** | **65,672** | 1,385 |

Each original suite also skipped 16 cases, matching its unmodified baseline. Tokens include reported reasoning output. Qwen4’s last generation was interrupted at the deadline, so its recorded usage is a lower bound. Loading weights and external grading are outside the reported coding times. [Machine-readable scorecard](results/scorecard.json) · [Run design and controls](docs/method.md)

### Qwen4 Q8_0 follow-up on patched llama.cpp and Vulkan

**Flash-Next two-pass remains the coding pick.** Q8_0 took 23m08s to score 14/14 on bulk upserts. It used two 100-row writes, but a separate repeated-key check exposed a lost update. On schema changes Q8_0 improved from the patched Q4 run’s 6/15 to 14/15 at the hour limit. Extra time produced the same patch. The WrenLore clipboard task scored 12/13 and failed the type check. The blind reviewer found a test gap but still recommended merging a candidate with two deadlocks.

[All four runs, controls and serving speeds](docs/qwen4-vulkan-q8.md) · [Grading records](results/qwen4-vulkan-q8) · [Production diffs](patches/qwen4-vulkan-q8) · [New ordering diagnostic](tasks/upsert/order_probe.py)

### SQLite bulk upserts with BF16 per-layer embeddings

Qwen4 Q8_0 with BF16 PLE handed off in **13m54s** using **55,428 generated tokens**, down from 23m08s and 93,236. Both passed 14/14 and wrote 200 rows in two SQL statements. The BF16 candidate lost the last update even with identical integer keys. Flash-Next finished in 10m39s and preserved order. [Results and update traces](docs/qwen4-ple-upsert.md) · [Paired timings](results/qwen4-vulkan-q8/upsert-bf16-ple.json) · [Production diff](patches/qwen4-vulkan-q8/upsert-bf16-ple.patch)

### Q8 versus BF16 per-layer embeddings in a blind review

**The Q8 reviewer proposed a concurrency test. The BF16 reviewer ran it.** Both used a Q8_0 backbone and established one of four findings. The BF16 PLE run took 36m17s versus 15m46s. Generation accounted for 90% of the additional time despite similar throughput. [Experiments and time breakdown](docs/qwen4-ple-review.md) · [115 matched model calls](results/qwen4-vulkan-q8/ple-review.json)

### WrenLore clipboard implementation with BF16 PLE

Both Q8_0 runs scored **12/13** and broke the same TypeScript contract. BF16 PLE used 4.2% fewer tokens and handed off in 6m39s versus 6m23s. Its 19 passing tests explicitly expected a changed return type. [Why the independent checks failed](docs/qwen4-ple-clipboard.md) · [Timings and results](results/qwen4-vulkan-q8/clipboard-ple.json) · [Replay](tasks/clipboard/README.md)

### What mattered in the original patches

**Bulk upserts.** Updating a row’s age could erase its name if another record in the batch supplied a different set of columns. Both patches preserve the omitted value and still write SQL `NULL` for explicitly supplied `None`. Flash-Next solved the ticket **2.35× faster** using about **one-fifth as many tokens**. Qwen4 groups *consecutive* records with the same supplied fields. In a separate 200-row probe with two groups of 100, Qwen4 executed **2 SQL statements × 100 rows each** and Flash-Next executed **200 × 1 row**. Both stored the right values. The probe counts statements, so it does not establish a 100× wall-clock improvement. [Batch probe](tasks/upsert/batch_probe.py) · [Qwen4 patch](patches/qwen4/upsert.patch) · [Flash-Next patch](patches/flash-next-2p/upsert.patch)

**Schema changes.** Qwen4 passed all eight inspection cases and missed all seven rebuild cases. Flash-Next preserved enforcement, rewrote column references on rename, and rejected a destructive drop while retaining the original data. Its two failed assertions both came from returning tuples of correctly decoded values. Upstream returns Python lists. The supplied brief specified the values but left the concrete container ambiguous. A second reading of the same suite accepted either a list or a tuple and gave **Flash-Next 15/15 and Qwen4 8/15**. The table retains the original scores. [Exact tests](tasks/checks/acceptance.py) · [Sequence sensitivity check](tasks/checks/sequence_probe.py) · [Qwen4 patch](patches/qwen4/checks.patch) · [Flash-Next patch](patches/flash-next-2p/checks.patch)

### Where the time went

![Cumulative reported output over time on both tickets. For the schema feature, Flash-Next made its first observed production edit at 13m 56s and finished at 36m 40s. Qwen4 made its first at 38m 32s and reached the hour limit.](analysis/progress.png)

On the schema ticket, Flash-Next had already finished when Qwen4 made its first recorded production edit. The diamonds mark successful OpenCode edit/write calls targeting `sqlite_utils/`. The steps are completed message usage reports. Flat intervals can include active generation inside a single call. The panels have independent scales. [Aggregate event data](results/progress.csv) · [Figure source](analysis/plot_progress.py)

## Follow-up with the Qwen4 Titus two-pass adapter

[All 17 scored sessions in chronological order, with CET timestamps and Leo’s verdict](docs/titus-coding-timeline.md)

Repairing the Strata port raised the frozen upsert score from 1/14 to 8/14 on the same seed schedule. On a separate WrenLore clipboard task the repaired engine scored 11/13 and missed the public TypeScript contract. The follow-up includes the matched Talus rerun, saved patches, a three-way clipboard replay and numerical reference checks. [Results and controls](docs/titus-t2.md)

Native Talus + Titus T2 solved the same upsert ticket twice, in **21m54s** and **22m08s**. The second solution used two 100-row SQL statements. The first used 200 single-row statements. A separate Talus run behind the Strata frontend used a fixed seed schedule and timed out before editing. [Native repeat and controlled first-turn replays](docs/talus-native-repeat.md)

The fresh run through Strata’s own engine reached its first source edit at **29m33s** and scored **14/14** at the 60-minute cutoff. The follow-up measures time spent generating and replays the slow turn through both native engines. [Native Strata result and same-input controls](docs/strata-native-repeat.md)

With native MTP enabled, Talus decoded **32% faster**. Its two-write patch passed at **14m35s**, and OpenCode handed it over at **45m16s**. Flash-Next finished the same ticket in **10m39s** with 16,822 tokens versus 113,362 for Qwen4 + MTP. [Four-run comparison, patch and first-passing edit](docs/talus-mtp-upsert.md)

## GLM-5.3-Flash with working context reuse

GLM ran both the SQLite implementation ticket and the blind WrenLore merge review on one 128 GB Strix Halo using Crucible and turboderp’s EXL3 2.60 bpw pack.

| Task | Result | Comparison |
|---|---|---|
| SQLite partial upsert | **1/14** after 82m43s. All 43 follow-up calls hit the cache; the submitted checkout was unchanged. | Qwen3.8 Flash-Next two-pass scored **14/14 in 10m39s**. Qwen4’s native two-pass repeat also scored 14/14, using two 100-row SQL writes. |
| Blind merge review | **Merge, incorrect**, after 1h44m58s without a deadline. GLM reproduced a three-writer deadlock fixed by the candidate and missed the newly introduced cell-write deadlocks. | GPT-6.1-Sol at high reproduced a new deadlock and voted **Block in 3m56s**. Every blind Qwen run voted Merge. |

On a matched 66,996-token tool request, the cache repair cut time to first token from **204.49s to 4.85s**, with the same 266-token greedy output. Both upstream cache changes merged. The full reports give the three SQLite runs, the nine blind review configurations, SQL batching and correctness, tool evidence, per-call usage, and reproduction instructions. [Cache investigation and SQLite comparison](docs/glm53-cache-and-coding.md) · [Blind merge-review table](docs/glm53-blind-review.md) · [Original zero-hit run](docs/glm53-crucible-upsert.md) · [Quality and throughput research plan](docs/glm53-quality-and-throughput.md)

## Reproduce the scores

A Linux machine with Git, Docker, Python 3 and `tar` can replay the saved work on CPU. Run from the repository root.

```bash
docker build -t qwen-coding-replay:20261204 environment
python3 scripts/replay.py --arm qwen4 --task upsert
```

For all four patches, both unmodified baselines, and both upstream positive controls, run the full replay. The runner compares the identities of failed acceptance cases as well as the counts. Expected misses are part of a successful reproduction.

```bash
python3 scripts/replay.py --full --author-tests
```

The first build downloads packages and replay obtains the public upstream Git history. Test execution runs offline in disposable directories. For an existing local clone, pass `--upstream /path/to/sqlite-utils`. [Replay details and fresh agent runs](docs/reproduce.md)

## Reading the result

For an isolated OpenCode session with a one-hour deadline, I would choose **Qwen3.8 Flash-Next with the two-pass adapter** on this evidence. Qwen4’s mixed-batch patch is a reason to keep evaluating it where implementation efficiency matters. There is one attempt per model per ticket, both tickets are Python/SQLite, and the runtimes and reasoning modes differ. This is a comparison of the two systems a local developer could run on this hardware. A general model ranking would require more tasks and repeated runs. [Evidence by task and limitations](docs/findings.md) · [Serving configurations and weight hashes](environment/serving.json) · [Source attribution](THIRD_PARTY_NOTICES.md)

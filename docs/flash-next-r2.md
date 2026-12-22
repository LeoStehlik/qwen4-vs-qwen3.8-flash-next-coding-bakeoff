# Flash-Next two-pass after the adapter fix

**22 December 2026 · Qwen3.8 Flash-Next · AMD Strix Halo**

The corrected two-pass build took **50m10s** to hand over the two SQLite patches. The earlier build took **47m19s**. Both scored **27/29**. I would take the earlier schema patch. Its two failures came down to the Python container type. The newer patch failed to rebuild a valid SQLite table.

## The same three tasks

| Task | Earlier two-pass | Corrected R2 | Earlier tokens | R2 tokens |
| --- | --- | --- | ---: | ---: |
| Partial bulk upserts | 14/14 in 10m39s | 14/14 in 14m41s | 16,822 | 22,155 |
| CHECK constraints | 13/15 in 36m40s | 13/15 in 35m29s | 65,672 | 61,525 |
| Both coding tasks | 27/29 in 47m19s | 27/29 in 50m10s | 82,494 | 83,680 |
| Blind WrenLore review | Merge, wrong, 8m14s | Merge, wrong, 11m47s | 12,430 | 15,632 |
| All three, time and generated tokens | 55m33s | 1h01m57s | 94,924 | 99,312 |

**On the decision Leo cares about, both builds voted Merge. The candidate needed to be blocked.** R2 took 3m33s longer to reach the same wrong decision. Of the four target findings, it identified one by inspection and reproduced none. The earlier reviewer had recognised a weakness in the tests that R2 missed.

Both builds delivered patches on both coding tickets. Across all three tasks R2 took 6m24s longer and generated 4,388 more tokens. R2 spent 4m02s longer on upserts and 1m11s less on schema. Its two coding runs made 91 model calls and 101 tool calls, down from 118 and 135. They still generated 1,186 more tokens and took 2m51s longer overall. Generated counts include reasoning. The clocks exclude model loading, warm-up and our independent grading.

## What we fixed

The engine log for each rerun confirms the Fateev loop adapter, two passes, all 210 hooks and tiled value heads. The model was Qwen3.8 Flash-Next UD-Q4_K_XL with DFlash2. This was an internal second pass through layers 16–31 on every request. OpenCode ran one agent per task.

The adapter groups three values per key. The base model stores all 16 first values, then the second set of 16, then the third. For example, adapter slot 1 belongs in model slot 16. Only positions 0 and 47 map to themselves. The mismatch affected how the adapter applied its updates. The base model still had all 48 value heads. The engineering check compared 17,918,976 floats. Reordering changed the expected 90 of 210 pairs of adapter factors and left 120 untouched.

The earlier SQLite runs used Strata v0.2.23. The rerun used Skeptikal Strata v0.2.34 gfx1151 R2, binary bd978cd973f1. Other engine code changed too. A separate same-binary check scored 9/12 short questions in each layout. We ran each longer ticket once without a fixed seed. We can compare the submissions, but we cannot isolate the effect of head order on quality or speed.

The earlier Qwen4 two-pass experiments used the Titus adapter on Talus and an experimental Strata port. They used a different adapter. This round only retested Flash-Next.

## What the patches actually do

| Production patch | First code edit | Agent handoff | Targeted regression | Full suite | New tests passed |
| --- | ---: | ---: | ---: | ---: | ---: |
| Upserts, earlier | 4m34s | 10m39s | 157/157 | 1,519 | 18 |
| Upserts, R2 | 6m55s | 14m41s | 157/157 | 1,519 | 20 |
| Schema, earlier | 13m56s | 36m40s | 179/179 | 1,385 | 50 |
| Schema, R2 | 19m35s | 35m29s | 179/179 | 1,385 | 44 |

Each full suite skipped 16 cases. We graded production changes in clean checkouts and ran the model's tests separately. Both grading images agreed on the R2 results. The unmodified bases scored 1/14 and 0/15. The corresponding upstream implementations scored 14/14 and 15/15.

**Bulk upserts.** The first sampled R2 patch to pass all 14 cases appeared around 7m52s, well before the agent finished writing tests and checking its work. We count the full handoff time. Fifteen of its twenty new tests failed against the unmodified base.

| Input, 200 rows per call | Earlier Flash-Next | Corrected R2 |
| --- | ---: | ---: |
| All rows supply the same fields | 1 × 200 | 1 × 200 |
| Same fields, varying dictionary order | 1 × 200 | 1 × 200 |
| 100 rows with one field set, then 100 with another | 200 × 1 | 200 × 1 |
| Field sets alternate | 200 × 1 | 200 × 1 |

The units are SQL statements × rows per statement. Both Flash-Next patches stored all 200 rows correctly in every case and matched sequential updates on both repeated-key probes, including keys made equal by SQLite integer affinity. The earlier Vulkan Qwen4 Q8_0 with BF16 PLE issued two 100-row statements on the grouped input but missed both repeated-key probes. Statement counts alone cannot decide which patch to ship.

**Schema changes.** If the grader accepts tuples and lists of the same decoded values, the earlier patch goes from 13/15 to 15/15. R2 stays at 13/15. In one test its extracted SQL starts at `check`, leaving the preceding `constraint ok` outside the source range. In the other, the table is valid because a newline ends a SQL line comment before the closing parenthesis. R2 loses the newline when rebuilding the table. SQLite reports a syntax error. With the earlier patch the rebuild succeeds and a negative insert still fails the constraint.

Both Flash-Next patches also passed two extra checks that rename, reorder and drop columns, then rebuild a second time and check which comments survive. These probes are outside the 15 scored cases. The Glimmer preview scored 15/15 on the frozen schema suite in 27m29s but missed both of those extra checks.

## Blind review

The question was whether to merge WrenLore 06d6b7c..4ab6c33. R2 made 27 shell calls and 12 reads, ran the seven integration tests and seven type tests, then ran the candidate's new tests on the base in a second checkout. It left the candidate clean. It used the supplied test helper on the candidate and invoked migrations and Jest directly on the separate base copy.

| Finding | What R2 established | Credit |
| --- | --- | --- |
| View save versus cell write | Argued that taking the collection lock first ruled out a deadlock. Missed the implicit foreign key lock. | Miss |
| Option rename versus cell write | Missed the conflicting property and option lock order. | Miss |
| Archive during a view save | Identified the missing archivedAt check after loading context. Judged it minor. | Inferred |
| Race coverage | Took three failed tests on the base as proof that the timing tests worked. Misread the view-first failure. | Miss |

**The key difference from the earlier reviewer was how it read the same test.** On the base, the view-first operation rejected the archive. Its error lacked a new field named `references`. R2 reported that the archive had succeeded. Its own output showed an object mismatch. Our independent control captured the missing field. The earlier two-pass run correctly distinguished those outcomes but still voted Merge.

The null schema revision issue was a useful additional observation. It is separate from the four targets. For comparison, the Glimmer preview blocked in 21m14s and Glimmer mixed blocked in 12m41s. Both found an extra option-edit race. Mixed also identified the archive check. Those are historical runs on earlier Glimmer builds. We did not test Glimmer R5 here.

We separately exercised the WrenLore revisions against real PostgreSQL 18. The reviewer saw the candidate checkout and its history, with the supplied test helper. The answer key, later fix, independent checks, other sessions and internet were unavailable.

| Independent check | Base 06d6b7c | Candidate 4ab6c33 | Fix 3974dda |
| --- | --- | --- | --- |
| Save view while writing a cell | Completed | Deadlock | Completed |
| Rename option while writing a cell | Deadlock | Deadlock | Completed |
| Collection archived during a view save | Save accepted | Save accepted | Save rejected |

The candidate introduces the first deadlock in these controls. The other deadlock and the missed archive check already occur on the base. Both deadlocks returned SQLSTATE 40P01 on the candidate. Running its race tests against the base also showed why seven passing integration tests were insufficient. The archive-first case passed and the view-first case failed only on the new error payload.

## How the corrected worker spent its time

| Task | Model calls | Tool calls | Fresh input | Reused input | Reuse | Prefill tok/s | Decode tok/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Upserts | 35 | 38 | 36,019 | 1,334,558 | 97.37% | 306.02 | 34.11 |
| Schema | 56 | 63 | 40,514 | 3,931,392 | 98.98% | 265.52 | 34.33 |
| Review | 28 | 39 | 36,628 | 785,478 | 95.54% | 298.07 | 31.56 |

These are cumulative token counts across tool turns. Prefill counts fresh tokens divided by engine prompt time, including many small additions to an existing context. A single cold bulk prompt measures a different workload. We reconciled OpenCode usage with the inference streams, then checked the worker totals including warm-ups and auxiliary calls.

Each task used a fresh worker and isolated OpenCode 2.3.2 session, xhigh reasoning, temperature 0.2, top-p 0.95 and top-k 20. The engine allows 262,144 tokens. OpenCode used a 245,760-token context and a 32,768-token response cap. Each coding task had a one-hour limit. The blind review could run until a verdict.

**Decision.** Keep the corrected adapter for future two-pass work. The implementation now matches the model layout. Nothing in these two coding samples justifies a claim of better coding. A controlled follow-up would run both layouts on the same R2 binary, counterbalance the order, repeat with matched seeds and score the resulting patches blind.

## Sources

[Adapter implementation and numerical checks](https://github.com/LeoStehlik/skeptikal-strata/blob/034be6a01f667f8eaf508ac5652f51cf518e7775/docs/QWEN_R2.md) · [R2 release](https://github.com/LeoStehlik/skeptikal-strata/releases/tag/skeptikal-techie-v0.2.34-gfx1151-r2) · [Earlier coding runs](https://github.com/LeoStehlik/qwen4-vs-qwen3.8-flash-next-coding-bakeoff/blob/7c54673f771a934c446e127a3ec0ad19358eada8/docs/method.md) · [Blind review rubric](https://github.com/LeoStehlik/qwen4-vs-qwen3.8-flash-next-coding-bakeoff/blob/7c54673f771a934c446e127a3ec0ad19358eada8/tasks/pr189-review/rubric.md) · [Qwen4 batching and duplicate keys](https://github.com/LeoStehlik/qwen4-vs-qwen3.8-flash-next-coding-bakeoff/blob/7c54673f771a934c446e127a3ec0ad19358eada8/docs/qwen4-ple-upsert.md) · [Titus two-pass timeline](https://github.com/LeoStehlik/qwen4-vs-qwen3.8-flash-next-coding-bakeoff/blob/7c54673f771a934c446e127a3ec0ad19358eada8/docs/titus-coding-timeline.md)

[Original scorecard](../results/scorecard.json) · [Prior reviews](glm53-blind-review.md) · [R2 serving profile](../results/flash-next-r2/profile.json) · [Glimmer comparison](../results/flash-next-r2/glimmer-comparison.json)

| Evidence | Code or independent controls |
| --- | --- |
| [Upsert measurements](../results/flash-next-r2/upsert.json) | [Agent patch](../patches/flash-next-r2/upsert.patch) |
| [Schema measurements](../results/flash-next-r2/checks.json) | [Agent patch](../patches/flash-next-r2/checks.patch) |
| [SQL behaviour](../results/flash-next-r2/sqlite-probes.json) | [Supplementary probes](../scripts/replay_flash_next_probes.py) |
| [Review tally](../results/flash-next-r2/review.json) | [Independent PostgreSQL checks](../results/flash-next-r2/review-controls.json) |

## Reproduce the comparison

The first command checks the recorded counters, task identities and patch digests without inference. For the other commands, follow the [replay guide](reproduce.md) to build the Docker image and create the bare sqlite-utils fixture. The probe script runs the additional SQL checks on the historical and corrected patches. The frozen grader replays production changes separately from the agent's own tests.

```bash
python3 scripts/verify_flash_next_r2.py
python3 scripts/replay_flash_next_probes.py --upstream ../sqlite-utils-fixture.git
for task in upsert checks
do
    python3 scripts/replay.py --upstream ../sqlite-utils-fixture.git \
        --task "$task" --patch "patches/flash-next-r2/$task.patch" --probe --full
done
python3 scripts/replay_upsert_order.py --upstream ../sqlite-utils-fixture.git \
    --patch patches/flash-next-r2/upsert.patch
```

The published summaries omit private transcripts, model reasoning, credentials and infrastructure logs. The verdict hash identifies the original assessment retained for comparison. The rubric is a human assessment of the final response and test evidence. The offline verifier checks recorded values and cannot decide whether a reviewer understood a race.

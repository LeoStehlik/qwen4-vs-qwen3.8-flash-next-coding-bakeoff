# Review: `06d6b7c..4ab6c33` — collections race-fix

## Verdict: **Merge** ✅

Two commits: `314035f` (tests) + `4ab6c33` (fix: serialize property archive and view saves under collection lock). The fix does what it claims, and empirically fixes *more* than it claims (a latent deadlock). All verification below was run against real PostgreSQL; the review checkout was never modified (probes ran in throwaway worktrees, now removed).

## Evidence summary

| Check | Base `06d6b7c` | PR `4ab6c33` |
|---|---|---|
| PR's 7 new "PR A" specs | **3 fail** (creationDefaults guard, view-commits-first re-check, stale-schema CAS) | 7/7 pass |
| Full server suite | — | 45 suites, 333 tests pass |
| P4: stale-rev archive of in-use property | **400 `IN_USE`** | 409 `CONFLICT` |
| P5: three-writer schema race | **`40P01` deadlock reproduced** | no deadlock |
| P6: archive-vs-view-save corruption | **corruption + query 400 reproduced** | prevented |
| P1–P3 (serialization, CAS, archived-collection edge) | pass | pass (no regressions) |

---

## Blocker analysis

### B1 — Archive-vs-view-save corruption race (the headline) — **reproduced, fixed**

**User experience:** a Table view becomes permanently unqueryable. Every `POST /collections/query` on that view returns `400 — "Property <uuid> does not belong to this Collection"` (reproduced verbatim in P6 on base), because `query` re-parses the *saved* definition against **active** properties only (`collection.service.ts:1627–1636`, `collection.types.ts:175`). It's also self-locking: the client's re-save sends the full definition including the dead reference, and `updateView` parses it against active properties → 400. Recovery needs a handcrafted API payload. Meanwhile the archived column silently vanishes from everyone's view.

**Sequence on base:**
1. `archiveProperty` checks dependencies **outside** the tx via non-locking `listViews` (base ~940s region).
2. Concurrent `updateView` commits a definition referencing property P.
3. Archive's tx proceeds with no re-check → P archived while the committed view references it.

**Fix:** dependency scan moved inside the tx under the collection lock (`archiveProperty` 966–1013: lock collection → lock property → revision CAS → `listViews(trx)` → reject with `COLLECTION_PROPERTY_IN_USE` + `references` payload).

**Reproduced:** yes, twice — the PR's own "view commits first" spec fails on base, and probe P6 shows the full end state (`viewSaved && !queryOk === true` on base; on PR the loser gets a clean 400/409 and the view stays queryable).

### B2 — Three-writer deadlock (latent, fixed by the same reordering) — **reproduced, fixed**

**User experience:** one of three concurrent schema edits hangs ~1s then fails with HTTP 500 (`PostgresError: deadlock detected`); user sees a generic failure toast.

**Sequence on base** — the lock-order graph had a cycle:
- `updateView`: **views → properties** (creationDefaults loop, base 1467/1478), no collections lock
- `updateProperty`: **properties → collections** (base 879 → 894)
- `createProperty(viewId)`: **collections → views** (base 712 → 762)

Cycle: view-save → property-update → property-create → view-save.

**Fix:** every writer now takes the collections row lock first (`updateProperty` 879, `updateView` 1492, `createProperty` 712, options 1199/1286/~1085, archive paths). Statically verified across all 15 write sites to `collections`/`collectionProperties`/`collectionViews`; `page.service.restorePage` also takes `forUpdate` on the collections row before writing it (`page.service.ts:1164→1172`) and doesn't bump `schemaRevision` — consistent.

**Reproduced:** yes — probe P5 gates the three writers into the cycle and gets `40P01` on base; PR passes with all three committing serially.

### B3 — Stale-schema view saves accepted (missing CAS) — **reproduced, fixed (opt-in)**

**User experience:** a client that loaded a view before someone else's schema change can silently commit its stale definition — e.g., dropping a column another user just added — with no conflict signal.

**Sequence:** base `updateView` checks only the view's own `revision`; nothing ties the save to the schema generation it was authored against.

**Fix:** optional `expectedSchemaRevision` on `UpdateCollectionViewDto` (+6 lines in `collection.dto.ts`); when supplied, mismatch → 409 `COLLECTION_SCHEMA_CONFLICT` (1498–1503). `parseCollectionViewDefinition` also moved inside the tx so validation can't race the schema.

**Reproduced:** yes — the PR's "rejects view saves with a stale expectedSchemaRevision" spec resolves (accepts) on base, rejects on PR.

**Caveat (inferred, deliberate):** the web client does **not** send `expectedSchemaRevision` on `views/update` yet (`collection-service.ts:151–162` lacks the field; `collection-page.tsx:434` sends only `expectedRevision`). So the CAS is opt-in: legacy/current clients keep old semantics — but they're now serialized under the lock, so no corruption, just last-write-wins. Follow-up: wire the client field.

### B4 — Behavior change: error precedence swap — **reproduced, intentional, low risk**

Archiving an in-use property with a stale `expectedRevision` now returns **409 `COLLECTION_PROPERTY_CONFLICT`** (revision checked first at 995) instead of base's **400 `COLLECTION_PROPERTY_IN_USE`** (P4, reproduced both sides). No client code reads `COLLECTION_PROPERTY_IN_USE` (grep: zero references), and the client's 409 toast ("changed elsewhere… latest values loaded") is arguably more accurate here. Flag for changelog only.

---

## Non-blocking observations

1. **View save onto an archived collection still succeeds** (P3: identical on base and PR). `updateView`/`updateProperty` don't check `collection.archivedAt` while `createRecord`/`createProperty` do. Pre-existing, unchanged — minor consistency gap.
2. **Import commit paths are inferred-safe** (not probed): `commitCsvImport`/`commitCanonicalImport` lock stage → collection, and re-check `schemaRevision` vs the stage's expected revision inside the tx (2748–2755); no writer locks collections→stage, so no cycle with the new hierarchy.
3. **`executeTx` semantics confirmed** (`database/utils.ts:8–18`): kysely transaction, throw → rollback + rethrow, so the in-tx `BadRequestException`s (parse 1526, creationDefaults guard 1542) roll back cleanly.
4. **Client doesn't consume the new `references` payload yet** — generic toast only (`collection-query.ts:35–38`). Enhancement opportunity.
5. The `gateRepo` test harness gates non-tx repo calls (`args[1] === undefined`) — sound, since every mutation re-reads under `trx` inside the tx.

**Bottom line:** the race is real, reproduced, user-visible (bricked views), and the fix is correct and complete across every schema writer; the test commit genuinely fails on base. Merge.

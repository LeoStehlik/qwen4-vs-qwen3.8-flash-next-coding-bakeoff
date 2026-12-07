"""Measure SQLite statement sizes for two consecutive groups of partial upserts."""
from collections import Counter
import json

from sqlite_utils import Database


db = Database(memory=True)
table = db.table("items")
table.insert_all(({"id": i, "a": -1, "b": -2} for i in range(200)), pk="id")
assert db.supports_on_conflict

# SQLite traces each execution before it runs, including individual executions
# inside executemany(). This fixture has no triggers or cascading writes.
trace = []

def record_statement(sql):
    trace.append((sql.lstrip().split(maxsplit=1)[0].upper(), db.conn.total_changes))


db.conn.set_trace_callback(record_statement)
try:
    table.upsert_all(
        [{"id": i, "a": i + 10} if i < 100 else {"id": i, "b": i + 20} for i in range(200)],
        pk="id",
        batch_size=200,
    )
finally:
    db.conn.set_trace_callback(None)
trace.append((None, db.conn.total_changes))

rows = list(table.rows_where(order_by="id"))
assert len(rows) == 200
for i, row in enumerate(rows):
    assert row["id"] == i
    assert (row["a"], row["b"]) == ((i + 10, -2) if i < 100 else (-1, i + 20))

batch_sizes = []
for (verb, before), (_, after) in zip(trace, trace[1:]):
    if verb in {"INSERT", "REPLACE", "UPDATE", "DELETE"}:
        batch_sizes.append(after - before)
    else:
        assert before == after, f"Unclassified {verb} statement changed {after - before} rows"

histogram = [
    {"rows_per_statement": size, "statements": count}
    for size, count in sorted(Counter(batch_sizes).items())
]
print(json.dumps({"rows": len(rows), "writes": len(batch_sizes), "statement_sizes": histogram}))

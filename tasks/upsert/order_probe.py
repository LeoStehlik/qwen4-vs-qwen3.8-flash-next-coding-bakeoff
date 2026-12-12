"""Supplemental SQLite ordering diagnostic, independent of the frozen score."""
import json

from sqlite_utils import Database


def observe(records, sequential, trigger=True):
    db = Database(memory=True)
    table = db.table("items")
    table.insert({"id": 1, "a": 0, "b": 0}, pk="id")
    db.conn.executescript("""
        CREATE TABLE history (id INTEGER, a INTEGER, b INTEGER);
        CREATE TRIGGER record_updates AFTER UPDATE ON items
        BEGIN
            INSERT INTO history VALUES (NEW.id, NEW.a, NEW.b);
        END;
    """)
    if not trigger:
        db.conn.execute("DROP TRIGGER record_updates")
    if sequential:
        for record in records:
            table.upsert(record, pk="id")
    else:
        table.upsert_all(iter(records), pk="id", batch_size=100)
    result = {
        "final": list(db.conn.execute("SELECT id, a, b FROM items")),
        "updates": list(db.conn.execute("SELECT * FROM history ORDER BY rowid")),
    }
    db.conn.close()
    return result


# The second case uses an INTEGER PRIMARY KEY. SQLite resolves "1" and 1
# to the same row even though they are distinct keys in a Python dictionary.
observations = {}
for name, key in [("same_key", 1), ("integer_affinity", "1")]:
    records = [
        {"id": 1, "a": 1},
        {"id": key, "a": 2, "b": 2},
        {"id": 1, "a": 3},
    ]
    reference = observe(records, True)
    assert reference["updates"] == [(1, 1, 0), (1, 2, 2), (1, 3, 2)]
    actual = observe(records, False)
    assert actual["final"] == observe(records, False, trigger=False)["final"]
    observations[name] = {"sequential": reference, "bulk": actual}
print(json.dumps(observations, indent=2))

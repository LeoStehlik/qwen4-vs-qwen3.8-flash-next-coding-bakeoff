#!/usr/bin/env python3
"""Reproduce the additional SQLite checks against the installed sqlite-utils candidate.

Run in the isolated coding benchmark environment with Python 3.11 or later.
The benchmark supplies the candidate. This script uses only in-memory databases.
By default the exit status reports correctness. With --compare it reports whether
the current behavior reproduces a recorded run, including its failures.
"""
import argparse
from contextlib import closing
import json
from pathlib import Path
import random
import sqlite3
import sys


def cases():
    tiny = [{"id": i, "a" if i in (0, 5) else "b": i + 10} for i in range(6)]
    for batch in (3, 6):
        for limit in (6, 7, 8, 33):
            yield f"tiny-{batch}-{limit}", tiny, batch, limit
    for k in range(8):
        rng = random.Random(8743 + k)
        rows = []
        for block in range(8):
            keys = rng.choice(["ab", "bc", "c", "ac", "a", "cab"])
            for j in range(rng.choice([1, 4, 8, 13])):
                row = {"id": rng.randrange(9)}
                row.update({key: rng.choice([j + block, None, block - 1]) for key in keys})
                rows.append(row)
        for batch in (7, 19, len(rows)):
            for limit in (9, 18, 40, 999):
                yield f"mixed-{k}-{batch}-{limit}", rows, batch, limit


def database():
    from sqlite_utils import Database
    db = Database(memory=True)
    if not db.supports_on_conflict:
        db.conn.close()
        raise RuntimeError("The benchmark requires SQLite ON CONFLICT support")
    return db


def configure(c, limit):
    option = sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER
    if limit is not None:
        c.setlimit(option, limit)
        if c.getlimit(option) != limit:
            raise RuntimeError(f"Unable to set SQLite variable limit to {limit}")
    return c.getlimit(option)


def trace(rows, batch, limit):
    db = database()
    with closing(db.conn) as c:
        initial = [(i, i, -i, 7) for i in range(6)]
        c.executescript("""
            CREATE TABLE t(id INTEGER PRIMARY KEY, a INTEGER DEFAULT -1,
                           b INTEGER DEFAULT -2, c INTEGER DEFAULT -3);
            CREATE TABLE trace(id INTEGER, a INTEGER, b INTEGER, c INTEGER);
        """)
        with c:
            c.executemany("INSERT INTO t VALUES(?,?,?,?)", initial)
        for event in ("INSERT", "UPDATE"):
            c.execute(f"""CREATE TRIGGER record{event} AFTER {event} ON t
                          BEGIN INSERT INTO trace VALUES(NEW.id, NEW.a, NEW.b, NEW.c); END""")
        configure(c, limit)
        # A sequential reference includes every intermediate value. Only assign
        # a field if supplied, even when its value is an explicit null.
        state = {i: [a, b, d] for i, a, b, d in initial}
        expected = []
        for row in rows:
            values = state.setdefault(row["id"], [-1, -2, -3])
            for j, key in enumerate("abc"):
                if key in row:
                    values[j] = row[key]
            expected.append((row["id"], *values))
        try:
            db["t"].upsert_all(iter(rows), pk="id", batch_size=batch)
        except Exception as exc:
            return {"error": type(exc).__name__, "payload": False, "trace": False}
        final = list(map(tuple, c.execute("SELECT * FROM t ORDER BY id")))
        log = list(map(tuple, c.execute("SELECT * FROM trace ORDER BY rowid")))
        first = next((i for i, (x, y) in enumerate(zip(log, expected)) if x != y), None)
        return {
            "payload": final == [(i, *state[i]) for i in sorted(state)],
            "trace": log == expected, "writes": len(log), "expected": len(expected),
            "first_bad": first,
        }


def revisions(n, width, batch, limit):
    db = database()
    with closing(db.conn) as c:
        names = [f"x{i}" for i in range(width - 1)]
        c.execute("CREATE TABLE t(id INTEGER PRIMARY KEY, rev INTEGER NOT NULL DEFAULT 0, "
                  + ", ".join(names) + ")")
        with c:
            c.executemany("INSERT INTO t(id) VALUES (?)", ((i,) for i in range(n)))
            c.executescript("""CREATE TRIGGER revision AFTER UPDATE OF x0 ON t
                BEGIN UPDATE t SET rev=OLD.rev+1 WHERE id=NEW.id; END;""")
        active = configure(c, limit)

        def feed():
            for i in range(n):
                keys = names[:1] if i in (0, n - 1) else names
                yield {"id": i, **dict.fromkeys(keys, i + 1)}

        db["t"].upsert_all(feed(), pk="id", batch_size=batch)
        actual = list(map(tuple, c.execute("SELECT * FROM t ORDER BY id")))
        bad = [[x[0], x[1]] for x in actual if x[1] != 1]
        good = len(actual) == n and all(
            (x[0], *x[2:]) == (row["id"], *(row.get(k) for k in names))
            for row, x in zip(feed(), actual, strict=True))
        return dict(rows=n, width=width, batch=batch, limit=active,
                    bad_revisions=bad, payload_ok=good)


def check_rollback():
    """Observe physical callbacks as well as transactional database effects."""
    db = database()
    with closing(db.conn) as c:
        c.executescript("""
            CREATE TABLE t(id INTEGER PRIMARY KEY, a INTEGER, b INTEGER);
            CREATE TABLE untouched(id INTEGER PRIMARY KEY);
        """)
        with c:
            c.executemany("INSERT INTO t (id) VALUES(?)", ((i,) for i in range(6)))
        physical = []
        c.create_function("observe", 1, physical.append)
        c.executescript("""
            CREATE TRIGGER log_update AFTER UPDATE ON t
            BEGIN SELECT observe(NEW.id); END;
        """)
        with db.atomic():
            c.execute("INSERT INTO untouched VALUES (27)")
            configure(c, 2)
            try:
                db["t"].upsert_all([{"id": 0, "a": 0}, {"id": 1, "a": 1, "b": 1}],
                                   pk="id", batch_size=2)
            except sqlite3.OperationalError as exc:
                if "too many SQL variables" not in str(exc):
                    raise
            else:
                raise RuntimeError("Unexpected success for an oversized single row")
            if not c.in_transaction or c.execute(
                    "SELECT count(*) FROM t WHERE a IS NOT NULL OR b IS NOT NULL").fetchone()[0]:
                raise RuntimeError("Failed batch left partial state or ended caller transaction")
        if tuple(c.execute("SELECT id FROM untouched").fetchone() or ()) != (27,):
            raise RuntimeError("Caller write lost")
        physical.clear()
        configure(c, 6)
        _, rows, _, _ = next(cases())
        db["t"].upsert_all(rows, pk="id", batch_size=6)
        if physical != list(range(6)):
            raise RuntimeError("Update callbacks out of order or repeated")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", type=Path, help="numeric upsert receipt to reproduce")
    parser.add_argument("--check-rollback", action="store_true", help="check the repaired fallback")
    args = parser.parse_args()
    if args.check_rollback:
        check_rollback()
    probes = {key: trace(rows, batch, limit) for key, rows, batch, limit in cases()}
    if len(probes) != 104:
        raise RuntimeError("Incomplete write-order matrix")
    tests = [(100, 11, 100, 1078), (100, 11, 100, 1077), (100, 11, 100, 999),
             (100, 11, 50, 999), (499, 503, 499, None), (499, 504, 499, None),
             (499, 504, 200, None)]
    revs = [revisions(*case) for case in tests]
    data = {"sqlite": sqlite3.sqlite_version, "probes": probes, "revisions": revs}
    print(json.dumps(data))
    payload = sum(v["payload"] for v in probes.values())
    order = sum(v["trace"] for v in probes.values())
    good = sum(r["payload_ok"] and not r["bad_revisions"] for r in revs)
    print(f"Values {payload}/104, write trace {order}/104, revisions {good}/7", file=sys.stderr)
    if args.compare:
        reference = json.loads(args.compare.read_bytes())
        differences = [k for k in data if data[k] != reference[k]]
        if differences:
            sys.exit("Different fields in reproduction: " + ", ".join(differences))
        print("Reproduced recorded results.", file=sys.stderr)
    elif (payload, order, good) != (104, 104, 7):
        sys.exit(1)


if __name__ == "__main__":
    main()

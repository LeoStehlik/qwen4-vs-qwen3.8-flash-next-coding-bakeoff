"""Count SQL writes across batch boundaries and audit retries at SQLite limits.

Extra diagnostic only. The original ticket, fixture, and score remain frozen.
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


MODELS = ("unmodified", "flash-next-r2", "glimmer-r5", "qwen4-r2")
SIZES = (99, 100, 101, 200)


def measure(size):
    from sqlite_utils import Database

    db = Database(memory=True)
    try:
        table = db.table("items")
        table.insert_all(({"id": i, "a": -1, "b": -2} for i in range(200)), pk="id")
        if not db.supports_on_conflict:
            raise RuntimeError("The diagnostic expects native upsert support")
        records = [{"id": i, "a": i + 10} if i < 100 else {"id": i, "b": i + 20}
                   for i in range(200)]
        writes = []
        trace = []

        def observe(sql):
            trace.append((sql.lstrip().split(maxsplit=1)[0].upper(), db.conn.total_changes))

        db.conn.set_trace_callback(observe)
        try:
            table.upsert_all(iter(records), pk="id", batch_size=size)
        finally:
            db.conn.set_trace_callback(None)
        trace.append((None, db.conn.total_changes))
        for (verb, before), (_, after) in zip(trace, trace[1:]):
            if verb in {"INSERT", "UPDATE", "REPLACE", "DELETE"}:
                writes.append(after - before)
            elif after != before:
                raise ValueError(f"Unclassified write via {verb}")
        actual = list(table.rows_where(order_by="id"))
        expected = [{"id": i, "a": row.get("a", -1), "b": row.get("b", -2)}
                    for i, row in enumerate(records)]
        if len(actual) != 200:
            raise ValueError(f"Expected 200 rows, got {len(actual)}")
        return {
            "correct": sum(a == b for a, b in zip(actual, expected)),
            "writes": len(writes),
            "statement_sizes": [{"rows_per_statement": n, "statements": c}
                                for n, c in sorted(Counter(writes).items())],
        }
    finally:
        db.conn.close()


def retry(variable_limit):
    """Catch double execution during recursive retries, even when final rows match."""
    import sqlite3
    from sqlite_utils import Database

    db = Database(memory=True)
    try:
        table = db.table("items")
        table.insert_all([{"id": i, "a": -1, "b": -2} for i in range(6)], pk="id")
        if not db.supports_on_conflict:
            raise RuntimeError("The diagnostic expects native upsert support")
        db.conn.executescript("""
            CREATE TABLE seen (row_id INTEGER);
            CREATE TRIGGER after_item AFTER UPDATE ON items
            BEGIN
                INSERT INTO seen VALUES (NEW.id);
            END;
        """)
        if variable_limit is not None:
            db.conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, variable_limit)
        records = [{"id": i, "a" if i in (0, 5) else "b": 10 + i} for i in range(6)]
        table.upsert_all(iter(records), pk="id", batch_size=6)
        changes = [r[0] for r in db.conn.execute("SELECT row_id FROM seen ORDER BY rowid")]
        expected = [(i, r.get("a", -1), r.get("b", -2)) for i, r in enumerate(records)]
        actual = [tuple(r) for r in db.conn.execute("SELECT id, a, b FROM items ORDER BY id")]
        return {"updates": changes, "correct_final_values": actual == expected}
    finally:
        db.conn.close()


def wider_middle(nrows, width, limit=None):
    """Count AFTER UPDATE events across a narrow, wide, narrow sequence."""
    import sqlite3
    from sqlite_utils import Database

    db = Database(memory=True)
    try:
        cols = ["v" + str(i) for i in range(1, width)]
        db.conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, " + ", ".join(cols) + ")")
        with db.conn:
            db.conn.executemany("INSERT INTO items(id) VALUES (?)", ((i,) for i in range(nrows)))
        if not db.supports_on_conflict:
            raise RuntimeError("The diagnostic expects native upsert support")
        db.conn.executescript("""
            CREATE TABLE seen (row_id INTEGER);
            CREATE TRIGGER after_item AFTER UPDATE ON items
            BEGIN
                INSERT INTO seen VALUES (NEW.id);
            END;
        """)
        if limit is not None:
            db.conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, limit)
        applied = db.conn.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER)

        def rows():
            for i in range(nrows):
                use = cols[:1] if i in (0, nrows - 1) else cols
                yield {"id": i, **dict.fromkeys(use, i + 10)}

        db["items"].upsert_all(rows(), pk="id", batch_size=nrows)
        observed = [r[0] for r in db.conn.execute("SELECT row_id FROM seen ORDER BY rowid")]
        actual = db.conn.execute("SELECT * FROM items ORDER BY id")
        values_ok = all(tuple(row) == (e["id"],) + tuple(e.get(c) for c in cols)
                        for row, e in zip(actual, rows()))
        count = db.conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
        return {
            "rows": nrows, "width": width, "limit": applied,
            "middle_parameters": (nrows - 2) * width, "trigger_count": len(observed),
            "repeated_ids": [i for i, n in Counter(observed).items() if n > 1],
            "matched_order": observed == list(range(nrows)),
            "correct_final_values": values_ok and count == nrows,
        }
    finally:
        db.conn.close()


def run(args, model):
    from replay import CARD, ROOT, apply_files, check, snapshot
    from verify_flash_next_r2 import read, sha

    base = CARD["tasks"]["upsert"]["base"]
    with tempfile.TemporaryDirectory() as temp:
        checkout = Path(temp) / "checkout"
        snapshot(args.upstream, base, checkout)
        if model != "unmodified":
            record = read(ROOT / "results" / model / "upsert.json")
            patch = ROOT / "patches" / model / "upsert.patch"
            check("same source", record["run"]["base"], base)
            check("patch", sha(patch.read_bytes()), record["run"]["patch_sha256"])
            apply_files(checkout, model, "upsert", "sqlite_utils")
        cases = json.loads(subprocess.check_output([
            "docker", "run", "--rm", "--network", "none", "--cpus", "1",
            "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp",
            "-e", "PYTHONPATH=/work:/tmp/pkg", "-v", f"{checkout}:/work", "-w", "/work",
            "-v", f"{Path(__file__).resolve()}:/probe.py:ro", args.image, "sh", "-ec",
            "python -m pip install -q --no-index --no-build-isolation --no-deps"
            " --target /tmp/pkg . >&2 && python /probe.py --inside",
        ], text=True))
    if model == "unmodified":
        return {"base": base, **cases}
    check("identical 200-row control", cases["batch_size"]["200"], record["shapes"]["two_runs"])
    return {"production_sha256": record["production_sha256"], **cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--image", default="qwen-coding-replay:20261204")
    parser.add_argument("--model", choices=MODELS)
    args = parser.parse_args()
    models = (args.model,) if args.model else MODELS
    print(json.dumps({model: run(args, model) for model in models}, indent=2))


if __name__ == "__main__":
    if sys.argv[1:] == ["--inside"]:
        print(json.dumps({"batch_size": {size: measure(size) for size in SIZES},
                          "stock": retry(None), "six_variables": retry(6),
                          "limit_999": wider_middle(100, 11, 999),
                          "limit_1077": wider_middle(100, 11, 1077),
                          "limit_1078": wider_middle(100, 11, 1078),
                          "stock_503": wider_middle(499, 503),
                          "stock_wide": wider_middle(499, 504)}))
    else:
        main()

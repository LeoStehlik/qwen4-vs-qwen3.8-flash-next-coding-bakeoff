"""Replay supplementary SQL diagnostics on both Flash-Next patches.

The frozen acceptance grader is separate. This script checks the statement shapes,
source spans and round trips reported in docs/flash-next-r2.md.
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile


def batch(db, shape):
    table = db.table("items")
    table.insert_all(({"id": i, "a": -1, "b": -2} for i in range(200)), pk="id")
    # sqlite-utils probes support with two writes. Run those before tracing this batch.
    if not db.supports_on_conflict:
        raise RuntimeError("The diagnostic expects native upsert support")
    records = []
    for i in range(200):
        if (shape == "two_runs" and i >= 100) or (shape == "alternating_fields" and i % 2):
            record = {"id": i, "b": i + 20}
        elif shape == "same_fields_reordered" and i % 2:
            record = {"a": i + 10, "id": i}
        else:
            record = {"id": i, "a": i + 10}
        records.append(record)

    trace = []
    db.conn.set_trace_callback(lambda s: trace.append(
        (s.lstrip().split(maxsplit=1)[0].upper(), db.conn.total_changes)))
    try:
        table.upsert_all(iter(records), pk="id", batch_size=200)
    finally:
        db.conn.set_trace_callback(None)
    trace.append((None, db.conn.total_changes))
    sizes = []
    for (verb, before), (_, after) in zip(trace, trace[1:]):
        if verb in {"INSERT", "UPDATE", "REPLACE", "DELETE"}:
            sizes.append(after - before)
        elif before != after:
            raise ValueError(f"Unclassified write via {verb}")
    actual = list(table.rows_where(order_by="id"))
    expected = [{"id": i, "a": r.get("a", -1), "b": r.get("b", -2)}
                for i, r in enumerate(records)]
    if len(actual) != 200:
        raise ValueError(f"Expected 200 rows, got {len(actual)}")
    return dict(correct=sum(x == y for x, y in zip(actual, expected)), writes=len(sizes),
                statement_sizes=[dict(rows_per_statement=n, statements=c)
                                 for n, c in sorted(Counter(sizes).items())])


def diagnostics(db):
    result = {}
    db.execute("""CREATE TABLE t(s TEXT DEFAULT 'CHECK(fake)' /* CHECK(fake) */,
               n INTEGER constraint ok check /* note ) */ (n >= length(')')))""")
    t = db["t"]
    result["fragments"] = [dict(sql=q.sql, expr=q.check, src=t.schema[q.start:q.end])
                           for q in t.checks]
    db.execute("drop table t")
    db.execute("create table t(v int check(v>0 -- last line\n))")
    try:
        db["t"].transform()
    except sqlite3.OperationalError as exc:
        result["rebuild_error"] = f"{type(exc).__name__} {exc}"
        return result
    result["table"] = db["t"].schema
    try:
        db.execute("insert into t values(-1)")
        result["rejects_negative"] = False
    except sqlite3.IntegrityError:
        result["rejects_negative"] = True
    return result


def repeat_drop(db, drop):
    db.execute("CREATE TABLE t(/*before_a*/ a text /*after_a*/, "
               "/*before_b*/ b int /*after_b*/, /*before_c*/ c int /*after_c*/)")
    t = db["t"]
    t.transform(rename={"a": "title"}, column_order=("b", "a", "c"), drop={"c"})
    first = t.schema
    t.transform(drop={drop})
    sql = t.schema
    owner, column = ("a", "title") if drop == "b" else ("b", "b")
    expected = ["before_" + owner, "after_" + owner]
    found = [m + "_" + c for c in "abc" for m in ("before", "after") if m + "_" + c in sql]
    valid = expected == found and sql.find(expected[0]) < sql.find(f'"{column}"') < sql.find(expected[1])
    return dict(drop=drop, valid=valid, first=first, second=sql, expected=expected, found=found)


def inside(task):
    from sqlite_utils import Database

    def run(probe, *args):
        db = Database(memory=True)
        try:
            return probe(db, *args)
        finally:
            db.conn.close()

    if task == "upsert":
        shapes = ("same_fields", "same_fields_reordered", "two_runs", "alternating_fields")
        return {s: run(batch, s) for s in shapes}
    return dict(sources=run(diagnostics), drops={k: run(repeat_drop, k) for k in ("b", "title")})


def main():
    from replay import CARD, ROOT, apply_files, check, snapshot

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", required=True, type=Path)
    parser.add_argument("--image", default="qwen-coding-replay:20261204")
    args = parser.parse_args()
    saved = ROOT / "results" / "flash-next-r2"
    probes = json.loads((saved / "sqlite-probes.json").read_text())
    extra = json.loads((saved / "checks.json").read_text())["comment_probe"]
    for arm, key in (("flash-next-2p", "historical"), ("flash-next-r2", "corrected")):
        for task in ("upsert", "checks"):
            with tempfile.TemporaryDirectory() as temp:
                tree = Path(temp) / "checkout"
                snapshot(args.upstream, CARD["tasks"][task]["base"], tree)
                apply_files(tree, arm, task, "sqlite_utils")
                got = json.loads(subprocess.check_output([
                    "docker", "run", "--rm", "--network", "none",
                    "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp",
                    "-e", "PYTHONPATH=/work:/tmp/pkg", "-v", f"{tree}:/work", "-w", "/work",
                    "-v", f"{Path(__file__).resolve()}:/probe.py:ro", args.image, "sh", "-ec",
                    "python -m pip install -q --no-index --no-build-isolation --no-deps"
                    " --target /tmp/pkg . >&2 && python /probe.py --inside " + task,
                ], text=True))
                if task == "upsert":
                    check("batch sizes", got, probes[task][key]["cases"])
                else:
                    source = dict(probes[task][key])
                    source.pop("patch_sha256")
                    check("source and enforcement", got["sources"], source)
                    for column in ("b", "title"):
                        check("comment ownership", got["drops"][column], extra[key][column])
                print(arm, task, "reproduced", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--inside":
        print(json.dumps(inside(sys.argv[2])))
    else:
        main()

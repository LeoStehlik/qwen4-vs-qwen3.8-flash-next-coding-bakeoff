"""Rebuild every table in the December 25 Glimmer report without loading a model."""
from __future__ import annotations

import argparse
from contextlib import redirect_stdout
import io
import re
from datetime import datetime
from pathlib import Path

from compare_strata import clock, table
from glimmer_quality_report import report, read, require, RAW
from replay_glimmer_r6 import source_for
from verify_flash_next_r2 import sha

ROOT = RAW.parents[2]
DOC = ROOT / "docs/glimmer-r5-r6.md"
LABELS = {"old5": "R5 original", "old6": "R6 original", "g5": "R5 repeat",
          "g6": "R6 repeat", "truth": "R6 native", "long": "R6 262K", "pack": "R6 sampling"}
TASKS = {"upsert": "Upserts", "checks": "Schema", "review": "Review"}


def run(key, task):
    if key == "g6" and task != "upsert":
        key = "g6c"
    return read(RAW / f"runs/{key}-{task}.json")


def fixture(kind, arm):
    rows = {}
    for direction in ("fwd", "rev"):
        raw = read(RAW.parent / f"decoder/{kind}-{arm}-{direction}.json")
        require(raw["reverse"] == (direction == "rev"), "run order")
        require(bool(raw.get("branch_drafts")) == (arm == "pair"), "draft policy")
        require(bool(raw.get("context_drafts")) == (arm in ("pair", "ctx")), "width policy")
        for r in raw["runs"]:
            label = r["label"]
            if kind == "held" and (label.startswith(("write-", "rewrite-")) or
                                   label.endswith(("-prime", "-plain"))):
                continue
            if kind == "handoff":
                require(r["grade"]["correct"], "incorrect synthetic tool answer")
            require((direction, label) not in rows, "duplicate task")
            rows[direction, label] = r
    n = sum(r["tokens"] for r in rows.values())
    require((len(rows), n) == ((24, 12288) if kind == "held" else (6, 7666)), "suite size")
    d = sum(r["decode_ms"] for r in rows.values()) / 1000
    seconds = sum(r["wall_s"] for r in rows.values()) / 2
    hashes = {k: (r["prompt_sha256"], r["sha256"], r["tokens"]) for k, r in rows.items()}
    return hashes, d / 2, n / d, seconds


def speed():
    rows = []
    held, tool = {}, {}
    for arm, name in (("std", "R5"), ("cpu", "Sampler only"), ("ctx", "Sampler + adaptive width"),
                      ("pair", "Sampler + adaptive width + second path")):
        held[arm] = fixture("held", arm)
        require(held[arm][0] == held["std"][0], "reasoning outputs differ")
        _, seconds, rate, _ = held[arm]
        if arm != "cpu":
            tool[arm] = fixture("handoff", arm)
            require(tool[arm][0] == tool["std"][0], "tool outputs differ")
            _, _, tool_rate, elapsed = tool[arm]
        rows.append((name, f"{rate:.2f}", f"{seconds:.2f}",
                     "—" if arm == "cpu" else f"{tool_rate:.2f}",
                     "—" if arm == "cpu" else f"{elapsed:.2f}"))
    return table(["Worker", "Reasoning tok/s", "Decode s", "Tool tok/s", "Tool elapsed s"], rows)


def combined(keys):
    return [run(k, t) for k in keys for t in TASKS]


def seconds(rs):
    return sum(r["seconds"] for r in rs)


def count(rs, field):
    return sum(r["stats"][field] for r in rs)


def score(r):
    a = r["grade"]["acceptance"]
    return f"{a['passed']}/{a['total']}"


def delta(x):
    return ("+" if x >= 0 else "−") + f"{abs(x):.1f}"


def elapsed():
    rows = []
    for trial, five, six in (("Original", "old5", "old6"), ("Repeat", "g5", "g6")):
        a, b = combined([five]), combined([six])
        for name, group in (("upserts", [0]), ("schema", [1]), ("coding", [0, 1]),
                            ("review", [2]), ("all three", [0, 1, 2])):
            x, y = [a[j] for j in group], [b[j] for j in group]
            rows.append((trial + " " + name, f"{count(x,'tokens'):,}", f"{count(y,'tokens'):,}",
                         clock(seconds(x)), clock(seconds(y)), delta(seconds(y) - seconds(x))))
    return table(["Attempt", "R5 tokens", "R6 tokens", "R5 time", "R6 time", "R6 − R5, s"], rows)


def time_budget():
    rows = []
    for name, a, b in (("Original coding", combined(["old5"])[:2], combined(["old6"])[:2]),
                       ("Original review", [run("old5", "review")], [run("old6", "review")]),
                       ("Repeat upserts", [run("g5", "upsert")], [run("g6", "upsert")])):
        extra = count(b, "tokens") - count(a, "tokens")
        rate = count(b, "tokens") / count(b, "decode_s")
        cost = extra / rate
        decode = count(b, "decode_s") - count(a, "decode_s")
        prefill = count(b, "prefill_s") - count(a, "prefill_s")
        total = seconds(b) - seconds(a)
        rows.append((name, f"{extra:+,}", delta(decode-cost), delta(cost), delta(decode),
                     delta(prefill), delta(total-decode-prefill), delta(total)))
    return table(["Workload", "Extra tokens", "Rate estimate", "Token cost estimate", "Decode",
                  "Read", "Other", "Total"], rows)


def traces():
    rows = []
    for task, path in (("Upserts", "paired/upsert"), ("Schema", "paired/checks"),
                       ("Blind review", "paired/review"), ("Failed upserts", "failing-replay")):
        turns = read(RAW / f"{path}.json")["turns"]
        n = sum(r["r6"]["tokens"] for r in turns)
        agent = sum(r["r6"]["tokens"] for r in turns if r["group"] == "agent")
        wins = sum(r["r6"]["branch_wins"] for r in turns)
        forks = sum(r["r6"]["branches"] for r in turns)
        diff = sum(r["r5"]["output_sha"] != r["r6"]["output_sha"] for r in turns)
        rows.append((task, len(turns), f"{n:,}", f"{agent:,}", f"{wins:,}/{forks:,}", diff))
    return table(["Replay", "Requests", "All output IDs", "Agent IDs", "Alternate wins", "Changed replies"], rows)


def submissions():
    rows = []
    for k, name in [*LABELS.items(), ("prove", "R6 extra instruction")]:
        up = run(k, "upsert")
        cases = up["probes"].values()
        rev = sum(r["payload_ok"] and not r["bad_revisions"] for r in up["revisions"])
        shapes = up["shape"]["two_runs"]["statement_sizes"]
        sql = " + ".join(f"{r['statements']} × {r['rows_per_statement']}" for r in shapes)
        schema = rebuild = "—"
        if k != "prove":
            other = run(k, "checks")
            schema = score(other)
            rebuild = f"{sum(other['routine'].values())}/2"
        rows.append((name, score(up), sql, f"{sum(v['payload'] for v in cases)}/104",
                     f"{sum(v['trace'] for v in cases)}/104", f"{rev}/7", schema, rebuild))
    return table(["Attempt", "Upserts", "SQL × rows", "Final rows", "Write order", "Revisions",
                  "Schema", "Rebuild"], rows)


def reviews():
    grades = read(RAW / "review-grades.json")["grades"]
    rows = []
    for k, name in LABELS.items():
        r = run(k, "review")
        a = grades[r["trial"]]
        found = sum(z in ("inferred", "reproduced") for z in a["targets"].values())
        locks = sum(a["targets"][z] in ("inferred", "reproduced") for z in ("view_cell","option_cell"))
        rows.append((name, a["decision"].title(), f"{found}/4", f"{locks}/2",
                     len(a["tracked_extras"]), f"{r['stats']['tokens']:,}", clock(r["seconds"])))
    return table(["Review", "Decision", "Targets", "Deadlocks", "Other findings", "Tokens", "Time"], rows)


def timeline():
    rows = []
    for p in (RAW / "runs").glob("*.json"):
        r = read(p)
        key, task, s = r["trial"], r["task"], r["stats"]
        start = datetime.fromisoformat(r["dates"]["start_utc"]).strftime("%d %H:%M:%S")
        thermal = r.get("thermal")
        pauses = f"{thermal['paused_s']:.1f}" if thermal else "—"
        rows.append((start, f"[{key}](../results/glimmer-r6/raw/runs/{p.name})", TASKS[task],
                     clock(r["seconds"]), f"{s['tokens']:,}", f"{s['reasoning']:,}", s["calls"], s["tools"], pauses))
    return table(["Dec UTC", "Run", "Task", "Time", "Tokens", "Reasoning", "Calls", "Tools", "Pause s"],
                 sorted(rows))


def maintenance():
    folder = RAW.parent / "maintenance"
    a, b = [read(folder / f"{x}.json") for x in ("before", "after")]
    p, q = [read(folder / f"parser-{x}.json") for x in ("original", "maintenance")]
    require([(r["schema"], r["input"], r["want"]) for r in p] ==
            [(r["schema"], r["input"], r["want"]) for r in q] and len(p) == 28, "parser inputs")
    def right(rows):
        return sum(type(r["want"]) == type(r["output"]) and r["want"] == r["output"] for r in rows)
    return table(["CPU fixture", "Installed R5", "Maintenance copy"], [
        ("Schema and value correct", f"{right(p)}/28", f"{right(q)}/28"),
        ("Source fragments preserved", f"{a['unchanged']}/32", f"{b['unchanged']}/32"),
        ("Nonfinite argument tests", f"{a['numbers_correct']}/6", f"{b['numbers_correct']}/6"),
        ("DFlash-2 loaded", a["drafter_loaded"], b["drafter_loaded"]),
        ("No assistant", a["drafter_off"], b["drafter_off"])])


def verify_inputs():
    with redirect_stdout(io.StringIO()):
        totals = report(RAW)
    require(totals == {"requests": 222, "tokens": 132045, "agent": 124833, "alternate": 3947}, "totals")
    for path in (RAW / "runs").glob("*.json"):
        r = read(path)
        key = r["task"]
        ticket = "pr189-review" if key == "review" else key
        prompt = (ROOT / "tasks" / ticket / "prompt.txt").read_bytes()
        if key != "review":
            source_for(r)
            prompt = prompt.strip()
        require(sha(prompt) == r["spec"]["prompt_sha256"], "changed prompt")
    folder = RAW.parent / "maintenance"
    a, b = [read(folder / f"logits-{x}.json") for x in ("r4", "r5")]
    require(a == b and len(b) == 8, "R4/R5 precision controls")
    require(sum(o["positions"] - o["top1"] for o in b) == 93, "precision changes")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true", help="Compare generated tables with the article.")
    args = cli.parse_args()
    verify_inputs()
    tables = [elapsed(), time_budget(), speed(), traces(), submissions(), reviews(), maintenance(), timeline()]
    if args.check:
        found = re.findall(r"^(?:\|[^\n]*\n)+", DOC.read_text(encoding="utf-8"), flags=re.M)
        require([t.strip() for t in found] == tables, "report tables differ from saved evidence")
        print(f"Checked all {len(tables)} tables, 23 agent sessions and 222 replayed requests.")
    else:
        print("\n\n".join(tables))


if __name__ == "__main__":
    main()

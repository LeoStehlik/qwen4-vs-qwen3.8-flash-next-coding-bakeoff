"""Rebuild the December 23 comparison tables from the published results.

Run without arguments for all tables, or with --check to verify the report.
The replay tools separately check patches, engine records and SQL behaviour.
"""
import argparse
from datetime import datetime
import json
from math import floor
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs/glimmer-r5-qwen4-r2.md"
MODELS = {
    "glimmer-r5": "Glimmer R5",
    "qwen4-r2": "Qwen4 R2",
    "flash-next-r2": "Flash-Next 2P R2",
}
TASKS = {"upsert": "Upserts", "checks": "Schema", "review": "Review"}


def table(columns, rows):
    def row(xs):
        cells = [str(x) for x in xs]
        if len(cells) != len(columns) or any("|" in x or "\n" in x for x in cells):
            raise ValueError(f"Bad Markdown row in {columns}: {cells}")
        return "| " + " | ".join(cells) + " |"

    return "\n".join([row(columns), row(["---"] * len(columns))] + [row(r) for r in rows])


def clock(seconds):
    if seconds is None:
        return "–"
    hours, remainder = divmod(floor(seconds + 0.5), 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours}h{minutes:02d}m{seconds:02d}s"
    return f"{minutes}m{seconds:02d}s"


def load(model, task):
    return json.loads((ROOT / "results" / model / (task + ".json")).read_text())


def elapsed(result):
    run = result["run"]
    return run["charged_s"] if "charged_s" in run else run["elapsed_s"]


def score(result):
    if "rubric" in result:
        review = result["rubric"]
        return review["verdict"] + (", correct" if review["correct"] else ", wrong")
    acceptance = result["grade"]["acceptance"]
    return f"{acceptance['passed']}/{acceptance['total']}"


def sizes(result, key):
    return " + ".join(
        f"{s['statements']} × {s['rows_per_statement']}"
        for s in result["shapes"][key]["statement_sizes"]
    )


def first_pass(result):
    passed = [
        r["elapsed_s"] for r in result["snapshots"]
        if r["acceptance"] == result["grade"]["acceptance"]["total"]
        and r["regression"] == result["grade"]["regression"]["total"]
    ]
    return clock(min(passed)) if passed else "None"


def build_tables():
    boundaries = load("", "batch-boundaries")
    headers = {
        "summary": ("Build", "SQLite", "Coding time", "Coding tokens", "Review", "All three", "Total generated"),
        "handoffs": ("Build", "Task", "Start UTC", "Outcome", "Elapsed", "Generated", "Calls", "Tools"),
        "iterations": ("Build", "Task", "First code edit", "First green sample", "Elapsed", "Final"),
        "regressions": ("Build", "Task", "Regression", "Full pass", "Fail", "Skip", "Agent tests"),
        "shapes": ("Build", "Same keys", "Reordered keys", "Two groups", "Alternating", "Order"),
        "boundaries": ("Build", "99", "100", "101", "200"),
        "retries": ("Build", "1,078 limit", "1,077 limit", "999 limit", "503 columns", "504 columns"),
        "review": ("Build", "Vote", "Targets", "Reproduced", "Time", "Shell calls"),
        "engine": ("Build", "Task", "Fresh", "Reused", "Reuse", "Read tok/s", "Gen tok/s", "Reasoning share"),
        "all": ("Build", "Task", "Extra calls", "Total generated", "Read s", "Gen s", "Fresh", "Reused"),
    }
    rows = {k: [] for k in headers}
    retry_keys = ("limit_1078", "limit_1077", "limit_999", "stock_503", "stock_wide")
    base = boundaries["unmodified"]
    rows["retries"].append(["Unmodified", *[base[k]["trigger_count"] for k in retry_keys]])
    for model, label in MODELS.items():
        results = {task: load(model, task) for task in TASKS}
        for task, result in results.items():
            name = TASKS[task]
            run = result["run"]
            start = datetime.fromisoformat(run["start_utc"]).strftime("%d %b %H:%M:%S")
            wall = clock(elapsed(result))
            summary = result["summary"]
            main = result["usage"]
            total = result["all_successful"]
            rows["handoffs"].append([
                label, name, start, score(result), wall, f"{main['generated']:,}",
                main["requests"], summary["tool_actions"],
            ])
            rows["engine"].append([
                label, name, f"{main['fresh']:,}", f"{main['cached']:,}",
                f"{main['cache_pct']:.2f}%", f"{main['prefill_tps']:,.1f}", f"{main['decode_tps']:.1f}",
                f"{summary['reasoning']/main['generated']:.1%}",
            ])
            rows["all"].append([
                label, name, total["requests"] - main["requests"], f"{total['generated']:,}",
                f"{total['prefill_s']:.1f}", f"{total['decode_s']:.1f}",
                f"{total['fresh']:,}", f"{total['cached']:,}",
            ])
            if task == "review":
                vote = result["rubric"]
                rows["review"].append([
                    label, score(result), f"{vote['targets']}/{vote['possible']}",
                    vote["reproduced_targets"], wall, summary["counts"].get("shell", 0),
                ])
                continue
            grade = result["grade"]
            full = grade["full"]
            tests = result["authored"].get("candidate")
            test_score = f"{tests['passed']}/{tests['total']}" if tests else "None"
            regression = grade["regression"]
            rows["iterations"].append([
                label, name, clock(summary["first_edit_s"].get("code")),
                first_pass(result), wall, score(result),
            ])
            rows["regressions"].append([
                label, name, f"{regression['passed']}/{regression['total']}",
                f"{full['passed']:,}", len(full["failed"]) + len(full["errors"]),
                full["skipped"], test_score,
            ])
        coding = [results[t] for t in ("upsert", "checks")]
        points = sum(r["grade"]["acceptance"]["passed"] for r in coding)
        maximum = sum(r["grade"]["acceptance"]["total"] for r in coding)
        rows["summary"].append([
            label, f"{points}/{maximum}", clock(sum(map(elapsed, coding))),
            f"{sum(r['usage']['generated'] for r in coding):,}", score(results["review"]),
            clock(sum(map(elapsed, results.values()))),
            f"{sum(r['usage']['generated'] for r in results.values()):,}",
        ])
        patch = results["upsert"]
        if base["base"] != patch["run"]["base"]:
            raise ValueError(f"{label} started from a different upsert checkout")
        probes = patch["order"]
        good = sum(r["bulk"] == r["sequential"] for r in probes.values())
        cases = ("same_fields", "same_fields_reordered", "two_runs", "alternating_fields")
        rows["shapes"].append([label, *[sizes(patch, k) for k in cases], f"{good}/{len(probes)}"])
        extra = boundaries[model]
        if extra["production_sha256"] != patch["production_sha256"]:
            raise ValueError(f"Supplementary tests are for a different {label} patch")
        if any(case["correct"] != 200 for case in extra["batch_size"].values()):
            raise ValueError(f"Bad final values for {label}")
        rows["boundaries"].append([
            label, *[extra["batch_size"][str(n)]["writes"] for n in (99, 100, 101, 200)]
        ])
        if not all(extra[k]["correct_final_values"] for k in retry_keys):
            raise ValueError(f"Wrong row values after retry for {label}")
        rows["retries"].append([label, *[extra[k]["trigger_count"] for k in retry_keys]])
    return {key: table(headers[key], entries) for key, entries in rows.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare tables with the report")
    args = parser.parse_args()
    tables = build_tables()
    if args.check:
        report = REPORT.read_text()
        for name, rendered in tables.items():
            if report.count(rendered) != 1:
                raise ValueError(f"Missing, mismatched or duplicated table: {name}")
        print(f"Verified {len(tables)} tables against all nine records.")
    else:
        for name, rendered in tables.items():
            print(f"## {name}\n\n{rendered}\n")


if __name__ == "__main__":
    main()

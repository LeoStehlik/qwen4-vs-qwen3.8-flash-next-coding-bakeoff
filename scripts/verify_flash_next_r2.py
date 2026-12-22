"""Recompute the Flash-Next R2 scorecard and check ticket and patch identities offline.

This verifies the saved records. Use scripts/replay.py to execute a patch.
"""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results" / "flash-next-r2"
PATCHES = ROOT / "patches" / "flash-next-r2"
TASKS = ("upsert", "checks", "review")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check(label, actual, expected):
    if actual != expected:
        raise ValueError(f"{label}: {actual!r}, expected {expected!r}")


def production_patch(data):
    inside = False
    result = bytearray()
    for line in data.splitlines(keepends=True):
        if line.startswith(b"diff --git "):
            inside = line.startswith(b"diff --git a/sqlite_utils/")
        if inside:
            result.extend(line)
    return bytes(result)


def verify(task):
    record = read(RESULTS / f"{task}.json")
    run, totals = record["run"], record["usage"]
    control = read(RESULTS / "glimmer-comparison.json")
    profile = read(RESULTS / "profile.json")
    ticket = "pr189-review" if task == "review" else task
    prompt = (ROOT / "tasks" / ticket / "prompt.txt").read_bytes()
    if task != "review":
        prompt = prompt.decode().strip().encode()
    check("prompt digest", sha(prompt), run["prompt_sha256"])
    reference = control["review_preview" if task == "review" else task]
    check("same challenge as preview", run["prompt_sha256"], reference["prompt_sha256"])
    check("same source", run.get("base", run.get("head")), reference["source"])
    check("two passes", record["context"]["loop_passes"], 2)
    check("layout", profile["layout"], "tiled")
    check("drafting", record["context"]["drafting"], "dflash2")
    check("model", record["context"]["model"], profile["model"])
    check("streams", record["all_streams_finished"], True)
    check("OpenCode result", run["rc"], 0)
    check("client", run["opencode_version"], profile["agent"]["version"])
    check("client context", run["context"], profile["agent"]["context_limit"])
    check("no worker swap", record["same_worker"], True)
    check("complete", record["unmatched"], [])
    check("client counters", record["client_totals_match"],
          {"fresh": True, "cached": True, "generated": True})
    calls = record["calls"]
    check("call count", len(calls), totals["requests"])
    check("agent steps", len(calls), record["summary"]["steps"])
    for key in ("fresh", "cached"):
        check(key, sum(r[key] for r in calls), totals[key])
    check("generated", sum(r["output"] + r["reasoning"] for r in calls), totals["generated"])
    check("reported output", totals["generated"], record["summary"]["generated"])
    check("prompt", totals["fresh"] + totals["cached"], totals["prompt"])
    check("tool actions", sum(record["summary"]["counts"].values()), totals["calls"])
    check("reasoning", sum(r["reasoning"] for r in calls), record["summary"]["reasoning"])
    check("drafts offered", sum(r["draft_offered"] for r in calls), totals["draft_n"])
    check("drafts accepted", sum(r["draft_accepted"] for r in calls), totals["draft_n_accepted"])
    check("prompt steps", [r["finish"] for r in calls], ["tool_calls"] * (len(calls) - 1) + ["stop"])
    check("reuse", round(100 * totals["cached"] / totals["prompt"], 4), totals["cache_pct"])
    for key, ms, tokens in (("prefill", "prompt_ms", "fresh"), ("decode", "decode_ms", "generated")):
        seconds = sum(r[ms] for r in calls) / 1000
        check(key + " duration", round(seconds, 4), totals[key + "_s"])
        check(key + " rate", round(totals[tokens] / seconds, 2), totals[key + "_tps"])
    for key in ("fresh", "cached", "generated", "requests"):
        parts = sum(v.get(key, 0) for v in record["other_requests"].values())
        check("all calls " + key, totals[key] + parts, record["all_successful"][key])
    if task == "review":
        check("review helper", sha((ROOT / "tasks" / ticket / "review-tests").read_bytes()),
              run["helper_sha256"])
        elapsed = run["elapsed_s"]
        rating = record["rubric"]["verdict"]
        check("vote", record["rubric"]["correct"], rating == "Block")
        controls = read(RESULTS / "review-controls.json")["cases"]
        check("reviewed revision", run["head"], controls["4ab6c33"]["revision"])
        check("both deadlocks reproduced", [controls["4ab6c33"][k] for k in ("view_save", "option_rename")],
              ["40P01", "40P01"])
        check("archive check", controls["4ab6c33"]["save_after_archive"], "accepted")
        check("fixed control", controls["3974dda"]["rc"], 0)
    else:
        card = read(ROOT / "results" / "scorecard.json")
        check("base", run["base"], card["tasks"][task]["base"])
        patch = (PATCHES / f"{task}.patch").read_bytes()
        check("full patch", sha(patch), run["patch_sha256"])
        check("production patch", sha(production_patch(patch)), record["production_sha256"])
        check("two replays agree", record["replay_matches"], True)
        grade = record["grade"]
        score = grade["acceptance"]
        rating = f"{score['passed']}/{score['total']}"
        elapsed = run["charged_s"]
        probes = read(RESULTS / "sqlite-probes.json")
        historical = (ROOT / "patches" / "flash-next-2p" / (task + ".patch")).read_bytes()
        check("historical probe", sha(historical), probes[task]["historical"]["patch_sha256"])
        check("candidate probe", record["production_sha256"], probes[task]["corrected"]["patch_sha256"])
        if task == "upsert":
            check("same probe results", record["shapes"], probes[task]["corrected"]["cases"])
            trace = grade["batch_probe"]
            sizes = trace["statement_sizes"]
            check("writes", sum(r["statements"] for r in sizes), trace["writes"])
            check("rows", sum(r["statements"] * r["rows_per_statement"] for r in sizes), 200)
            check("two runs", record["shapes"]["two_runs"]["statement_sizes"], sizes)
            matches = sum(r["bulk"] == r["sequential"] for r in record["order"].values())
            rating += f", {trace['writes']} writes, {matches}/{len(record['order'])} order checks"
    print(f"{task}  {rating}  {elapsed:.2f} s  {totals['generated']:,} tokens  "
          f"{totals['cache_pct']:.2f}% reuse  {totals['decode_tps']:.2f} generated tok/s")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=TASKS)
    args = parser.parse_args()
    for task in ([args.task] if args.task else TASKS):
        verify(task)


if __name__ == "__main__":
    main()

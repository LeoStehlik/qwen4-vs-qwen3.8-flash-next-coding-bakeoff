"""Audit the Glimmer R5 and Qwen4 R2 records offline.

Pass --upstream with the pinned sqlite-utils checkout to also execute the two
SQLite patches in the frozen, network-isolated images. Review scores are human
judgements. The offline checks verify their inputs and rubric accounting.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from replay import CARD, ROOT, apply_files, grade, snapshot
from verify_flash_next_r2 import check, production_patch, read, sha

MODELS = ("glimmer-r5", "qwen4-r2")
TASKS = ("upsert", "checks", "review")


def check_usage(data):
    usage = data["usage"]
    summary = data["summary"]
    rows = data["calls"]
    check("steps", len(rows), summary["steps"])
    check("request count", len(rows), usage["requests"])
    check("tool actions", sum(summary["counts"].values()), usage["calls"])
    check("fresh prompt", sum(r["fresh"] for r in rows), usage["fresh"])
    check("reused prompt", sum(r["cached"] for r in rows), usage["cached"])
    check("total prompt", usage["fresh"] + usage["cached"], usage["prompt"])
    check("generated", sum(r["output"] + r["reasoning"] for r in rows), usage["generated"])
    check("output on client", summary["generated"], usage["generated"])
    check("reused on client", summary["cached"], usage["cached"])
    check("fresh on client", summary["uncached"], usage["fresh"])
    check("reasoning", sum(r["reasoning"] for r in rows), summary["reasoning"])
    check("reuse", round(100 * usage["cached"] / usage["prompt"], 4), usage["cache_pct"])
    check("drafts offered", sum(r["draft_offered"] for r in rows), usage["draft_n"])
    check("drafts accepted", sum(r["draft_accepted"] for r in rows), usage["draft_n_accepted"])
    for direction, duration, count in (("prefill", "prompt_ms", "fresh"),
                                        ("decode", "decode_ms", "generated")):
        seconds = sum(r[duration] for r in rows) / 1000
        check(direction + " seconds", round(seconds, 4), usage[direction + "_s"])
        check(direction + " rate", round(usage[count] / seconds, 2), usage[direction + "_tps"])
    if not rows or rows[-1]["finish"] != "stop":
        raise ValueError("The handoff did not end with a completed response")
    extra = data["other_calls"]
    ids = [r["request"] for r in rows + extra]
    check("unique request IDs", len(set(ids)), len(ids))
    check("call ordering", [r["request"] for r in rows], usage["completion_counts"])
    for kind, group in data["other_requests"].items():
        check(kind + " IDs", [r["request"] for r in extra if r["kind"] == kind],
              group.get("completion_counts", []))
    for label, key in (("prefill_s", "prompt_ms"), ("decode_s", "decode_ms")):
        observed = sum(row[key] for row in rows + extra) / 1000
        check("all " + label, round(observed, 4), data["all_successful"][label])
    for key in ("fresh", "cached", "generated", "requests"):
        others = sum(r.get(key, 0) for r in data["other_requests"].values())
        check("background " + key, others, len(extra) if key == "requests" else sum(r[key] for r in extra))
        check("all " + key, usage[key] + others, data["all_successful"][key])
    check("no worker change", data["same_worker"], True)
    check("worker totals", data["worker_check"]["counts_match_warmup_and_run"], True)
    check("all streams", data["all_streams_finished"], True)
    check("unmatched", data["unmatched"], [])
    check("session counters", data["client_totals_match"],
          {"fresh": True, "cached": True, "generated": True})


def check_patch(model, task, data):
    run = data["run"]
    patch = ROOT / "patches" / model / (task + ".patch")
    contents = patch.read_bytes()
    check("handoff", sha(contents), run["patch_sha256"])
    check("implementation", sha(production_patch(contents)), data["production_sha256"])
    check("base", run["base"], CARD["tasks"][task]["base"])
    check("identical replays", data["replay_matches"], True)
    acceptance = data["grade"]["acceptance"]
    score = f"{acceptance['passed']}/{acceptance['total']}"
    if task == "upsert":
        for name, result in data["shapes"].items():
            counts = result["statement_sizes"]
            check(name + " writes", sum(x["statements"] for x in counts), result["writes"])
            check(name + " rows", sum(x["statements"] * x["rows_per_statement"] for x in counts), 200)
        trace = data["grade"]["batch_probe"]
        check("two blocks", data["shapes"]["two_runs"]["statement_sizes"], trace["statement_sizes"])
        probes = data["order"]
        good = sum(r["bulk"] == r["sequential"] for r in probes.values())
        score += f", {trace['writes']} writes, {good}/{len(probes)} order probes"
    else:
        for record in [data["source_probe"], data["comment_probe"]["candidate"]]:
            check("probe patch", record["patch_sha256"], data["production_sha256"])
    return score, run["charged_s"]


def check_review(data):
    run = data["run"]
    rubric = data["rubric"]
    controls = read(ROOT / "results/flash-next-r2/review-controls.json")["cases"]
    check("reviewed head", run["head"], controls["4ab6c33"]["revision"])
    check("test helper", sha((ROOT / "tasks/pr189-review/review-tests").read_bytes()),
          run["helper_sha256"])
    check("vote", rubric["correct"], rubric["verdict"] == "Block")
    check("target count", len(rubric["findings"]), 4)
    check("identified", sum(v["credit"] for v in rubric["findings"].values()), rubric["targets"])
    check("reproduced", sum(v["reproduced"] for v in rubric["findings"].values()),
          rubric["reproduced_targets"])
    return f"{rubric['verdict']}, {rubric['targets']}/4 targets", run["elapsed_s"]


def verify_controls(folder):
    saved = read(folder / "option-controls.json")
    controls = read(ROOT / "results/flash-next-r2/review-controls.json")["cases"]
    for rev in ("06d6b7c", "4ab6c33", "3974dda"):
        races = saved["cases"][rev]
        default = saved["stored_default_probe"]["cases"][rev]
        for case in (races, default):
            check("same source", case["revision"], controls[rev]["revision"])
        check("same service", races["service_blob"], default["service_blob"])
        expected = "accepted" if rev != "3974dda" else "rejected, Property not found"
        for operation in ("updateOption", "archiveOption"):
            check(operation, races["observed"][operation], expected)
        check("race test exit", races["rc"], int(rev != "3974dda"))
        check("stale default reproduction", default["rc"], 0)
        check("row counts", default["evidence"][0],
              "PROOF stored_default=true, current_revision=true, rejected=true, after_failure=0, without_default=1")


def replay(model, task, data, args):
    with tempfile.TemporaryDirectory() as temp:
        checkout = Path(temp) / "checkout"
        snapshot(args.upstream, CARD["tasks"][task]["base"], checkout)
        apply_files(checkout, model, task, "sqlite_utils")
        check("full grader", grade(checkout, args.image, task, "score", "--full", "--probe"),
              data["grade"])
    # The optional probes start with a fresh copy. No model tests run in either checkout.
    with tempfile.TemporaryDirectory() as temp:
        checkout = Path(temp) / "checkout"
        snapshot(args.upstream, CARD["tasks"][task]["base"], checkout)
        apply_files(checkout, model, task, "sqlite_utils")
        probe = ROOT / "scripts/replay_flash_next_probes.py"
        observed = json.loads(subprocess.check_output([
            "docker", "run", "--rm", "--network", "none",
            "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp",
            "-e", "PYTHONPATH=/work:/tmp/pkg", "-v", f"{checkout}:/work", "-w", "/work",
            "-v", f"{probe}:/probe.py:ro", args.image, "sh", "-ec",
            "python -m pip install -q --no-index --no-build-isolation --no-deps"
            " --target /tmp/pkg . >&2 && python /probe.py --inside " + task,
        ], text=True))
    if task == "upsert":
        check("write shapes", observed, data["shapes"])
        order = json.loads(subprocess.check_output([
            sys.executable, "-B", ROOT / "scripts/replay_upsert_order.py",
            "--upstream", args.upstream, "--patch", ROOT / "patches" / model / "upsert.patch",
            "--image", args.image,
        ], text=True))
        check("order", order, data["order"])
    else:
        expected = dict(data["source_probe"])
        expected.pop("patch_sha256")
        check("constraint inspection and enforcement", observed["sources"], expected)
        for column, got in observed["drops"].items():
            check("comment ownership", got, data["comment_probe"]["candidate"][column])
    print("  Replayed acceptance, regressions, full suite and supplementary checks.", flush=True)


def verify(model, task, args):
    folder = ROOT / "results" / model
    data = read(folder / (task + ".json"))
    profile = read(folder / "profile.json")
    baseline = read(ROOT / "results/flash-next-r2" / (task + ".json"))["run"]
    run = data["run"]
    check("binary", data["binary_sha256"], profile["binary_sha256"])
    check("max context", data["context"]["max_context"], profile["worker_limit"])
    check("client limit", run["context"], profile["agent"]["context_limit"])
    check("OpenCode", run["opencode_version"], baseline["opencode_version"])
    check("OpenCode binary", run["opencode_sha256"], baseline["opencode_sha256"])
    if model == "glimmer-r5":
        check("DFlash", data["context"]["drafter"], "dflash2")
        check("mixed chunk", data["context"]["chunk"], profile["chunk"])
    elif model == "qwen4-r2":
        check("MTP", data["context"]["drafting"], "mtp")
        check("MTP cap", data["context"]["mtp_max"], profile["mtp_depth"])
    check("worker model", data["context"]["model"], profile["worker_model"])
    check("no loop adapter", profile["loop_adapter"], False)
    check("worker exit", run["rc"], 0)
    ticket = "pr189-review" if task == "review" else task
    prompt = (ROOT / "tasks" / ticket / "prompt.txt").read_bytes()
    if task != "review":
        prompt = prompt.decode().strip().encode()
    check("prompt", sha(prompt), run["prompt_sha256"])
    check("same challenge as Flash-Next", run["prompt_sha256"], baseline["prompt_sha256"])
    check_usage(data)
    if task == "review" and model == "glimmer-r5":
        verify_controls(folder)
    score, elapsed = check_review(data) if task == "review" else check_patch(model, task, data)
    usage = data["usage"]
    print(f"{model} {task}  {score}  {elapsed:.2f} s  {usage['generated']:,} generated  "
          f"{usage['cache_pct']:.2f}% reuse", flush=True)
    if args.upstream and task != "review":
        replay(model, task, data, args)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=MODELS)
    parser.add_argument("--task", choices=TASKS)
    parser.add_argument("--upstream", type=Path, help="also replay SQL against this local git checkout")
    parser.add_argument("--image", default="qwen-coding-replay:20261204")
    args = parser.parse_args()
    for model in ((args.model,) if args.model else MODELS):
        for task in ((args.task,) if args.task else TASKS):
            verify(model, task, args)


if __name__ == "__main__":
    main()

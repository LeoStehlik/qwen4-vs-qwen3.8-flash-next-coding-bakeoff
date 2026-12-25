#!/usr/bin/env python3
"""Reconcile the Glimmer R6 quality results offline. No weights or conversations required."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re

RAW = Path(__file__).resolve().parents[1] / "results/glimmer-r6/raw"


def require(condition, label):
    if not condition:
        raise ValueError(label)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


def grade_total(grade):
    """A green regression suite doesn't imply that every extra probe passed."""
    for key in ("total", "passed", "skipped"):
        require(type(grade[key]) is int and grade[key] >= 0, "negative or non-integral test count")
    failures = grade["failed"] + grade["errors"]
    require(len(set(failures)) == len(failures), "repeated test failure")
    require(grade["total"] == grade["passed"] + grade["skipped"] + len(failures), "suite accounting")
    require((grade["rc"] == 0) == (not failures), "suite exit code")


def validate_probes(cases, revisions):
    """Lock the cases to the inputs in check_upserts.py, including the stock-limit pair."""
    sizes = {f"tiny-{batch}-{limit}": 6 for batch in (3, 6) for limit in (6, 7, 8, 33)}
    for k, size in enumerate((39, 71, 44, 31, 40, 38, 36, 70)):
        for batch in (7, 19, size):
            for limit in (9, 18, 40, 999):
                sizes[f"mixed-{k}-{batch}-{limit}"] = size
    require(sizes.keys() == cases.keys(), "wrong SQL boundary matrix")
    for key, row in cases.items():
        require(type(row["payload"]) is bool and type(row["trace"]) is bool, "probe result type")
        if "error" in row:
            require(not (row["payload"] or row["trace"]), "exception counted as a pass")
            continue
        n = row["writes"]
        require(type(n) is int and n >= 0 and row["expected"] == sizes[key], "probe row count")
        first = row["first_bad"]
        require(first is None or type(first) is int and 0 <= first < min(n, sizes[key]), "first mismatch")
        require(row["trace"] == (n == sizes[key] and first is None), "trace mismatch")
    matrix = [(100, 11, 100, 1078), (100, 11, 100, 1077), (100, 11, 100, 999),
              (100, 11, 50, 999), (499, 503, 499, 250000), (499, 504, 499, 250000),
              (499, 504, 200, 250000)]
    require([(r["rows"], r["width"], r["batch"], r["limit"]) for r in revisions] == matrix,
            "wrong revision probe")
    for r in revisions:
        require(type(r["payload_ok"]) is bool, "revision payload type")
        seen = set()
        for key, rev in r["bad_revisions"]:
            require(type(key) is int and 0 <= key < r["rows"] and key not in seen and
                    type(rev) is int and rev >= 0 and rev != 1, "bad revision evidence")
            seen.add(key)


def validate_run(doc):
    calls = doc["calls"]
    require(digest(doc["worker"]) and digest(doc["spec"]["prompt_sha256"]), "run digest")
    require(doc["seconds"] > 0 and math.isfinite(doc["seconds"]), "invalid duration")
    require(len({c["n"] for c in calls}) == len(calls) > 0, "missing or repeated agent call")
    for row in calls:
        require(all(type(row[k]) is int and row[k] >= 0 for k in (
            "n", "tokens", "tools", "fresh", "cached", "reasoning", "accepted", "offered",
            "forks", "wins", "alt_tokens")), "negative or non-integral counter")
        require(row["fresh"] + row["cached"] == row["context"], "prompt accounting")
        require(0 <= row["reasoning"] <= row["tokens"], "reasoning accounting")
        require(row["heavy"] == (row["reasoning"] * 2 >= row["tokens"]), "reasoning split")
        require(0 <= row["wins"] <= row["forks"] and row["wins"] <= row["alt_tokens"] <=
                row["accepted"] <= row["offered"], "draft counters")
    for group in ("stats", "heavy", "light"):
        subset = [r for r in calls if group == "stats" or r["heavy"] == (group == "heavy")]
        summary = doc[group]
        require(len(subset) == summary["calls"], "call count")
        for key in ("tokens", "reasoning", "tools", "fresh", "cached", "accepted", "offered",
                    "forks", "wins", "alt_tokens", "prefill_s", "decode_s"):
            total = sum(r[key] for r in subset)
            require(math.isclose(total, summary[key], abs_tol=0.0001), f"total {key}")
        if subset:
            rate = summary["tokens"] / summary["decode_s"]
            require(math.isclose(rate, summary["rate"], abs_tol=0.01), "weighted decode rate")
    if "input_checks" in doc:
        observed = doc["input_checks"]
        require(len(calls) == observed["xhigh"], "wrong effort")
        require(len(calls) == observed["preserved"], "reasoning frame count")
        require(0 <= observed["r5_render_matches"] <= observed["r5_render_comparisons"] <= len(calls),
                "renderer comparison count")
    if "completed_requests" in doc:
        require(doc["completed_requests"] > len(calls), "missing setup")
        ctx = 262144 if doc["trial"] == "long" else 131072
        sampler = (1, 0.95, 64) if doc["trial"] == "pack" else (0.2, 0.95, 20)
        profile = doc["profile"]
        require(profile["max_context"] == doc["spec"]["context"] == ctx, "worker context")
        require((profile["drafter"], profile["parallel"], profile["chunk"], profile["kv_dtype"],
                 profile["conversation_cache_mib"], profile["conversation_cache_slots"], profile["gdsf"])
                == ("dflash2", 1, 2048, "int4_global_f16_window", 4096, 4, 1), "worker settings")
        require(profile.get("experimental_a4") == (None if doc["trial"] == "truth" else "all"),
                "prefill precision")
        for s in doc["sampling"]:
            require((s["temperature"], s["top_p"], s["top_k"]) == sampler and
                    (s["presence_penalty"], s["repeat_penalty"], s["min_p"]) == (0, 1, 0) and
                    0 < s["max_tokens"] <= 32768 and s["calls"] > 0, "sampler does not match trial")
        require(set(doc.get("resubmitted", ())) <= set(doc["unserved"]), "unknown retry")
        require(not set(doc["unserved"]).intersection(x["n"] for x in calls), "unserved step in totals")
        require(sum(s["calls"] for s in doc["sampling"]) == len(calls), "missing sampling data")
    if "thermal" in doc:
        sensor = doc["thermal"]
        require(sensor["pauses"] >= 0 and 0 <= sensor["paused_s"] <= doc["seconds"], "cooling time")
    if doc["task"] == "review":
        require(doc["clean_checkout"], "dirty review checkout")
        return "review"
    grade = doc["grade"]["acceptance"]
    for suite in ("acceptance", "regression", "full"):
        grade_total(doc["grade"][suite])
    require(digest(doc["patch_sha256"]), "patch digest")
    target = {"upsert": 14, "checks": 15}[doc["task"]]
    require(grade["total"] == target and grade["skipped"] == 0, "wrong task")
    score = f"{grade['passed']}/{target}"
    if doc["task"] == "upsert":
        cases = doc["probes"]
        validate_probes(cases, doc["revisions"])
        score += f"  payload {sum(v['payload'] for v in cases.values())}/104"
        score += f"  writes {sum(v['trace'] for v in cases.values())}/104"
        correct = sum(row["payload_ok"] and not row["bad_revisions"] for row in doc["revisions"])
        score += f"  revisions {correct}/7"
    return score


def validate_pair(pair, agent):
    rows = pair["turns"]
    require(digest(pair["control"]) and digest(pair["candidate"]), "binary digest")
    require(pair.get("trial", "g6") == agent["trial"] and pair["task"] == agent["task"], "wrong trial")
    require(pair["context"] == agent["spec"]["context"], "wrong context")
    require(pair["type"] in ("worker-pair", "control-replay-vs-live"), "replay mode")
    require(pair["control"] != pair["candidate"] == agent["worker"], "wrong candidate")
    require(pair["fixture_sha256"] == agent["spec"]["prompt_sha256"], "wrong ticket")
    ids = {x["n"]: x for x in agent["calls"]}
    require(rows and len(set(x["n"] for x in rows)) == len(rows), "duplicate request")
    require(len(rows) == agent["completed_requests"], "replay completeness")
    require(rows[0]["group"] == "setup" and sum(r["group"] == "setup" for r in rows) == 1, "setup")
    require({x["n"] for x in rows if x["group"] == "agent"} == ids.keys(), "agent request set")
    different = []
    for row in rows:
        a, b = row["r5"], row["r6"]
        require(digest(row["gen_sha"]) and digest(row["line_sha"]) and
                digest(a["output_sha"]) and digest(b["output_sha"]), "digest")
        require(row["group"] in ("setup", "auxiliary", "agent"), "request type")
        for side in a, b:
            require(0 <= side["cache"] <= row["prompt"] <= pair["context"], "invalid reuse")
            require(0 <= side["tokens"] <= pair["context"] - row["prompt"], "completion exceeds context")
            require(all(math.isfinite(side[k]) and side[k] >= 0 for k in ("prefill_ms", "decode_ms")),
                    "invalid timing")
        if row["group"] == "agent":
            src = ids[row["n"]]
            require(row["prompt"] == src["context"], "wrong prompt length")
            require((b["tokens"], b["cache"]) == (src["tokens"], src["cached"]), "live length or cache")
        if any(a[k] != b[k] for k in ("output_sha", "finish", "tokens", "cache")):
            different.append(row["n"])
    rates = []
    main = [x for x in rows if x["group"] == "agent"]
    for lane in ("r5", "r6"):
        rates.append(1000 * sum(r[lane]["tokens"] for r in main) / sum(r[lane]["decode_ms"] for r in main))
    return different, rates


def validate_prefix(proof, pair):
    groups = proof["modes"]
    require(set(groups) == {"r5", "r6linear", "r6adaptive", "r6", "r6check", "r6target"}, "modes")
    modes = {"r5": "fixed", "r6linear": "fixed", "r6adaptive": "context", "r6": "branch",
             "r6check": "branch", "r6target": "target"}
    for key, group in groups.items():
        rows = group["runs"]
        require(group["mode"] == modes[key] and group["weights"] == groups["r5"]["weights"]
                and group["context"] == pair["context"] and group["a4"] == "all", "profile mismatch")
        if key != "r6check":
            require(group["binary_sha256"] == pair["control" if key == "r5" else "candidate"], "worker")
        require(len(rows) == 8 and group["passed"] is True, "incomplete prefix check")
        for row, base in zip(rows, pair["turns"][:8], strict=True):
            require(row["request_sha256"] == base["line_sha"] and
                    row["sha256"] == base["r5"]["output_sha"] and row["tokens"] == base["r5"]["tokens"]
                    and row["finish"] == base["r5"]["finish"] and row["reused"] == base["r5"]["cache"]
                    and row["prompt"] == base["prompt"], f"{key} diverged")
    decisions = groups["r6check"]["runs"]
    require(0 < sum(r.get("branches", 0) for r in decisions) == len(proof["forks"]), "missing checks")
    for _, split, count, size in proof["forks"]:
        require(1 <= split <= 6 and 9 <= count <= 16 and size == count * 202048, "score dimensions")
    return len(proof["forks"]), sum(r[3] for r in proof["forks"])


def validate_controls(proof, runs):
    """Keep the review's answer key and test failures separate from model scores."""
    versions = proof["revisions"]
    expected = {
        "06d6b7c": {"view_cell": True, "option_cell": False, "archived_collection": False},
        "4ab6c33": {"view_cell": False, "option_cell": False, "archived_collection": False},
        "3974dda": {"view_cell": True, "option_cell": True, "archived_collection": True},
        "base-racetest": {"view_first": False, "archive_first": True},
    }
    require(len({versions[k]["suite_sha256"] for k in expected if k != "base-racetest"}) == 1,
            "different regression suite")
    for rev, tests in expected.items():
        row = versions[rev]
        require(row["revision"].startswith("06d6b7c" if rev == "base-racetest" else rev), "wrong revision")
        require(digest(row["suite_sha256"]), "missing regression suite digest")
        require({k: v["passed"] for k, v in row["tests"].items()} == tests, "wrong control result")
        require((row["rc"] == 0) == all(tests.values()), "control exit code")
    require(versions["4ab6c33"]["revision"] == runs["old5", "review"]["spec"]["head"], "review head")
    extra = proof["independent"]
    require({x["revision"] for x in extra} == {versions[v]["revision"] for v in ("4ab6c33", "06d6b7c")}
            and len(extra) == 2, "missing base or candidate")
    require(len({x["suite_sha256"] for x in extra}) == 1, "different extra probes")
    for row in extra:
        require(row["rc"] == 0 and set(row["conditions"]) == {
            "PROOF rename after archive 2 4 2", "PROOF option archive after property archive 2 4 2"},
            "unconfirmed option mutation")
    for row in proof["incidents"]:
        require(not row["scored"] and row["exit"] != 0 and (row["trial"], row["task"]) not in runs,
                "interrupted attempt in scorecard")
    for trial, result in proof["transcript_tests"].items():
        require(result["rev"] == versions["4ab6c33"]["revision"] and digest(result["suite"]),
                f"wrong independent test {trial}")
        require(result["passed"] + result["failed"] > 0, "empty test selection")


def validate_repair(trial, repaired, delta):
    """Keep author grades distinct from the engineering intervention."""
    require(trial["task"] == "upsert" and trial["trial"] == repaired["source"] and
            trial["patch_sha256"] == repaired["candidate_sha256"] and
            trial["spec"]["base"] == repaired["base"], "wrong input patch")
    require(hashlib.sha256(delta).hexdigest() == repaired["delta_sha256"], "wrong correction")
    require(digest(repaired["before_sha256"]) and digest(repaired["after_sha256"]) and
            repaired["before_sha256"] != repaired["after_sha256"], "unchanged source")
    results = repaired["results"]
    require(results["sqlite"] == trial["sqlite"], "different SQLite versions")
    validate_probes(results["probes"], results["revisions"])
    require(any(not v["trace"] for v in trial["probes"].values()), "no baseline failure")
    require(all(v["trace"] and v["payload"] for v in results["probes"].values()), "repair write error")
    require(all(r["payload_ok"] and not r["bad_revisions"] for r in results["revisions"]),
            "repair revision error")
    require(repaired["edge"] == dict(atomic=True, outer_preserved=True, calls=list(range(6))),
            "repair callback or rollback error")
    require(trial["shape"] == repaired["shape"] and trial["shape"]["two_runs"]["statement_sizes"] ==
            [{"rows_per_statement": 100, "statements": 2}], "changed batching")
    for key in ("acceptance", "regression", "full"):
        grade = repaired["grade"][key]
        grade_total(grade)
        require(grade == trial["grade"][key] and grade["rc"] == 0, "repair regression")


def check_live_inputs(proof, runs):
    a, b = proof["g5"], proof["g6"]
    require(a["tree"] == b["tree"] and a["head"] != b["head"], "checkout identity")
    for arm in ("g5", "g6"):
        first = proof[arm]["first_six"]
        calls = runs[arm, "upsert"]["calls"]
        require(len(first) == 6 and all(digest(x[1]) for x in first) and
                [x[2:] for x in first] == [[c["context"], c["tokens"]] for c in calls[:6]],
                "initial live calls")
    require(a["first_six"][0] == b["first_six"][0] and
            [x[0] for x in a["first_six"]] == [x[0] for x in b["first_six"]], "initial input or seeds")
    actions = proof["tools"]
    require(len(actions) == 9 and all(t["same_input"] and t["same_tool"] for t in actions[:8])
            and not actions[8]["same_input"], "first different tool input")
    require(actions[2]["same_paths"] and actions[2]["paths"] == 52 and
            actions[2]["different_positions"] == 50 and actions[3]["only_short_id"], "tool output drift")


def check_policy(proof, text, trial):
    require(proof["trial"] == trial["trial"] == "prove" and
            proof["stage"] == trial["task"] == "upsert", "wrong workflow")
    require(hashlib.sha256(text).hexdigest() == proof["policy_sha256"], "wrong instructions")
    require(proof["calls"] == [x["n"] for x in trial["calls"]] and
            proof["copies"] == [1] * len(trial["calls"]), "missing or repeated guide")


def failed_submission(pair, attempt, agent, control):
    """Make sure parity also holds for the implementation and test edits in a failed trial."""
    require(pair["control"] == control and pair["type"] == "control-replay-vs-live", "wrong worker")
    require(attempt["trial"] == agent["trial"] == "long" and
            attempt["task"] == agent["task"] == "upsert", "wrong failed trial")
    require(not attempt["excluded_attempt"]["counted"] and
            attempt["excluded_attempt"]["completed"] == 22, "interrupted replay in totals")
    require(sum(v["trace"] for v in agent["probes"].values()) == 52, "wrong SQL outcome")
    differences, _ = validate_pair(pair, agent)
    require(not differences, "different output or cache reuse on failed trial")
    by_id = {row["n"]: row for row in pair["turns"]}
    require([e["kind"] for e in attempt["edits"]] == ["implementation", "test"], "missing edit")
    for edit in attempt["edits"]:
        call = agent["calls"][edit["step"] - 1]
        require(call["n"] == edit["request"] and call["tools"] > 0 and
                by_id[call["n"]]["group"] == "agent", "wrong edit request")
    return Counter(requests=len(by_id), tokens=sum(r["r6"]["tokens"] for r in by_id.values()),
                   alternate=sum(r["r6"]["branch_wins"] for r in by_id.values()),
                   agent=sum(r["r6"]["tokens"] for r in by_id.values() if r["group"] == "agent"))


def review_scores(sheet):
    """Audit the completeness and arithmetic of the manual assessment."""
    targets = {"view_cell", "option_cell", "archived_collection", "test_coverage"}
    require(len(sheet["targets"]) == 4 and set(sheet["targets"]) == targets, "review rubric")
    scores = {}
    for arm, grade in sheet["grades"].items():
        decision, found, extras = grade["decision"], grade["targets"], grade["tracked_extras"]
        require(digest(grade["verdict_sha256"]) and grade["manual_note"], "unlinked verdict")
        require(decision in ("merge", "block", "inconclusive"), "unknown decision")
        require(set(found) == targets and set(found.values()) <= {"inferred", "reproduced", "partial", "miss"},
                "incomplete review")
        require(len(extras) == len(set(extras)) and set(extras) <= {"parent", "default"}, "unknown extra")
        hits = sum(x in {"inferred", "reproduced"} for x in found.values())
        scores[arm] = f"{decision}  {hits}/4  tracked extras {len(extras)}"
    return scores


def report(root):
    runs = {}
    reviews = review_scores(read(root / "review-grades.json"))
    for file in sorted((root / "runs").glob("*.json")):
        doc = read(file)
        key = doc["trial"], doc["task"]
        require(key not in runs, "duplicate trial")
        runs[key] = doc
        score = validate_run(doc)
        if key[1] == "review":
            require(key[0] in reviews, "ungraded review")
            score = reviews[key[0]]
        print(*key, score, f"{doc['seconds']:.1f} s", doc["stats"]["tokens"], "generated")
    require(set(reviews) == {a for a, task in runs if task == "review"}, "missing review run")
    all_tasks = {"upsert", "review", "checks"}
    expected = {name: all_tasks for name in ("old5", "old6", "g5", "truth", "long", "pack")}
    expected.update(g6={"upsert", "review"}, g6c={"checks", "review"}, prove={"upsert"})
    require(set(runs) == {(name, t) for name, tasks in expected.items() for t in tasks}, "missing trial")
    binaries = {name: runs[name, "upsert"]["worker"] for name in ("old5", "old6", "truth")}
    require(len(set(binaries.values())) == 3, "missing binary control")
    for (trial, task), row in runs.items():
        version = "old5" if trial in ("old5", "g5") else ("truth" if trial == "truth" else "old6")
        require(row["worker"] == binaries[version], "wrong trial binary")
        for key in ("prompt_sha256", "helper_sha256", "opencode_sha256", "base", "head"):
            require(row["spec"].get(key) == runs["old5", task]["spec"].get(key), f"{trial} {key}")
    check_live_inputs(read(root / "agent-inputs.json"), runs)
    validate_controls(read(root / "review-controls.json"), runs)
    check_policy(read(root / "workflow.json"), (root.parent / "workflow.txt").read_bytes(),
                 runs["prove", "upsert"])
    for trial in ("old6", "long", "pack", "prove"):
        doc = read(root / "repairs" / f"{trial}.json")
        delta = (root.parent / "repairs" / f"{trial}.diff").read_bytes()
        validate_repair(runs[trial, "upsert"], doc, delta)
    print("Four separate repairs passed 104 write traces and 7 revision tests each")
    compared = set()
    totals = Counter()
    for file in sorted((root / "paired").glob("*.json")):
        pair = read(file)
        task = pair["task"]
        require(file.stem == task and task not in compared, "unexpected pair")
        compared.add(task)
        require(pair["control"] == runs["old5", task]["worker"], "wrong R5 control")
        differences, (r5, r6) = validate_pair(pair, runs[pair.get("trial", "g6"), task])
        # A cold worker replay and an agent on a shared host do not have the same
        # scheduling or cooling. Keep their times in the raw evidence.
        summary = (f"agent decode {r5:.2f} to {r6:.2f} tok/s"
                   if pair["type"] == "worker-pair" else "fidelity only")
        print(task, len(pair["turns"]), "requests, differing", differences, summary)
        require(not differences, "different output or cache reuse")
        for item in pair["turns"]:
            totals["requests"] += 1
            totals["tokens"] += item["r6"]["tokens"]
            totals["alternate"] += item["r6"]["branch_wins"]
            if item["group"] == "agent":
                totals["agent"] += item["r6"]["tokens"]
    require(compared == {"upsert", "checks", "review"}, "incomplete task comparison")
    failed = failed_submission(read(root / "failing-replay.json"), read(root / "replay-control.json"),
                               runs["long", "upsert"], runs["old5", "upsert"]["worker"])
    print(f"failed upsert replay {failed['requests']} requests, {failed['tokens']:,} matching tokens")
    totals.update(failed)
    print(f"{totals['requests']} requests, {totals['tokens']:,} matching tokens "
          f"({totals['agent']:,} agent), {totals['alternate']:,} alternate wins")
    writes = read(root / "writes.json")
    require(set(writes) == {a for a, task in runs if task == "upsert"}, "missing tiny trace")
    for name, result in writes.items():
        require(result["hash"] == runs[name, "upsert"]["patch_sha256"], "wrong patch")
        require([c["limit"] for c in result["tests"]] == [6, 7, 8], "tiny trace limits")
        for case in result["tests"]:
            check = runs[name, "upsert"]["probes"][f"tiny-6-{case['limit']}"]
            require(case["writes_correct"] == check["trace"] and case["payload_correct"] == check["payload"]
                    and len(case["order"]) == check["writes"] and
                    case["order"] == (list(range(6)) if check["trace"] else [0, 0, 1, 2, 3, 4, 5, 5]),
                    "write sequence")
    branches, scores = validate_prefix(read(root / "prefix.json"), read(root / "paired/upsert.json"))
    print(f"{branches} forked batches, {scores:,} scores checked")
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=RAW)
    report(parser.parse_args().raw)

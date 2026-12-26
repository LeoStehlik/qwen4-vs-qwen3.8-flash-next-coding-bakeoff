"""Recompute the reasoning comparison from anonymised calls. No weights needed."""
import argparse
import hashlib
import itertools
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOW = "qwen4-r2-effort"
Q4 = "qwen4-r2"
GL = "glimmer-r5"
FN = "flash-next-r2"


def check(observed, expected, label):
    if observed != expected:
        raise ValueError(f"{label}: {observed!r} != {expected!r}")


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def read(model, name):
    return json.loads((ROOT / "results" / model / (name + ".json")).read_text())


def measure(calls):
    total = sum(c["output"] + c["reasoning"] for c in calls)
    seconds = sum(c["decode_ms"] for c in calls) / 1000
    prefill = sum(c["prompt_ms"] for c in calls) / 1000
    return total, seconds, prefill, total / seconds


def audit(row, task):
    calls, run, summary = row["calls"], row["run"], row["summary"]
    fixture = "pr189-review" if task == "review" else task
    prompt = (ROOT / "tasks" / fixture / "prompt.txt").read_bytes()
    if task != "review":  # The coding runner strips the final newline.
        prompt = prompt.strip()
    check(hashlib.sha256(prompt).hexdigest(), run["prompt_sha256"], fixture)
    for field, key in [("reasoning", "reasoning"), ("cached", "cached"), ("fresh", "uncached")]:
        check(sum(c[field] for c in calls), summary[key], key)
    tokens, seconds, prefill, speed = measure(calls)
    check(tokens, summary["generated"], "generated")
    elapsed = run["elapsed_s" if task == "review" else "charged_s"]
    print(f"{task:7} {elapsed:8.3f}s  {tokens:7,} generated  {seconds:8.3f}s decode  "
          f"{prefill:7.3f}s prefill  {speed:5.2f} tok/s")
    return elapsed


def loops():
    histories = read(LOW, "step-shapes")
    for name, row in [("low", read(LOW, "upsert")), ("off", read(LOW, "off")),
                      ("xhigh", read(Q4, "upsert")), ("glimmer", read(GL, "upsert"))]:
        steps = histories[name]
        calls = row["calls"]
        check(len(steps), len(calls), "step count")
        check(sum(len(s["actions"]) for s in steps), row["summary"]["tool_actions"], "actions")
        # Each local integer denotes the same tool, arguments, status and output
        # within a run. Order is unimportant for parallel calls. Keep duplicates.
        keys = [tuple(sorted(s["actions"])) for s in steps]
        alerts = []
        for key, group in itertools.groupby(range(len(keys)), key=keys.__getitem__):
            ids = list(group)
            if key and len(ids) >= 3:
                alerts.append((ids[0] + 1, ids[-1] + 1))
        check(alerts, [(31, 206)] if name == "off" else [], name)
        if name == "off":
            check(steps[32]["end_ms"], 123368, "first alert, ms")
            check(measure(calls[:33])[0], 5321, "tokens to first alert")
            check([i for i, key in enumerate(keys[:30], 1) if key == keys[30]], [29], "earlier pair")
            check({c["output"] for c in calls[30:]}, {438}, "tokens per round")
            repeated = [calls[28], *calls[30:]]
            check(sum(r["fresh"] for r in calls[30:]), 4094, "fresh during streak")
            check(sum(r["draft_accepted"] for r in repeated), 59477, "drafts accepted")
            check(sum(r["draft_offered"] for r in repeated), 60890, "drafts offered")
            n, seconds, _, rate = measure(calls[30:])
            check((n, round(rate, 1)), (77088, 102.8), "streak")
            print(f"Repeated pair: {n:,} tokens in {seconds:.3f}s of decoding. "
                  f"Alert at step 33. Last {n - 3 * 438:,} tokens came after it.")


def coding():
    # Keep whole calls together. A 50% reasoning share is in the second bucket.
    reference = {
        Q4: (426482, 73.05, 6636.224, ((109, 78.70), (92, 72.35))),
        GL: (73288, 49.47, 2331.932, ((92, 81.09), (26, 35.89))),
        FN: (83680, 34.27, 3010.343, ((57, 37.79), (34, 32.87))),
    }
    for model, (expected, rate, elapsed, groups) in reference.items():
        rows = [read(model, task) for task in ("upsert", "checks")]
        calls = rows[0]["calls"] + rows[1]["calls"]
        check([r["grade"]["acceptance"]["passed"] for r in rows], [14, 13], model)
        wall = sum(r["run"]["charged_s"] for r in rows)
        tokens, decode, prefill, tps = measure(calls)
        check((tokens, round(tps, 2), round(wall, 3)), (expected, rate, elapsed), model)
        print(f"{model}: {tokens:,} / {decode:.3f}s = {tps:.2f} tok/s, "
              f"handoff in {wall:.3f}s, twice decode speed alone gives {wall - decode / 2:.3f}s")
        if model == GL:
            print(f"Twice prefill: {wall - prefill / 2:.3f}s, 70 tok/s: {wall - decode + tokens / 70:.3f}s, "
                  f"both: {wall - decode + tokens / 70 - prefill / 2:.3f}s")
        if model == Q4:
            check(sum(r["reasoning"] for r in calls), 370777, model)
        for heavy, expected_group in zip((False, True), groups):
            subset = [c for c in calls if (c["reasoning"] >= c["output"]) == heavy]
            n, t, _, speed = measure(subset)
            check((len(subset), round(speed, 2)), expected_group, f"{model} group")
            print(f"  {len(subset)} calls: {n:,} tokens over {t:.2f}s = {speed:.2f} tok/s, "
                  f"{t / decode:.1%} of decode time")
            if model == GL:
                accepted = sum(c["draft_accepted"] for c in subset)
                offered = sum(c["draft_offered"] for c in subset)
                check(round(100 * accepted / offered, 2), 21.27 if heavy else 49.81, "accepted drafts")
                print(f"  {accepted / offered:.2%} of proposals accepted")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, help="optionally replay low on a local sqlite-utils clone")
    parser.add_argument("--image", default="qwen-coding-replay:20261204")
    args = parser.parse_args()
    up, off, rv = (read(LOW, n) for n in ("upsert", "off", "review"))
    old = read(Q4, "upsert")
    for r, effort in ((up, "low"), (off, "off"), (rv, "low")):
        check(r["params"]["reasoning_effort"], effort, "effort")
        check(r["thinking"], effort != "off", "thinking")
        check(r["binary_sha256"], old["binary_sha256"], "worker")
        check(r["run"]["opencode_sha256"], old["run"]["opencode_sha256"], "OpenCode")
        check(r["run"].get("base"), None if r is rv else old["run"]["base"], "base")
    check(digest(ROOT / "patches" / LOW / "upsert.patch"), up["run"]["patch_sha256"], "patch")
    check(off["run"]["patch_sha256"], hashlib.sha256(b"").hexdigest(), "empty diff")
    check(up["grade"]["acceptance"]["passed"], 14, "acceptance")
    check(up["boundary"]["limit_1077"]["trigger_count"], 100, "retry")
    check(read(Q4, "review")["run"]["head"], rv["run"]["head"], "identical review")
    for name, data, task in [("xhigh", old, "upsert"), ("low", up, "upsert"),
                             ("off", off, "upsert"), ("Glimmer", read(GL, "upsert"), "upsert"),
                             ("xhigh", read(Q4, "review"), "review"), ("low", rv, "review"),
                             ("Flash", read(FN, "review"), "review"), ("Glimmer", read(GL, "review"), "review")]:
        print(f"{name:8}", end=" ")
        audit(data, task)
    for model in (Q4, LOW, GL, FN):
        review = read(model, "review")
        check(review["run"]["head"], rv["run"]["head"], model)
        result = review["rubric"]
        check((result["verdict"], result["targets"], result["possible"]),
              ("Block" if model == GL else "Merge", 0 if model == LOW else 1, 4), model)
    for row, total in ((old, 167706), (up, 36614)):
        green = next(s["elapsed_s"] for s in row["snapshots"]
                     if (s["acceptance"], s["regression"]) == (14, 157))
        before = sum(c["reasoning"] for c in row["calls"] if c["elapsed_s"] < green)
        check(before, total, "reasoning by first passing sample")
    loops()
    coding()
    if args.upstream:
        from verify_glimmer_qwen import replay
        from probe_batch_boundaries import run
        replay(LOW, "upsert", up, args)
        observed = run(args, LOW)
        check(observed.pop("production_sha256"), up["production_sha256"], "implementation")
        check(observed, up["boundary"], "limits")
        print("Low patch, held-out tests, full suite, order checks and SQL limits verified.")


if __name__ == "__main__":
    main()

"""Replay a recorded patch against pinned sqlite-utils snapshots and check the scorecard."""
import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CARD = json.loads((ROOT / "results/scorecard.json").read_text())
MODELS = ("qwen4", "flash-next-2p")
ARMS = ("baseline", "upstream", *MODELS)


def snapshot(repo, revision, dest):
    dest.mkdir()
    with tempfile.TemporaryFile() as archive:
        subprocess.run(["git", "-C", str(repo), "archive", revision], stdout=archive, check=True)
        archive.seek(0)
        subprocess.run(["tar", "-xf", "-", "-C", str(dest)], stdin=archive, check=True)


def apply_files(dest, model, task, prefix):
    subprocess.run(["git", "apply", "--whitespace=nowarn", "--include=" + prefix + "/**",
                    str(ROOT / "patches" / model / (task + ".patch"))], cwd=dest, check=True)


def grade(checkout, image, task, stage, *options):
    output = subprocess.check_output([
        "docker", "run", "--rm", "--network", "none", "--user", f"{os.getuid()}:{os.getgid()}",
        "-e", "HOME=/tmp", "-e", "PIP_NO_INDEX=1", "-v", f"{checkout}:/work", "-w", "/work",
        "-v", f"{ROOT / 'tasks' / task}:/fixtures:ro",
        "-v", f"{ROOT / 'scripts/grade_checkout.py'}:/grade.py:ro", image,
        "python", "/grade.py", task, stage, *options,
    ], text=True)
    return json.loads(output)


def check(label, actual, expected):
    if actual != expected:
        raise ValueError(f"{label} differs from the scorecard\nExpected {expected}\nObserved {actual}")


def verify_result(arm, task, observed, full):
    record = CARD["results"][arm][task]
    summary = []
    for group, expected in record["scored"].items():
        got = observed[group]
        for field in ("passed", "total", "skipped"):
            check(group + "/" + field, got[field], expected[field])
        check(group + "/failures", sorted(got["failed"]), sorted(expected["failed"]))
        check(group + "/errors", got["errors"], [])
        check(group + "/exit", got["rc"], int(bool(expected["failed"])))
        summary.append(f"{group} {got['passed']}/{got['total']}")
    if full and "full" in record:
        got, expected = observed["full"], record["full"]
        for field in ("passed", "total", "skipped", "rc"):
            check("full/" + field, got[field], expected[field])
        check("full/errors", got["errors"] + got["failed"], [])
        summary.append(f"full {got['passed']} passed, {got['skipped']} skipped")
    if "batch_probe" in observed:
        check("mixed-batch probe", observed["batch_probe"], record["mixed_batch_probe"])
        sizes = observed["batch_probe"]["statement_sizes"]
        shape = ", ".join(f"{size['statements']} × {size['rows_per_statement']}" for size in sizes)
        summary.append(f"SQL statements × rows per statement: {shape}")
    if "sequence_probe" in observed:
        got = observed["sequence_probe"]
        expected_failures = [case for case in record["scored"]["acceptance"]["failed"]
                             if not case.startswith('test_literal_options[')] if arm == "flash-next-2p" else record["scored"]["acceptance"]["failed"]
        check("sequence probe failures", sorted(got["failed"]), sorted(expected_failures))
        check("sequence probe errors", got["errors"], [])
        check("sequence probe total", got["total"], record["scored"]["acceptance"]["total"])
        check("sequence probe passes", got["passed"], got["total"] - len(expected_failures))
        check("sequence probe exit", got["rc"], int(bool(expected_failures)))
        summary.append(f"sequence probe {got['passed']}/{got['total']}")
    print(f"{arm} {task}: " + ", ".join(summary), flush=True)


def replay(repo, arm, task, args, tmp):
    record = CARD["results"][arm][task]
    rev = CARD["tasks"][task]["reference" if arm == "upstream" else "base"]
    with tempfile.TemporaryDirectory(dir=tmp) as case:
        dest = Path(case) / "checkout"
        snapshot(repo, rev, dest)
        options = []
        if arm in MODELS:
            apply_files(dest, arm, task, "sqlite_utils")
            options.append("--probe")
        if args.full and "full" in record:
            options.append("--full")
        verify_result(arm, task, grade(dest, args.image, task, "score", *options), args.full)
        authored = record.get("model_tests", {})
        nodes = authored.get("test_functions", [])
        if not (args.author_tests and nodes):
            return
        for variant in ("base", "candidate"):
            test_tree = Path(case) / variant
            snapshot(repo, rev, test_tree)
            apply_files(test_tree, arm, task, "tests")
            if variant == "candidate":
                apply_files(test_tree, arm, task, "sqlite_utils")
            got = grade(test_tree, args.image, task, "author-tests", "--nodes", *nodes)["author_tests"]
            counts = {"pass": got["passed"], "fail": len(got["failed"]), "error": len(got["errors"]),
                      "skip": got["skipped"], "rc": got["rc"]}
            check("author tests on " + variant, counts, authored[variant])
            print(f"  author tests on {variant}: {counts}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=("all", *CARD["tasks"]), default="all")
    parser.add_argument("--arm", choices=("all", *ARMS), default="all")
    parser.add_argument("--image", default="qwen-coding-replay:20261204")
    parser.add_argument("--upstream", type=Path, help="existing git clone with all pinned commits")
    parser.add_argument("--full", action="store_true", help="also check all recorded full-suite baselines")
    parser.add_argument("--author-tests", action="store_true", help="also replay tests added by the models")
    parser.add_argument("--probe", action="store_true", help="include the task-specific diagnostic when grading an independent patch")
    parser.add_argument("--patch", type=Path, help="grade an independent patch and print observed scores")
    args = parser.parse_args()
    if args.probe and not args.patch:
        parser.error("--probe is for an independent --patch; recorded model replays already include their probe")
    if args.patch and (args.task == "all" or args.arm != "all" or args.author_tests):
        parser.error("--patch requires one --task and uses its own candidate")

    with tempfile.TemporaryDirectory(prefix="qwen-sqlite-replay-") as work:
        tmp = Path(work)
        repo = args.upstream.resolve() if args.upstream else tmp / "upstream.git"
        if args.upstream is None:
            subprocess.run(["git", "clone", "--quiet", "--bare", CARD["repository"] + ".git", str(repo)], check=True)
        if args.patch:
            checkout = tmp / "candidate"
            snapshot(repo, CARD["tasks"][args.task]["base"], checkout)
            patch = args.patch.resolve()
            if patch.stat().st_size:
                subprocess.run(["git", "apply", "--whitespace=nowarn", "--include=sqlite_utils/**",
                                str(patch)], cwd=checkout, check=True)
            options = ["--full"] if args.full else []
            if args.probe:
                options.append("--probe")
            print(json.dumps(grade(checkout, args.image, args.task, "score", *options), indent=2))
            return
        for task in CARD["tasks"] if args.task == "all" else (args.task,):
            for arm in ARMS if args.arm == "all" else (args.arm,):
                replay(repo, arm, task, args, tmp)
    print("All requested results match the recorded evidence.", flush=True)


if __name__ == "__main__":
    main()

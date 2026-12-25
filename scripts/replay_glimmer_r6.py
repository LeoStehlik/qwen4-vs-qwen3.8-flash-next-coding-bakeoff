"""Verify the frozen R5/R6 SQLite submissions. Optionally replay in the offline CPU image."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

from replay import CARD, ROOT, grade, snapshot
from verify_flash_next_r2 import check, production_patch, read, sha

DATA = ROOT / "results/glimmer-r6"
RAW = DATA / "raw"
FIXES = ("old6", "long", "pack", "prove")


def source_for(run):
    key, task = run["trial"], run["task"]
    check("SQLite revision", run["spec"]["base"], CARD["tasks"][task]["base"])
    if key == "old5":
        data = (ROOT / f"patches/glimmer-r5/{task}.patch").read_bytes()
    else:
        data = (ROOT / f"patches/glimmer-comparison/{key}-{task}.patch").read_bytes()
    patch = production_patch(data)
    check(f"{key} {task} production patch SHA-256", sha(patch), run["patch_sha256"])
    return patch


def check_trace(dest, image, expected, fixed):
    """Use a fresh SQLite DB per case. Compare the entire output, including known failures."""
    cmd = ["docker", "run", "--rm", "--network", "none", "--memory", "1g", "--cpus", "1",
           "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp", "-e", "PIP_NO_INDEX=1",
           "-e", "PYTHONPATH=/work:/tmp/pkg", "-v", f"{dest}:/work", "-w", "/work",
           "-v", f"{ROOT / 'tasks/upsert/check_upserts.py'}:/check.py:ro", image, "sh", "-ec",
           "python -m pip install -q --no-index --no-build-isolation --no-deps --target /tmp/pkg . >&2"
           " && python /check.py" + (" --check-rollback" if fixed else "")]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    # The checker returns 1 for a faithful reproduction of a broken submission.
    good = (all(x["payload"] and x["trace"] for x in expected["probes"].values())
            and all(x["payload_ok"] and not x["bad_revisions"] for x in expected["revisions"]))
    if result.returncode != int(not good) or not result.stdout.strip():
        raise ValueError(f"Unexpected write probe result {result.returncode}: {result.stderr[-900:]}")
    check("SQLite version, 104 writes and 7 revision cases", json.loads(result.stdout),
          {k: expected[k] for k in ("sqlite", "probes", "revisions")})


def check_shape(dest, image, task, expected):
    probe = ROOT / "scripts/replay_flash_next_probes.py"
    cmd = ["docker", "run", "--rm", "--network", "none", "--memory", "1g", "--cpus", "1",
           "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp", "-e", "PIP_NO_INDEX=1",
           "-e", "PYTHONPATH=/work:/tmp/pkg", "-v", f"{dest}:/work", "-w", "/work",
           "-v", f"{probe}:/probe.py:ro", image, "sh", "-ec",
           "python -m pip install -q --no-index --no-build-isolation --no-deps --target /tmp/pkg . >&2"
           " && python /probe.py --inside " + task]
    result = json.loads(subprocess.check_output(cmd, timeout=180))
    if task == "upsert":
        check("SQL batch sizes and final values", result, expected["shape"])
    else:
        check("comment ownership after second rebuild",
              {k: v["valid"] for k, v in result["drops"].items()}, expected["routine"])


def replay_one(run, patch, args, fix=None):
    task, key = run["task"], run["trial"]
    label = f"{key} {task}" + (" + independent repair" if fix else "")
    with tempfile.TemporaryDirectory() as work:
        dest = Path(work) / "checkout"
        snapshot(args.upstream, run["spec"]["base"], dest)
        subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], cwd=dest, input=patch, check=True)
        if fix:
            code = dest / "sqlite_utils/db.py"
            check("original database module", sha(code.read_bytes()), fix["before_sha256"])
            subprocess.run(["git", "apply", str(DATA / f"repairs/{key}.diff")], cwd=dest, check=True)
            check("repaired database module", sha(code.read_bytes()), fix["after_sha256"])
        if task == "upsert":
            check_trace(dest, args.image, fix["results"] if fix else run, bool(fix))
        check_shape(dest, args.image, task, fix or run)
        actual = grade(dest, args.image, task, "score", *(["--full"] if args.full else []))
        expected = (fix or run)["grade"]
        for suite in ["acceptance", "regression"] + (["full"] if args.full else []):
            check(label + " " + suite, actual[suite], expected[suite])
        print(f"{label} reproduced, including expected failures", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, help="Local sqlite-utils Git repo. Enables CPU replay.")
    parser.add_argument("--image", default="qwen-coding-replay:20261204")
    parser.add_argument("--full", action="store_true", help="Also run the full original suite on each copy.")
    parser.add_argument("--trial", help="One trial, e.g. old6")
    parser.add_argument("--task", choices=["upsert", "checks"])
    args = parser.parse_args()
    if args.full and not args.upstream:
        parser.error("--full needs --upstream")
    count = repaired = 0
    for path in sorted((RAW / "runs").glob("*.json")):
        run = read(path)
        key, task = run["trial"], run["task"]
        if task == "review" or (args.task and task != args.task) or (args.trial and key != args.trial):
            continue
        patch = source_for(run)
        count += 1
        if args.upstream:
            replay_one(run, patch, args)
        if task == "upsert" and key in FIXES:
            fix = read(RAW / f"repairs/{key}.json")
            check("repair input", fix["candidate_sha256"], sha(patch))
            check("repair delta", fix["delta_sha256"], sha((DATA / f"repairs/{key}.diff").read_bytes()))
            repaired += 1
            if args.upstream:
                replay_one(run, patch, args, fix)
    if not count:
        parser.error("No such recorded SQLite run")
    if not args.task and not args.trial:
        check("submission and repair count", (count, repaired), (15, 4))
    print(f"Verified the identities of {count} submissions and {repaired} independent repairs.")


if __name__ == "__main__":
    main()

"""Run one stage in the offline replay container. The host checks expected outcomes."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

TARGETS = {
    "upsert": ["test_upsert", "test_conversions", "test_cli_insert", "test_column_casing", "test_rows"],
    "checks": ["test_introspect", "test_transform", "test_foreign_keys"],
}


def pytest_result(label, targets, env):
    xml = Path("/tmp") / (label + ".xml")
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--junitxml=" + str(xml), *targets],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    if not xml.exists():
        raise RuntimeError(proc.stdout[-4000:])
    cases = ET.parse(xml).findall(".//testcase")
    failed = [c.attrib["name"] for c in cases if c.find("failure") is not None]
    errors = [c.attrib["name"] for c in cases if c.find("error") is not None]
    skipped = sum(c.find("skipped") is not None for c in cases)
    return dict(passed=len(cases)-len(failed)-len(errors)-skipped, total=len(cases),
                skipped=skipped, failed=failed, errors=errors, rc=proc.returncode)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("task", choices=TARGETS)
    parser.add_argument("stage", choices=["score", "author-tests"])
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--probe", action="store_true")
    parser.add_argument("--nodes", nargs="+")
    args = parser.parse_args()
    env = dict(os.environ, PYTHONPATH="/work:/tmp/pkg", PATH="/tmp/pkg/bin:" + os.environ["PATH"])
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--no-index",
                    "--no-build-isolation", "--no-deps", "--target", "/tmp/pkg", "."],
                   check=True, stdout=sys.stderr, env=env)
    if args.stage == "author-tests":
        if not args.nodes:
            parser.error("--nodes is required for author-tests")
        print(json.dumps({"author_tests": pytest_result("own", args.nodes, env)}))
        return
    shutil.copyfile("/fixtures/acceptance.py", "test_withheld.py")
    scores = {"acceptance": pytest_result("acceptance", ["test_withheld.py"], env),
              "regression": pytest_result("regression",
                                          [f"tests/{name}.py" for name in TARGETS[args.task]], env)}
    if args.full:
        scores["full"] = pytest_result("full", ["tests"], env)
    if args.probe:
        if args.task == "upsert":
            out = subprocess.check_output([sys.executable, "/fixtures/batch_probe.py"], env=env, text=True)
            scores["batch_probe"] = json.loads(out)
        else:
            shutil.copyfile("/fixtures/sequence_probe.py", "test_sequence_probe.py")
            scores["sequence_probe"] = pytest_result("sequence", ["test_sequence_probe.py"], env)
    print(json.dumps(scores))


if __name__ == "__main__":
    main()

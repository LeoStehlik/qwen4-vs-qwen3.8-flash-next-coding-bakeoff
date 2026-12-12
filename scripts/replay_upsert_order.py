"""Run an unscored order probe for a production patch on the frozen upsert base."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

from replay import CARD, ROOT, snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", required=True, type=Path)
    parser.add_argument("--patch", required=True, type=Path)
    parser.add_argument("--image", default="qwen-coding-replay:20261204")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        dest = Path(temp) / "checkout"
        snapshot(args.upstream, CARD["tasks"]["upsert"]["base"], dest)
        subprocess.run(["git", "apply", "--whitespace=nowarn", "--include=sqlite_utils/**",
                        str(args.patch.resolve())], cwd=dest, check=True)
        subprocess.run([
            "docker", "run", "--rm", "--network", "none", "--user", f"{os.getuid()}:{os.getgid()}",
            "-e", "HOME=/tmp", "-e", "PYTHONPATH=/work:/tmp/pkg", "-v", f"{dest}:/work", "-w", "/work",
            "-v", f"{ROOT / 'tasks/upsert/order_probe.py'}:/probe.py:ro", args.image,
            "sh", "-ec", "python -m pip install -q --no-index --no-build-isolation --no-deps"
            " --target /tmp/pkg . >&2 && python /probe.py",
        ], check=True)


if __name__ == "__main__":
    main()

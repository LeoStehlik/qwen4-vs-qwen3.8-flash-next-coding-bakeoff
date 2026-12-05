"""Run one fresh, isolated OpenCode attempt on Linux using an existing model relay."""
import argparse
import hashlib
import json
import os
import sqlite3
import stat
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

from replay import CARD, ROOT, snapshot


def session_usage(home, prompt):
    path = next(home.rglob("opencode.db"), None)
    if path is None:
        return {}
    with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
        for sid, begin, end, outcome in db.execute(
            "select id,time_created,time_updated,idle_outcome from session_v2 order by time_created desc"
        ):
            rows = [(kind, json.loads(raw)) for kind, raw in db.execute(
                "select type,data from session_message where session_id=? order by seq", (sid,)
            )]
            if any(k == "user" and m.get("text") == prompt for k, m in rows):
                answers = [m for k, m in rows if k == "assistant"]
                return {"session_last_update_seconds": (end-begin)/1000, "idle_outcome": outcome,
                        "assistant_rows": len(answers),
                        "recorded_generated_tokens": sum(m.get("tokens", {}).get("output", 0)
                                                         + m.get("tokens", {}).get("reasoning", 0)
                                                         for m in answers)}
    return {}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", choices=("qwen4", "flash-next-2p"), required=True)
    parser.add_argument("--task", choices=CARD["tasks"], required=True)
    parser.add_argument("--upstream", type=Path, required=True, help="local clone of sqlite-utils")
    parser.add_argument("--output", type=Path, required=True, help="new directory for this attempt")
    parser.add_argument("--opencode", type=Path, required=True, help="OpenCode 2.3.2 Linux binary")
    parser.add_argument("--socket", type=Path, required=True, help="Unix socket forwarding to model HTTP server")
    parser.add_argument("--model-id", help="override the model ID exposed by your endpoint")
    parser.add_argument("--image", default="qwen-coding-replay:20261204")
    args = parser.parse_args()
    binary, relay = args.opencode.resolve(), args.socket.resolve()
    if not binary.is_file() or not os.access(binary, os.X_OK) or not stat.S_ISSOCK(relay.stat().st_mode):
        parser.error("An executable OpenCode binary and a listening Unix socket are required")
    os.umask(0o077)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    work, home = output/"checkout", output/"agent-home"
    home.mkdir()
    snapshot(args.upstream.resolve(), CARD["tasks"][args.task]["base"], work)
    git = ["git", "-C", str(work), "-c", "user.name=Benchmark", "-c", "user.email=benchmark@localhost"]
    for action in (["init","-q"], ["add","-f","."], ["commit","-qm","Initial checkout"]):
        subprocess.run(git+action, check=True)
    settings = json.loads((ROOT / "environment/serving.json").read_text())["agent"]
    body = {k:settings[k] for k in ("temperature","top_p","top_k","min_p","presence_penalty","repeat_penalty","chat_template_kwargs")}
    if args.arm == "flash-next-2p":
        body["reasoning_effort"] = "xhigh"
    model = args.model_id or CARD["results"][args.arm][args.task]["opencode"]["model"]
    prompt = (ROOT / "tasks" / args.task / "prompt.txt").read_text().strip()
    config = {"providers":{"local":{"name":"Benchmark","package":settings["provider_package"],
              "settings":{"baseURL":"http://127.0.0.1:18084/v1","apiKey":os.environ.get("BENCH_MODEL_KEY","local")},
              "compatibility":settings["compatibility"],"models":{model:{"name":model,
              "limit":{"context":settings["context_limit"],"output":settings["output_limit"]},
              "capabilities":{"tools":True,"temperature":True,"input":["text"],"output":["text"],
                              "reasoning":{"supported":True}},"body":body}}}},"model":"local/"+model}
    container = "qwen-attempt-" + uuid.uuid4().hex[:12]
    shell = """set -eu
socat TCP4-LISTEN:18084,bind=127.0.0.1,fork,reuseaddr UNIX-CONNECT:/model.sock &
pip install -q --no-index --no-build-isolation --no-deps --target /tmp/pkg .
exec opencode run --standalone --auto --model "local/$1" --format json "$2"
"""
    with tempfile.TemporaryDirectory() as private:
        cfg = Path(private)/"opencode.json"
        cfg.write_text(json.dumps(config))
        launch = ["docker","run","--rm","--name",container,"--network","none","--cap-drop","ALL",
                  "--security-opt","no-new-privileges","--pids-limit","1024","--user",f"{os.getuid()}:{os.getgid()}",
                  "-e","HOME=/benchhome","-e","OPENCODE_CONFIG=/config/opencode.json","-e","GIT_CONFIG_NOSYSTEM=1",
                  "-e","PYTHONPATH=/work:/tmp/pkg","-e","PATH=/tmp/pkg/bin:/opt/venv/bin:/usr/local/bin:/usr/bin:/bin",
                  "-e","PIP_NO_INDEX=1","-v",f"{work}:/work","-v",f"{home}:/benchhome","-w","/work",
                  "-v",f"{cfg}:/config/opencode.json:ro","-v",f"{binary}:/usr/local/bin/opencode:ro",
                  "-v",f"{relay}:/model.sock:ro",args.image,"sh","-c",shell,"attempt",model,prompt]
        start = time.monotonic()
        try:
            with (output/"events.ndjson").open("w") as log, (output/"stderr.log").open("w") as err:
                rc = subprocess.run(launch, stdout=log, stderr=err, timeout=CARD["limit_seconds"]).returncode
        except subprocess.TimeoutExpired:
            rc = 124
        finally:
            subprocess.run(["docker","stop","-t","5",container], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(git+["add","-N","."], check=True)
            with (output/"changes.patch").open("wb") as f:
                subprocess.run(git+["diff","--binary","HEAD"], stdout=f, check=True)
    stats = {"arm":args.arm, "task":args.task, "model":model, "exit":rc, "timed_out":rc==124,
             "wall_seconds_including_cleanup":round(time.monotonic()-start,1),
             "prompt_sha256_sent":hashlib.sha256(prompt.encode()).hexdigest(), **session_usage(home,prompt)}
    (output/"stats.json").write_text(json.dumps(stats,indent=2)+"\n")
    print(json.dumps(stats,indent=2))
    if not stats.get("assistant_rows") or (rc==0 and stats.get("idle_outcome")!="succeeded"):
        raise SystemExit("OpenCode did not finish normally. See the attempt logs.")
    raise SystemExit(rc)


if __name__ == "__main__":
    main()

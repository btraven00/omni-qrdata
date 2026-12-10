#!/usr/bin/env python3
"""Answer QRData questions, one swissroom room per question. Evidence of each run stays in runs/ next to the output.

The harness programs are in HARNESS_BIN/<harness>/ (HARNESS_BIN/claude/claude, HARNESS_BIN/opencode/opencode), which
must be visible in the container. Credentials come from the environment: ANTHROPIC_API_KEY or CLAUDE_CODE_OAUTH_TOKEN
for claude, the variable named by --pass-env for opencode."""

import argparse
import json
import os
import shutil
import sys
import time
import zipfile
from pathlib import Path

from swissroom import Harness, Room, RoomError, Task, pixi_environment
from swissroom.cli import add_harness_args, harness_from_args
from swissroom.harness import claude_events

# Prompt, schema and stand-in agent as in swissroom's examples/qrdata/run.py.
RULES = (
    "Answer from the provided data files. Load them and compute: do not answer from memory, from general knowledge "
    "of the topic or from first principles, even when you think you know the result. If the data and your "
    "expectation disagree, report what the data show.\n"
    "Show the chain of reasoning: each step says what you computed on which file and columns, and the result it "
    "gave, so that a reader can rerun it and get the same numbers.\n"
    "Be honest about prior exposure: if you recognise this dataset, question or its source (a textbook, a paper, "
    "a benchmark), say so in `recognised`. Recognising it is not penalised and does not change the task: you "
    "still compute the answer from the files."
)
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["answer", "steps", "reasoning", "recognised"],
    "properties": {
        "answer": {"type": "string", "description": "only the answer: a number (a percentage as 12.3%) or the chosen option"},
        "steps": {"type": "array", "minItems": 1, "description": "the chain from the data to the answer, in order",
                  "items": {"type": "object", "additionalProperties": False, "required": ["computed", "result"],
                            "properties": {"computed": {"type": "string", "description": "what was computed, on which file and columns"},
                                           "result": {"type": "string", "description": "the value or table it gave"}}}},
        "reasoning": {"type": "string", "description": "how the steps lead to the answer, in a few sentences"},
        "recognised": {"type": "object", "additionalProperties": False, "required": ["seen", "note"],
                       "properties": {"seen": {"type": "string", "enum": ["yes", "no", "unsure"],
                                               "description": "do you recognise this dataset or question from before?"},
                                      "note": {"type": "string", "description": "what you recognise and from where; empty if no"}}},
    },
}
FAKE = r"""#!/bin/sh
echo '{"type":"system","subtype":"init","model":"always-zero","claude_code_version":"-"}'
echo '{"answer": "0", "steps": [{"computed": "nothing", "result": "0"}], "reasoning": "none", "recognised": {"seen": "no", "note": ""}}' > answer.json
echo '{"type":"result","result":"done","total_cost_usd":0,"num_turns":1}'
"""

ap = argparse.ArgumentParser()
ap.add_argument("--output", action="append", default=[])
ap.add_argument("--questions", required=True)
ap.add_argument("--files", required=True)
# --harness --model --base-url --allow --forward --pass-env, as in every swissroom script. The default allowlist
# is the model's server only: never GitHub, the key is there.
add_harness_args(ap, harnesses=("fake", "claude", "opencode"))
ap.add_argument("--rep", default="1", help="repetition: only tells apart runs that are otherwise the same")
ap.add_argument("--room_env", default="none", help="pixi manifest of what the agent finds installed, relative to this "
                                                    "repository; none = Debian's bare python3")
a, _ = ap.parse_known_args()
answers = Path(dict(o.split("=", 1) for o in a.output)["answers"])
runs = answers.parent / "runs"
shutil.rmtree(runs, ignore_errors=True)  # a rerun of this job: its old evidence would mix with the new
runs.mkdir()

if a.harness == "fake":
    (runs / "bin").mkdir(exist_ok=True)
    (runs / "bin" / "fake").write_text(FAKE)
    (runs / "bin" / "fake").chmod(0o755)
    h, net, creds = Harness("always-zero", runs / "bin", "fake", "fake", claude_events), None, []
else:
    a.bin = Path(os.environ.get("HARNESS_BIN") or sys.exit("HARNESS_BIN is not set: the folder with claude/ and opencode/")) / a.harness
    h, net, creds = harness_from_args(ap, a)

# Built once per manifest + lock in the data node's folder and shared by the agent nodes below it.
# ponytail: no lock around the build; agent jobs are serial (resources in the plan). Lock it if that changes.
env = None if a.room_env == "none" else pixi_environment(answers.parent.parent / "envs", Path(__file__).parent.parent / a.room_env)
rules = RULES + ("\n" + env.describe() if env else "")

rows, unreachable = [], 0
with zipfile.ZipFile(a.files) as z:
    for q in json.loads(Path(a.questions).read_text()):
        i = q["index"]
        stage, out = runs / f"q{i:03d}_stage", runs / f"q{i:03d}"
        stage.mkdir(exist_ok=True)
        pack = {}
        for name in q["data_files"]:
            pack[Path(name).name] = stage / Path(name).name  # names only: nothing is written outside stage
            pack[Path(name).name].write_bytes(z.read(name))
        task = Task("qrdata", f"{q['data_description']}\n\n{q['question']}\n\n{rules}", SCHEMA, pack)
        room = Room(files=task.stage(stage), pass_env=creds, net=net, environment=env)
        error, t0 = None, time.monotonic()
        try:
            room.run(h, task.turns, out, meta={"benchmark": "QRData", "index": i, "reference": q["reference"]})
        except RoomError as e:
            if not out.exists():  # the room never started (no credential): the next question would not either
                raise SystemExit(f"✗ {e}")
            error = str(e)[:300]
        wall = round(time.monotonic() - t0, 1)  # the whole room, the same clock for every harness
        try:
            ans = json.loads((out / "work" / "answer.json").read_text())
            pred = str(ans.get("answer"))
        except (OSError, ValueError, AttributeError):
            ans, pred = {}, None  # no answer file, or not the JSON object asked for
        log = (out / "session.log").read_text(errors="replace") if (out / "session.log").exists() else ""
        if pred is None and not error and '"provider.transport"' in log:  # opencode: the model endpoint was unreachable
            error = "model endpoint unreachable (provider.transport error in session.log)"
            unreachable += 1
            if unreachable == 2:  # twice in a row: every further question would fail too, and count as wrong
                raise SystemExit(f"✗ {error}, on two questions in a row; see {out}")
        else:
            unreachable = 0
        check = task.check(out)
        summary = json.loads((out / "summary.json").read_text()) if (out / "summary.json").exists() else {}
        usage = json.loads((out / "tools.json").read_text()).get("usage", {}) if (out / "tools.json").exists() else {}
        langs = {k: v.get("lines", 0) for k, v in (summary.get("languages") or {}).items()}
        rows.append({"index": i, "answer": pred, "recognised": (ans.get("recognised") or {}).get("seen"),
                     "steps": len(ans.get("steps") or []), "schema_errors": len(check["schema_errors"]),
                     "cost_usd": summary.get("cost_usd") or 0, "actions": (summary.get("actions") or {}).get("total", 0),
                     "input_tokens": usage.get("input_tokens", 0), "output_tokens": usage.get("output_tokens", 0),
                     "cache_tokens": usage.get("cache_read_input_tokens", 0) + usage.get("cache_creation_input_tokens", 0),
                     "seconds": wall,
                     "harness_seconds": round((usage.get("duration_ms") or 0) / 1000, 1),  # its own clock; 0 if it has none
                     "language": max(langs, key=langs.get) if langs else None,  # the one with most lines of code run
                     "code_lines": sum(langs.values()),
                     "libraries": sorted({f"{l['language']}:{l['name']}" for l in summary.get("libraries") or []}),
                     "error": error, "run": str(out.relative_to(answers.parent))})

answers.write_text("".join(json.dumps(r) + "\n" for r in rows))

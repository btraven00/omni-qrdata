#!/usr/bin/env python3
"""Answer QRData questions, one swissroom room per question. Evidence of each run stays in runs/ next to the output.

The harness binary comes from the folder named by HARNESS_BIN (bind it into the container); the credential from
ANTHROPIC_API_KEY or CLAUDE_CODE_OAUTH_TOKEN (claude) or SWIFTSERVE_API_KEY (opencode)."""

import argparse
import json
import os
import sys
import zipfile
from pathlib import Path

# Apptainer mounts its root "unbindable", and bubblewrap cannot bind from it. A private copy of the mount table
# lifts that. ponytail: belongs in swissroom's Room; move it there when a second caller needs it.
if not os.environ.get("QR_UNSHARED") and any(
        l.split()[4] == "/" and "unbindable" in l.split(" - ")[0] for l in open("/proc/self/mountinfo")):
    os.environ["QR_UNSHARED"] = "1"
    os.execvp("unshare", ["unshare", "--user", "--map-current-user", "--mount", "--propagation", "private",
                          sys.executable, *sys.argv])

from swissroom import Harness, Net, Room, RoomError, Task, claude, environment, opencode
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
ap.add_argument("--harness", choices=["fake", "claude", "opencode"], default="fake")
ap.add_argument("--model", default="claude-sonnet-5-5")
ap.add_argument("--allow", default="api.anthropic.com", help="hosts the room may reach, comma-separated; never GitHub: the key is there")
ap.add_argument("--python_packages", default="none", help="comma-separated, installed for the agent; none = Debian's bare python3")
a, _ = ap.parse_known_args()
answers = Path(dict(o.split("=", 1) for o in a.output)["answers"])
runs = answers.parent / "runs"
runs.mkdir(exist_ok=True)

if a.harness == "fake":
    (runs / "bin").mkdir(exist_ok=True)
    (runs / "bin" / "fake").write_text(FAKE)
    (runs / "bin" / "fake").chmod(0o755)
    h, net, creds = Harness("always-zero", runs / "bin", "fake", "fake", claude_events), None, []
else:
    bin = os.environ.get("HARNESS_BIN") or sys.exit("HARNESS_BIN is not set: the folder with the harness binary")
    h = claude(a.model, Path(bin)) if a.harness == "claude" else opencode(a.model, Path(bin))
    net = Net(allow=a.allow.split(","))
    creds = ["ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN"] if a.harness == "claude" else ["SWIFTSERVE_API_KEY"]

# ponytail: one environment per node (about a minute and 300 MB each); share a cache folder if nodes multiply
env = None if a.python_packages == "none" else environment(runs / "envs", python=a.python_packages.split(","))
rules = RULES + ("\n" + env.describe() if env else "")

rows = []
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
        error = None
        try:
            room.run(h, task.turns, out, meta={"benchmark": "QRData", "index": i, "reference": q["reference"]})
        except RoomError as e:
            if not out.exists():  # the room never started (no credential): the next question would not either
                raise SystemExit(f"✗ {e}")
            error = str(e)[:300]
        try:
            ans = json.loads((out / "work" / "answer.json").read_text())
            pred = str(ans.get("answer"))
        except (OSError, ValueError, AttributeError):
            ans, pred = {}, None  # no answer file, or not the JSON object asked for
        check = task.check(out)
        summary = json.loads((out / "summary.json").read_text()) if (out / "summary.json").exists() else {}
        rows.append({"index": i, "answer": pred, "recognised": (ans.get("recognised") or {}).get("seen"),
                     "steps": len(ans.get("steps") or []), "schema_errors": len(check["schema_errors"]),
                     "cost_usd": summary.get("cost_usd") or 0, "actions": (summary.get("actions") or {}).get("total", 0),
                     "error": error, "run": str(out.relative_to(answers.parent))})

answers.write_text("".join(json.dumps(r) + "\n" for r in rows))

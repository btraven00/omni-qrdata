#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["swissroom"]
# ///
"""Pick agent jobs of the benchmark and inspect their runs with swissroom.

  scripts/runs.py            # pick, then swissroom-evidence: programs, libraries, tokens per question, as a table
  scripts/runs.py --browser  # pick one, then open its runs as notebooks in the browser (swissroom-watch)
  scripts/runs.py --browser --port 9000   # further options go to swissroom-watch
  scripts/runs.py --out OTHER           # another output folder than out/

Works while the benchmark runs."""

import json
import socket
import sys
import threading
import webbrowser
from pathlib import Path

from swissroom import evidence, watch

args = sys.argv[1:]
live = "--browser" in args
out = Path(args[args.index("--out") + 1]) if "--out" in args else Path("out")
rest = [a for i, a in enumerate(args) if a not in ("--browser", "--out") and (i == 0 or args[i - 1] != "--out")]
jobs = sorted(out.glob("data.*/agent.*/runs"), key=lambda r: r.stat().st_mtime)
if not jobs:
    sys.exit(f"no runs under {out}/: run the benchmark first")

for i, r in enumerate(jobs, 1):
    p = json.loads((r.parent / "parameters.json").read_text())
    d = json.loads((r.parents[1] / "parameters.json").read_text())
    done = len(list(r.glob("q[0-9][0-9][0-9]/summary.json")))
    print(f"{i:3}  {p.get('harness', ''):9} {p.get('model', ''):22} rep {p.get('rep', '-'):<3} "
          f"n={d.get('n')} seed={d.get('seed')}  {done} questions done  {r.parent.relative_to(out)}")

try:
    answer = input("\nwhich? " + ("a number: " if live else "numbers, or 'all': ")).split()
    picked = jobs if answer == ["all"] else [jobs[int(a) - 1] for a in answer if int(a) > 0]
except (ValueError, IndexError, EOFError, KeyboardInterrupt):
    sys.exit("\nnothing picked")
if not picked:
    sys.exit("nothing picked")

if live:
    if "--port" not in rest:  # the first free port from 8765 on: another viewer may be running
        port = 8765
        while socket.socket().connect_ex(("127.0.0.1", port)) == 0:
            port += 1
        rest += ["--port", str(port)]
    url = f"http://127.0.0.1:{rest[rest.index('--port') + 1]}/"
    print(url, "(Ctrl-C to stop)", flush=True)
    threading.Timer(1, webbrowser.open, [url]).start()  # once the server below is up
    sys.argv = ["swissroom-watch", str(picked[0]), *rest]
    watch.main()
else:
    sys.argv = ["swissroom-evidence", *(str(q) for r in picked for q in sorted(r.glob("q[0-9][0-9][0-9]")))]
    evidence.main()

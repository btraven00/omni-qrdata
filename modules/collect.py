#!/usr/bin/env python3
"""Gather every scores.jsonl of the run into two tables: one row per run, one row per question of each run.
Runs are labelled from the lineage (the parameters of the data and agent nodes), not from paths."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--output", action="append", default=[])
ap.add_argument("--from-files", dest="from_files", required=True)
a, _ = ap.parse_known_args()
out = dict(o.split("=", 1) for o in a.output)


def rate(rows):
    return round(sum(r["correct"] for r in rows) / len(rows), 4) if rows else ""


runs, questions = [], []
for m in json.loads(Path(a.from_files).read_text())["members"]:
    stage = {l["stage"]: l["parameters"] or {} for l in m["lineage"]}
    label = {"harness": stage["agent"].get("harness"), "model": stage["agent"].get("model"),
             "room_env": stage["agent"].get("room_env"), "rep": stage["agent"].get("rep", 1),
             "n": stage["data"].get("n"), "seed": stage["data"].get("seed")}
    rows = [json.loads(l) for l in Path(m["files"]["scores"]).read_text().splitlines()]
    runs.append({**label, "questions": len(rows), "answered": sum(r["answer"] is not None for r in rows),
                 "correct": sum(r["correct"] for r in rows), "accuracy": rate(rows),
                 "accuracy_numerical": rate([r for r in rows if r["type"] == "numerical"]),
                 "accuracy_multiple_choice": rate([r for r in rows if r["type"] == "multiple_choice"]),
                 "accuracy_statistics": rate([r for r in rows if r["category"] == "statistics"]),
                 "accuracy_causality": rate([r for r in rows if r["category"] == "causality"]),
                 "recognised": sum(r["recognised"] == "yes" for r in rows),
                 "errors": sum(bool(r["error"]) for r in rows),
                 "actions": sum(r["actions"] for r in rows), "cost_usd": round(sum(r["cost_usd"] for r in rows), 4),
                 **{k: sum(r[k] for r in rows) for k in ("input_tokens", "output_tokens", "cache_tokens", "code_lines")},
                 "seconds": round(sum(r["seconds"] for r in rows), 1),
                 # preferred: the main language of most questions; libraries: distinct ones over the run
                 "language": (Counter(r["language"] for r in rows if r["language"]).most_common(1) or [("", 0)])[0][0],
                 "libraries": len({l for r in rows for l in r["libraries"]}),
                 "dir": m["dir"]})
    questions += [{**label, **{k: r[k] for k in ("index", "type", "category", "gold", "answer", "correct", "recognised",
                                                  "steps", "actions", "cost_usd", "input_tokens", "output_tokens",
                                                  "cache_tokens", "seconds", "language", "code_lines", "error")},
                   "libraries": ",".join(r["libraries"]), "keywords": ";".join(r["keywords"])} for r in rows]

for path, table in ((out["runs_tsv"], runs), (out["questions_tsv"], questions)):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, table[0].keys(), delimiter="\t")
        w.writeheader()
        w.writerows(sorted(table, key=lambda r: json.dumps(list(r.values()), default=str)))
print(f"{len(runs)} runs, {len(questions)} answers")

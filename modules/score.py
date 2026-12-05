#!/usr/bin/env python3
"""Score answers against the key with QRData's own rule.

  ./score.py --selftest"""

import argparse
import json
import re
import sys
from pathlib import Path


def number(text: str):
    """The first number in text; a percentage becomes a fraction (5.36% -> 0.0536)."""
    m = re.search(r"-?\d+\.?\d*%?", text)
    if not m:
        return None
    return float(m[0][:-1]) / 100 if m[0].endswith("%") else float(m[0])


def score(kind: str, gold: str, pred) -> bool:
    """A number within 3% of the key, or the answer starting with the keyed choice."""
    gold, pred = gold.lower(), (pred or "").lower().strip()
    if kind == "numerical":
        g, p = number(gold), number(pred)
        return p is not None and min(g * 0.97, g * 1.03) < p < max(g * 0.97, g * 1.03)
    return pred.startswith(gold)


if "--selftest" in sys.argv:
    assert score("numerical", "5.36%", "0.054") and score("numerical", "-2", "about -2.05")
    assert not score("numerical", "100", "104") and not score("numerical", "1", None)
    assert score("multiple_choice", "B", "b) yes") and not score("multiple_choice", "B", "A")
    sys.exit(print("ok"))

ap = argparse.ArgumentParser()
ap.add_argument("--output", action="append", default=[])
ap.add_argument("--key", required=True)
ap.add_argument("--answers", required=True)
a, _ = ap.parse_known_args()
out = dict(o.split("=", 1) for o in a.output)

key = json.loads(Path(a.key).read_text())
rows = [json.loads(l) for l in Path(a.answers).read_text().splitlines()]
assert {str(r["index"]) for r in rows} == set(key), "answers and key cover different questions"
for r in rows:
    k = key[str(r["index"])]
    r.update(type=k["type"], category=k["category"], keywords=k["keywords"], gold=k["answer"], correct=int(score(k["type"], k["answer"], r["answer"])))  # 0/1: reads the same in R and Python
Path(out["scores"]).write_text("".join(json.dumps(r) + "\n" for r in rows))
print(f"{sum(r['correct'] for r in rows)} of {len(rows)} correct")

#!/usr/bin/env python3
"""Sample QRData questions: questions without answers, their data files, and the answer key apart.

QRData: Liu et al., ACL Findings 2024, https://github.com/xxxiaol/QRData, CC BY-NC 4.0. Not shipped: downloaded
at a pinned commit."""

import argparse
import io
import json
import random
import urllib.request
import zipfile
from pathlib import Path

COMMIT = "de450af45ff7101b328bb064c6b475f73414a7ed"
URL = f"https://github.com/xxxiaol/QRData/archive/{COMMIT}.zip"

ap = argparse.ArgumentParser()
ap.add_argument("--output", action="append", default=[])
ap.add_argument("--n", type=int, default=5, help="questions to sample; 0 = all")
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--type", choices=["numerical", "multiple_choice"], help="sample only this type")
a, _ = ap.parse_known_args()
out = dict(o.split("=", 1) for o in a.output)

with urllib.request.urlopen(URL) as r:
    repo = zipfile.ZipFile(io.BytesIO(r.read()))
root = f"QRData-{COMMIT}/benchmark/"
qs = json.loads(repo.read(root + "QRData.json"))
data = zipfile.ZipFile(io.BytesIO(repo.read(root + "data.zip")))

pool = [i for i, q in enumerate(qs) if not a.type or q["meta_data"]["question_type"] == a.type]
ids = sorted(random.Random(a.seed).sample(pool, min(a.n or len(pool), len(pool))))

def category(q) -> str:
    """QRData's two halves: every question is tagged with exactly one of them."""
    c = [k for k in q["meta_data"]["keywords"] if k in ("Statistics", "Causality")]
    assert len(c) == 1, (q["meta_data"]["reference"], q["meta_data"]["keywords"])
    return c[0].lower()


questions, key = [], {}
with zipfile.ZipFile(out["files"], "w", zipfile.ZIP_DEFLATED) as z:
    for i in ids:
        q = qs[i]
        questions.append({"index": i, "question": q["question"], "data_description": q["data_description"],
                          "data_files": q["data_files"], "type": q["meta_data"]["question_type"],
                          "reference": q["meta_data"]["reference"]})
        key[i] = {"answer": q["answer"], "type": q["meta_data"]["question_type"], "category": category(q),
                  "keywords": [k for k in q["meta_data"]["keywords"] if k not in ("Statistics", "Causality")]}
        for name in q["data_files"]:
            if name not in z.namelist():
                z.writestr(name, data.read(f"data/{name}"))

assert not any("answer" in q for q in questions), "the key must not reach the agent stage"
assert len(questions) == len(key) == len(ids) > 0
Path(out["questions"]).write_text(json.dumps(questions, indent=1))
Path(out["key"]).write_text(json.dumps(key, indent=1))
print(f"{len(ids)} questions: {ids}")

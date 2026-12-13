#!/usr/bin/env python3
"""Cluster traces, project them to 2D and pick the first review sample.

Needs numpy and scikit-learn. Writes graph.json and samples.json.
"""
import json
import random
import sys
from pathlib import Path

import numpy as np
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ROOT = Path(__file__).resolve().parent.parent
SEED, K, REPS, RANDOM, MAX_OUT_OF_SCOPE = 42, 8, 14, 6, 4

# usage: cluster.py [RUN] [OUTPUT_DIR]
run = sys.argv[1] if len(sys.argv) > 1 else "run2"
out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "error_discovery_data" / run
traces = [json.loads(l) for l in (ROOT / f"data/{run}/traces.jsonl").read_text().splitlines()]
if (out / "samples.json").exists():
    raise SystemExit(f"{out}/samples.json exists. Not overwriting a review in progress.")

text = TfidfVectorizer(max_features=200, stop_words="english").fit_transform(
    [t["query"] + " " + t["response"] for t in traces]).toarray()
dims = OneHotEncoder().fit_transform(
    [[t["feature"], t["scenario"]] for t in traces]).toarray()
shape = StandardScaler().fit_transform(
    [[len(t["query"]), len(t["response"]), sum(len(s["calls"]) for s in t.get("steps", [])),
      t["response"].count("\n")]
     for t in traces])
X = np.hstack([text, dims * 0.6, shape * 0.25])

km = KMeans(n_clusters=K, n_init=10, random_state=SEED).fit(X)
xy = PCA(n_components=2, random_state=SEED).fit_transform(X)
dist = km.transform(X)

# At most MAX_OUT_OF_SCOPE of the sample is out of scope.
def fits(i, chosen):
    oos = sum(traces[j]["scenario"] == "OUT_OF_SCOPE" for j in chosen)
    return traces[i]["scenario"] != "OUT_OF_SCOPE" or oos < MAX_OUT_OF_SCOPE


# Representatives: take the closest to each centroid, one cluster at a time.
ranked = [sorted(np.where(km.labels_ == c)[0], key=lambda i: dist[i, c]) for c in range(K)]
reps, depth = [], 0
while len(reps) < REPS:
    for members in ranked:
        if depth < len(members) and len(reps) < REPS and fits(members[depth], reps):
            reps.append(int(members[depth]))
    depth += 1
rng = random.Random(SEED)
pool = [i for i in range(len(traces)) if i not in reps]
rng.shuffle(pool)
extra = []
for i in pool:
    if len(extra) < RANDOM and fits(i, reps + extra):
        extra.append(i)

samples = [{"id": traces[i]["id"], "why": "cluster representative"} for i in reps]
samples += [{"id": traces[i]["id"], "why": "random"} for i in extra]
rng.shuffle(samples)  # so cluster order does not shape the reviewer's criteria

graph = [{"id": t["id"], "cluster": int(km.labels_[i]), "x": float(xy[i, 0]), "y": float(xy[i, 1])}
         for i, t in enumerate(traces)]
out.mkdir(parents=True, exist_ok=True)
(out / "graph.json").write_text(json.dumps(graph))
(out / "samples.json").write_text(json.dumps(samples, indent=1))
for name, empty in [("annotations", {}), ("patterns", {}), ("suggestions", [])]:
    path = out / f"{name}.json"
    if not path.exists():
        path.write_text(json.dumps(empty))
print(f"{len(samples)} samples (seed {SEED}), clusters:", np.bincount(km.labels_).tolist())

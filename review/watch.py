#!/usr/bin/env python3
"""Print a line when notes or reviewed marks change. Polls every 2 seconds."""
import json
import sys
import time
from pathlib import Path

path = Path(__file__).resolve().parent.parent / "error_discovery_data" / (sys.argv[1] if len(sys.argv) > 1 else "run2") / "annotations.json"


def snapshot():
    data = json.loads(path.read_text())
    notes = {(tid, n["id"]): n["text"] for tid, r in data.items() for n in r["notes"]}
    return notes, sum(r["reviewed"] for r in data.values())


old, old_reviewed = snapshot()
print(f"baseline noted_traces={len({k[0] for k in old})} reviewed={old_reviewed}", flush=True)
while True:
    time.sleep(2)
    try:
        new, reviewed = snapshot()
    except Exception as e:
        print(f"read error: {e}", flush=True)
        continue
    if (new, reviewed) != (old, old_reviewed):
        changed = [f"{k[0]}: {v}" for k, v in new.items() if old.get(k) != v]
        removed = [k[0] for k in old.keys() - new.keys()]
        noted = len({k[0] for k in new})
        print(f"changed={changed} removed={removed} noted_traces={noted} reviewed={reviewed}", flush=True)
        old, old_reviewed = new, reviewed

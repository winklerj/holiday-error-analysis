#!/usr/bin/env python3
"""Run one step of the talk: python3 demo.py [setup|queries|traces|modes|count|all]"""
import json
import sys

import analysis
import bot
import queries


def setup():
    for q in bot.EASY:
        print(f"> {q}\n  {bot.reply(q)}\n")
    print("Would you ship it?")


def show_queries():
    live = bot.DATA / "run1" / "queries.jsonl"
    if live.exists():
        source = "live model, saved"
        rows = [
            (queries.Feature[x["feature"]], queries.Recipient[x["recipient"]],
             queries.Scenario[x["scenario"]], x["query"])
            for x in map(json.loads, live.read_text().splitlines())
        ]
    else:
        source, rows = "offline templates", queries.build()
    print(f"{len(rows)} queries ({source}). Sample:")
    for f, r, s, text in rows[::11]:
        print(f"  [{f.value} | {r.value} | {s.value}] {text}")


def traces():
    notes = json.loads((bot.DATA / "notes.json").read_text())
    for t in bot.load_traces():
        if t["id"] not in notes:
            note = "(not reviewed)"
        else:
            note = notes[t["id"]] or "(pass)"
        print(f"{t['id']}  > {t['query']}\n    {t['response']}\n    NOTE: {note}\n")


def modes():
    labels = analysis.load_labels()
    notes = json.loads((bot.DATA / "notes.json").read_text())
    for m in analysis.FailureMode:
        hits = [f"{tid} ({notes.get(tid)})" for tid, found in labels.items() if m in found]
        print(f"{m.key}: {m.question}\n    yes: {', '.join(hits) or '-'}")


def show_count():
    labels = analysis.load_labels()
    ids = {t["id"] for t in bot.load_traces()}
    if unknown := labels.keys() - ids:
        raise SystemExit(f"labels for unknown traces: {sorted(unknown)}")
    print(f"SYNTHETIC DATA. {len(labels)} of {len(ids)} traces labeled.\n")
    print("trace  " + "  ".join(m.key for m in analysis.FailureMode))
    for tid, found in labels.items():
        print(f"{tid:7}" + "  ".join(f"{int(m in found):<{len(m.key)}}" for m in analysis.FailureMode))
    print()
    for m, n, rate in analysis.count(labels):
        print(f"{m.key:22} {n:3}  {rate:4.0%}  {'#' * round(rate * 30)}")


STEPS = {"setup": setup, "queries": show_queries, "traces": traces, "modes": modes, "count": show_count}

if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) == 2 else ""
    if arg != "all" and arg not in STEPS:
        raise SystemExit(__doc__)
    for name in STEPS if arg == "all" else [arg]:
        print(f"\n=== {name} ===")
        STEPS[name]()

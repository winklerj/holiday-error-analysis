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
    ann = json.loads((bot.DATA.parent / "error_discovery_data" / "run2" / "annotations.json").read_text())
    for t in bot.load_traces("run2"):
        r = ann.get(t["id"], {})
        notes = " | ".join(n["text"] for n in r.get("notes", [])) or ("(pass)" if r.get("reviewed") else "(not reviewed)")
        print(f"{t['id']}  > {t['query']}\n    {t['response'][:120]}\n    NOTE: {notes}\n")


def modes():
    ann = json.loads((bot.DATA.parent / "error_discovery_data" / "run2" / "annotations.json").read_text())
    for c in analysis.load_codes():
        hits = []
        for tid in sorted(c.trace_ids):
            note = next((n["text"] for n in ann.get(tid, {}).get("notes", []) if not n["text"].startswith(("I like", "This was correct"))), "")
            hits.append(f"{tid}: {note[:60]}")
        print(f"{c.key}: {c.question}\n    yes: {'; '.join(hits) or '-'}")


def show_count():
    codes = analysis.load_codes()
    links = analysis.load_links()
    ids = {t["id"] for t in bot.load_traces("run2")}
    if unknown := set(links) - ids:
        raise SystemExit(f"links for unknown traces: {sorted(unknown)}")
    # In the fallback path (no axial_links.json) a code's trace_ids *is* the tag set,
    # so union them; with links present, use those.
    if links:
        tag_map = links
    else:
        tag_map = {}
        for c in codes:
            for tid in c.trace_ids:
                tag_map.setdefault(tid, []).append(c.key)
    tagged = len(tag_map)
    print(f"SYNTHETIC DATA. {tagged} of {len(ids)} traces tagged.\n")
    print("trace  " + "  ".join(c.key for c in codes))
    for tid in sorted(ids):
        found = set(tag_map.get(tid, []))
        print(f"{tid:7}" + "  ".join(f"{int(c.key in found):<{len(c.key)}}" for c in codes))
    print()
    for c, n, rate in analysis.count(codes, tagged):
        print(f"{c.key:22} {n:3}  {rate:4.0%}  {'#' * round(rate * 30)}")


STEPS = {"setup": setup, "queries": show_queries, "traces": traces, "modes": modes, "count": show_count}

if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) == 2 else ""
    if arg != "all" and arg not in STEPS:
        raise SystemExit(__doc__)
    for name in STEPS if arg == "all" else [arg]:
        print(f"\n=== {name} ===")
        STEPS[name]()

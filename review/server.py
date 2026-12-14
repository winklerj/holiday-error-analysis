#!/usr/bin/env python3
"""Local review server. Binds to 127.0.0.1 only."""
import argparse
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools import POLICIES, SHIPPING_RULE  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--run", default="run2")
parser.add_argument("--data", type=Path, help="review state folder")
parser.add_argument("--port", type=int, default=8765)
args = parser.parse_args()
args.data = args.data or ROOT / "error_discovery_data" / args.run

# name -> required top-level JSON type
FILES = {"samples": list, "annotations": dict, "patterns": dict, "suggestions": list,
         "axial_codes": list, "axial_links": dict, "judge_labels": dict}
LOCK = threading.Lock()


def read(name):
    path = args.data / f"{name}.json"
    if not path.exists():
        return {"annotations": {}, "suggestions": [], "patterns": {}, "samples": [],
                "axial_codes": [], "axial_links": {}, "judge_labels": {}}.get(name, [])
    return json.loads(path.read_text())


def save(name, value):
    tmp = args.data / f"{name}.json.tmp"
    tmp.write_text(json.dumps(value, indent=1, ensure_ascii=False))
    os.replace(tmp, args.data / f"{name}.json")


# Short label for the single failure a note describes. The human writes or edits it;
# it is what axial coding groups. Defaults to a truncated note so existing data works.
def open_code_for(note: dict) -> str:
    return note.get("open_code") or (note["text"][:40] + ("…" if len(note["text"]) > 40 else ""))


def all_notes() -> list[tuple[str, dict]]:
    """(trace_id, note) for every note that describes a failure (not a positive)."""
    ann = read("annotations")
    out = []
    for tid, r in ann.items():
        for n in r.get("notes", []):
            text = n["text"].strip()
            low = text.lower()
            # Skip pure positives, but keep "I like X, but Y" or "I like X. It shouldn't Y" —
            # the failure is in the clause after "but" or in a following sentence.
            if low.startswith(("this was correct", "this is good")):
                continue
            if low.startswith("i like") and " but " not in low and "shouldn't" not in low and " shouldn't " not in low:
                continue
            out.append((tid, n))
    return out


def propose_axial() -> list[dict]:
    """Group open codes into candidate axial codes by simple keyword clustering.

    For 96 traces and a talk, a deterministic heuristic is enough and keeps the
    server dependency-free. A real deployment would call an LLM here.
    """
    # Each cluster claims a (trace, note) pair, not just a trace, so one trace
    # can contribute to several modes (q016 is both a fact error and a timing error).
    clusters = [
        ("weak_tool_design", "Tool design limits the model",
         ("tool", "overnight", "shipping options", "shipping timing")),
        ("wrong_or_invented_facts", "States a fact the data doesn't support",
         ("not christmas", "doesn't sound right", "invented", "made up")),
        ("tone_mismatch", "Tone wrong for the recipient or sounds like AI",
         ("tone", "harsh", "sounds like ai", "emdash")),
        ("assumes_instead_of_asks", "Assumes when it should ask",
         ("assume", "assuming", "clarif", "should ask", "better to ask", "shouldn't")),
        ("ignores_constraints", "Breaks a stated budget or deadline",
         ("too late", "deadline", "budget", "cutting it close")),
    ]
    notes = all_notes()
    codes = []
    used = set()  # (tid, note_id) pairs already claimed
    for slug, name, kws in clusters:
        hits = []
        for tid, n in notes:
            if (tid, n["id"]) in used:
                continue
            text = (open_code_for(n) + " " + n["text"]).lower()
            if any(k in text for k in kws):
                hits.append((tid, n))
                used.add((tid, n["id"]))
        if not hits:
            continue
        codes.append({
            "id": slug, "slug": slug, "name": name, "definition": name,
            "open_codes": sorted({open_code_for(n) for _, n in hits}),
            "status": "candidate", "proposed_by": "agent",
            "trace_ids": sorted({t for t, _ in hits}),
            "evidence": {t: open_code_for(n) for t, n in hits},
        })
    # Notes no cluster claimed become their own one-note candidate so nothing is lost.
    for tid, n in notes:
        if (tid, n["id"]) not in used:
            slug = f"uncoded_{tid}_{n['id'][:6]}"
            codes.append({
                "id": slug, "slug": slug, "name": open_code_for(n), "definition": n["text"],
                "open_codes": [open_code_for(n)], "status": "candidate", "proposed_by": "agent",
                "trace_ids": [tid], "evidence": {tid: open_code_for(n)},
            })
    return codes


def apply_axial() -> dict:
    """Tag every trace with the active axial codes. Returns {links_written}.

    A trace is linked to an active code when the code's evidence includes the
    trace, or (for codes with a definition) the trace's notes match the code's
    open codes. This is the 'tag all traces' step: the human confirmed the
    definitions, now they are applied across the dataset.
    """
    codes = read("axial_codes")
    active = [c for c in codes if c["status"] == "active"]
    ann = read("annotations")
    links: dict[str, list[dict]] = {}
    for c in active:
        for tid in c["trace_ids"]:
            links.setdefault(tid, []).append({
                "axial_code_id": c["id"], "slug": c["slug"], "name": c["name"],
                "evidence_quote": c.get("evidence", {}).get(tid, ""),
            })
    # Also scan unreviewed traces' notes so coverage extends beyond the sample.
    for tid, r in ann.items():
        if tid in links:
            continue
        for n in r.get("notes", []):
            oc = open_code_for(n)
            for c in active:
                if oc in c["open_codes"] and tid not in links.get(tid, []) and tid not in c["trace_ids"]:
                    links.setdefault(tid, []).append({
                        "axial_code_id": c["id"], "slug": c["slug"], "name": c["name"],
                        "evidence_quote": oc,
                    })
                    c["trace_ids"] = c["trace_ids"] + [tid]
    save("axial_codes", codes)
    save("axial_links", links)
    return {"links_written": sum(len(v) for v in links.values())}


def judge_set(slug: str, tid: str, value: str) -> dict:
    """Record a human Pass/Fail label for (axial code, trace). value in {pass, fail}."""
    labels = read("judge_labels")
    labels.setdefault(slug, {})[tid] = value
    save("judge_labels", labels)
    return {"ok": True}


def judge_set_many(slug: str, tid: str, values: dict) -> dict:
    """values = {code_slug: "pass"|"fail"} for the given trace."""
    labels = read("judge_labels")
    for code_slug, value in values.items():
        if value not in ("pass", "fail"):
            return {"error": f"bad value for {code_slug}"}
        labels.setdefault(code_slug, {})[tid] = value
    save("judge_labels", labels)
    return {"ok": True, "set": len(values)}


def judge_note(tid: str, text: str) -> dict:
    """Log an open-coding note on a trace (e.g. 'new failure mode not in rubric').
    Goes to annotations.json; it does NOT create an axial code — that happens in the
    Axial codes tab when open codes are grouped."""
    text = (text or "").strip()
    if not text:
        return {"error": "note text is required"}
    ann = read("annotations")
    rec = ann.setdefault(tid, {"notes": [], "reviewed": False})
    rec.setdefault("notes", []).append({"text": text, "field": "whole"})
    save("annotations", ann)
    return {"ok": True}


def axial_per_trace() -> dict:
    """Unified per-trace axial view: judge_labels (applied in Judge) merged with
    axial_links (applied in Axial tab), so Trace and Judge show the same codes.
    Returns {trace_id: [{slug, name, evidence_quote, source}]}"""
    labels = read("judge_labels")
    links = read("axial_links")
    codes = {c["slug"]: c for c in read("axial_codes")}
    out = {}
    # judge_labels: code_slug -> {trace_id: "pass"|"fail"}
    for code_slug, by_trace in labels.items():
        c = codes.get(code_slug, {})
        for tid, val in by_trace.items():
            if val != "fail":
                continue
            out.setdefault(tid, []).append({
                "slug": code_slug, "name": c.get("name", code_slug),
                "evidence_quote": "", "source": "judge"})
    # axial_links: trace_id -> [{axial_code_id, slug, name, evidence_quote}]
    for tid, entries in links.items():
        have = {e["slug"] for e in out.get(tid, [])}
        for e in entries:
            slug = e.get("slug") or e.get("axial_code_id")
            if slug in have:
                continue
            out.setdefault(tid, []).append({
                "slug": slug, "name": e.get("name", slug),
                "evidence_quote": e.get("evidence_quote", ""), "source": "axial"})
    return out


def judge_stats() -> dict:
    """Per-code tallies: labeled, pass, fail, error rate, plus progress over all traces."""
    labels = read("judge_labels")
    codes = read("axial_codes")
    active = [c for c in codes if c.get("status") == "active"]
    total = len(records()["traces"]) if (ROOT / f"data/{args.run}/traces.jsonl").exists() else 0
    per_code = []
    labeled_traces = set()
    for c in active:
        rows = labels.get(c["slug"], {})
        fail = sum(1 for v in rows.values() if v == "fail")
        pas = sum(1 for v in rows.values() if v == "pass")
        n = len(rows)
        labeled_traces.update(rows)
        per_code.append({
            "slug": c["slug"], "name": c["name"], "definition": c.get("definition", ""),
            "labeled": n, "pass": pas, "fail": fail,
            "error_rate": (fail / n) if n else None,
            "pct_of_total": (n / total) if total else 0,
        })
    per_code.sort(key=lambda r: (r["error_rate"] is None, -(r["error_rate"] or 0)))
    return {
        "total_traces": total,
        "labeled_traces": len(labeled_traces),
        "per_code": per_code,
    }


def records():
    traces = [json.loads(l) for l in (ROOT / f"data/{args.run}/traces.jsonl").read_text().splitlines()]
    return {
        "dataset": str(args.data.resolve()),
        "system_prompt": traces[0]["request"]["messages"][0]["content"],
        "today": "Saturday, 2026-11-28",
        "catalog": json.loads((ROOT / "data/catalog.json").read_text()),
        "run": args.run,
        "tools": traces[0]["request"].get("tools", []),
        "store_rules": ({"shipping": SHIPPING_RULE} | POLICIES) if traces[0]["request"].get("tools") else {},
        "traces": [{k: v for k, v in t.items() if k != "request"} for t in traces],
    }


class Handler(BaseHTTPRequestHandler):
    def send(self, code, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        # Blocks DNS rebinding.
        return self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")

    def do_GET(self):
        if not self.local():
            return self.send(403, {"error": "bad host"})
        if self.path == "/":
            return self.send(200, (ROOT / "review/index.html").read_bytes(), "text/html")
        name = self.path.removeprefix("/api/")
        if name == "records":
            return self.send(200, records())
        if name == "judge/stats":
            return self.send(200, judge_stats())
        if name == "axial_per_trace":
            return self.send(200, axial_per_trace())
        if name == "graph" or name in FILES:
            return self.send(200, read(name))
        self.send(404, {"error": "not found"})

    def judge(self, action: str, body: dict):
        if action == "set":
            if body.get("value") not in ("pass", "fail"):
                return {"error": "value must be pass or fail"}
            return judge_set(body["slug"], body["trace_id"], body["value"])
        if action == "set_many":
            return judge_set_many(body["slug"], body["trace_id"], body.get("values", {}))
        if action == "stats":
            return judge_stats()
        if action == "note":
            return judge_note(body["trace_id"], body.get("text", ""))
        return {"error": f"unknown judge action {action}"}

    def axial(self, action: str, body: dict):
        codes = read("axial_codes")
        if action == "propose":
            save("axial_codes", propose_axial())
            return {"proposed": len(propose_axial())}
        if action == "accept":
            for c in codes:
                if c["id"] == body["id"]:
                    c["status"] = "active"
            save("axial_codes", codes)
            return {"ok": True}
        if action == "delete":
            save("axial_codes", [c for c in codes if c["id"] != body["id"]])
            return {"ok": True}
        if action == "merge":
            sel = set(body["ids"])
            matching = [c for c in codes if c["id"] in sel]
            if len(matching) < 2:
                return {"error": "select at least 2 existing codes"}
            keep = min(matching, key=lambda c: c["id"])
            for c in codes:
                if c["id"] in sel and c["id"] != keep["id"]:
                    keep["open_codes"] = sorted(set(keep["open_codes"]) | set(c["open_codes"]))
                    keep["trace_ids"] = sorted(set(keep["trace_ids"]) | set(c["trace_ids"]))
                    keep["evidence"] = {**keep.get("evidence", {}), **c.get("evidence", {})}
                    keep["status"] = "active" if c["status"] == "active" or keep["status"] == "active" else keep["status"]
            save("axial_codes", [c for c in codes if c["id"] not in sel or c["id"] == keep["id"]])
            return {"ok": True, "kept": keep["id"]}
        if action == "apply":
            return apply_axial()
        return {"error": f"unknown action {action}"}

    def do_POST(self):
        # Requiring a JSON content type forces a preflight on cross-site requests.
        if not self.local() or self.headers.get("Content-Type") != "application/json":
            return self.send(403, {"error": "forbidden"})
        try:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        except (ValueError, TypeError):
            return self.send(400, {"error": "bad json"})
        with LOCK:
            if self.path.startswith("/api/judge/"):
                result = self.judge(self.path.removeprefix("/api/judge/"), body)
            elif self.path.startswith("/api/axial/"):
                result = self.axial(self.path.removeprefix("/api/axial/"), body)
                if "error" in result:
                    return self.send(400, result)
            elif self.path == "/api/suggestions/resolve":
                ids = set(body["ids"])
                save("suggestions", [s for s in read("suggestions") if s["id"] not in ids])
                result = {"ok": True}
            else:
                name = self.path.removeprefix("/api/")
                if name not in FILES or not isinstance(body, FILES[name]):
                    return self.send(400, {"error": "bad request"})
                save(name, body)
                result = {"ok": True}
        self.send(200, result)

    def log_message(self, *a):
        pass


print(f"http://127.0.0.1:{args.port}  data: {args.data}", flush=True)
ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()

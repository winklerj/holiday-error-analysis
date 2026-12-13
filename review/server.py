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
FILES = {"samples": list, "annotations": dict, "patterns": dict, "suggestions": list}
LOCK = threading.Lock()


def read(name):
    return json.loads((args.data / f"{name}.json").read_text())


def save(name, value):
    tmp = args.data / f"{name}.json.tmp"
    tmp.write_text(json.dumps(value, indent=1, ensure_ascii=False))
    os.replace(tmp, args.data / f"{name}.json")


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
        if name == "graph" or name in FILES:
            return self.send(200, read(name))
        self.send(404, {"error": "not found"})

    def do_POST(self):
        # Requiring a JSON content type forces a preflight on cross-site requests.
        if not self.local() or self.headers.get("Content-Type") != "application/json":
            return self.send(403, {"error": "forbidden"})
        try:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        except (ValueError, TypeError):
            return self.send(400, {"error": "bad json"})
        with LOCK:
            if self.path == "/api/suggestions/resolve":
                ids = set(body["ids"])
                save("suggestions", [s for s in read("suggestions") if s["id"] not in ids])
            else:
                name = self.path.removeprefix("/api/")
                if name not in FILES or not isinstance(body, FILES[name]):
                    return self.send(400, {"error": "bad request"})
                save(name, body)
        self.send(200, {"ok": True})

    def log_message(self, *a):
        pass


print(f"http://127.0.0.1:{args.port}  data: {args.data}", flush=True)
ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()

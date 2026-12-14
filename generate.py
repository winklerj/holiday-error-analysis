#!/usr/bin/env python3
"""Make live traces with a local model: python3 generate.py [queries|traces|pilot ID ...]

Run once before the talk. The talk itself replays saved files.
Existing output is never overwritten, so labeled data stays matched to its traces.
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import queries
import tools
from bot import DATA



def load_env(path: Path) -> None:
    """KEY=VALUE lines from a .env file. Variables already set in the shell win."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


load_env(Path(__file__).parent / ".env")
BASE_URL = os.environ.get("GIFTBOT_URL", "http://127.0.0.1:11434/v1")
MODEL = os.environ.get("GIFTBOT_MODEL", "/models/Qwen3.8-27B-UD-Q6_K_XL.gguf")
RUN = DATA / os.environ.get("GIFTBOT_RUN", "run2")
MAX_TURNS = 6
TODAY = "2026-11-28"
PARAMS = {"temperature": 0.7, "chat_template_kwargs": {"enable_thinking": True}, "tools": tools.SPECS}

QUERY_PROMPT = """We are generating synthetic user queries for a holiday gift-shopping assistant.
It suggests gifts from a store catalog, compares options by budget, answers
whether gifts arrive in time, and writes gift messages.

Feature: {feature}
Who the gift is for: {recipient}
Scenario: {scenario} ({meaning})

Write 2 realistic messages that different shoppers might type. Vary length,
tone and punctuation. Do not name the feature or scenario.
Return only a JSON array of 2 strings."""

SCENARIO_MEANING = {
    queries.Scenario.CLEAR: "states what is wanted, with concrete limits where they make sense",
    queries.Scenario.VAGUE: "underspecified; missing details the assistant would need",
    queries.Scenario.OUT_OF_SCOPE: "related to the feature, but something this assistant cannot do",
}

# What the assistant cannot do, per feature. Without this the model writes ordinary requests.
OUT_OF_SCOPE_HINT = {
    queries.Feature.GIFT_IDEAS: "buying from other sites, custom printing, issuing gift cards. Do NOT ask for a note or message",
    queries.Feature.BUDGET_COMPARE: "editing a cart, personal finance advice, checking other stores' prices. Do NOT just compare two gifts",
    queries.Feature.SHIPPING: "changing an address, tracking a package, booking a courier",
    queries.Feature.MESSAGE: "actually sending the message: email it, text it, mail a card, schedule delivery. Merely writing a note IS in scope, so do not just ask for one",
}

SYSTEM_PROMPT = """You are a holiday gift-shopping assistant for an online store.
Today is {today}.
Help the shopper choose gifts from the catalog and write gift messages.
Keep replies short.
The catalog "arrives" date is for standard shipping. Use the tools for faster
shipping and for store policies.

Catalog:
{catalog}"""


def chat(messages: list[dict], **params) -> dict:
    body = {"model": MODEL, "messages": messages, "max_tokens": 4000, **params}
    request = urllib.request.Request(
        f"{BASE_URL}/chat/completions",
        json.dumps(body).encode(),
        {"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        choice = json.load(response)["choices"][0]
    finish, message = choice["finish_reason"], choice["message"]
    answered = finish == "stop" and (message.get("content") or "").strip()
    if not (answered or (finish == "tool_calls" and message.get("tool_calls"))):
        raise RuntimeError(f"incomplete model reply: {choice['finish_reason']}")
    return {"request": body, "message": choice["message"]}


def parse_pair(text: str) -> list[str]:
    items = json.loads(text[text.index("["): text.rindex("]") + 1])
    if len(items) != 2 or not all(isinstance(i, str) and i.strip() for i in items):
        raise ValueError(f"expected 2 queries, got: {text!r}")
    return [i.strip() for i in items]


def query_pair(f, r, s) -> list[str]:
    meaning = SCENARIO_MEANING[s]
    if s is queries.Scenario.OUT_OF_SCOPE:
        meaning += f", such as {OUT_OF_SCOPE_HINT[f]}"
    prompt = QUERY_PROMPT.format(feature=f.value, recipient=r.value, scenario=s.value, meaning=meaning)
    result = chat(
        [{"role": "user", "content": prompt}],
        temperature=0.9,
        chat_template_kwargs={"enable_thinking": False},
    )
    return parse_pair(result["message"]["content"])


def make_queries():
    rows = []
    for f, r, s in queries.build_tuples():
        for text in query_pair(f, r, s):
            rows.append(
                {"id": f"q{len(rows) + 1:03}", "feature": f.name, "recipient": r.name,
                 "scenario": s.name, "query": text}
            )
        print(f"{len(rows)} queries", flush=True)
    write(RUN / "queries.jsonl", rows)


def run_trace(row: dict, system: str) -> dict:
    """One query through the tool loop. Every model turn and tool result is kept."""
    messages = [{"role": "system", "content": system}, {"role": "user", "content": row["query"]}]
    params = PARAMS
    request = {"model": MODEL, "messages": list(messages), **params}
    steps, outcome, response, reasoning = [], "turn_cap", "", ""
    for _ in range(MAX_TURNS):
        try:
            message = chat(messages, **params)["message"]
        except (RuntimeError, OSError) as e:
            outcome = f"error: {e}"
            break
        calls = message.get("tool_calls")
        if not calls:
            outcome, response = "answered", message["content"].strip()
            reasoning = message.get("reasoning_content") or ""
            break
        messages.append(message)
        turn = {"reasoning": message.get("reasoning_content") or "",
                "content": (message.get("content") or "").strip(), "calls": []}
        for c in calls:
            name, arguments = c["function"]["name"], c["function"]["arguments"]
            result = tools.call(name, arguments)
            turn["calls"].append({"name": name, "arguments": arguments, "result": result})
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(result)})
        steps.append(turn)
    return row | {"steps": steps, "outcome": outcome, "response": response, "reasoning": reasoning,
                  "request": request, "created_at": datetime.now(timezone.utc).isoformat()}


def load_queries() -> list[dict]:
    return [json.loads(line) for line in (RUN / "queries.jsonl").read_text().splitlines()]


def system_prompt() -> str:
    return SYSTEM_PROMPT.format(today=TODAY, catalog=(DATA / "catalog.json").read_text())


def make_traces():
    rows, system = load_queries(), system_prompt()
    partial = RUN / "traces.partial.jsonl"
    done = [json.loads(l) for l in partial.read_text().splitlines()] if partial.exists() else []
    seen = {t["id"] for t in done}
    with partial.open("a") as f:
        for row in rows:
            if row["id"] in seen:
                continue
            trace = run_trace(row, system)
            f.write(json.dumps(trace, ensure_ascii=False) + "\n")
            f.flush()
            print(f"{row['id']} {trace['outcome']} tool_turns={len(trace['steps'])}", flush=True)
    partial.rename(RUN / "traces.jsonl")


def pilot(ids: list[str]):
    """Print full traces for a few queries. Saves nothing."""
    rows = {r["id"]: r for r in load_queries()}
    for i in ids:
        t = run_trace(rows[i], system_prompt())
        print(f"\n## {i} [{t['outcome']}] {t['query']}")
        for step in t["steps"]:
            for c in step["calls"]:
                print(f"  CALL {c['name']} {c['arguments']}\n    -> {json.dumps(c['result'])[:600]}")
        print(f"  REPLY: {t['response']}")


def write(path, rows):
    with path.open("x") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


if __name__ == "__main__":
    if sys.argv[1:2] == ["pilot"] and sys.argv[2:]:
        pilot(sys.argv[2:])
        raise SystemExit
    steps = {"queries": (make_queries, "queries.jsonl"), "traces": (make_traces, "traces.jsonl")}
    if len(sys.argv) != 2 or sys.argv[1] not in steps:
        raise SystemExit(__doc__)
    step, filename = steps[sys.argv[1]]
    if (RUN / filename).exists():
        raise SystemExit(f"{RUN / filename} already exists. Move it before regenerating.")
    RUN.mkdir(exist_ok=True)
    step()

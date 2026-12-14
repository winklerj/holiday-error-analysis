"""Gift bot. Replies are canned so the live demo needs no network or API key."""
import json
from pathlib import Path

DATA = Path(__file__).parent / "data"

EASY = {
    "Gift ideas for Mom": "A Ceramic Mug ($18, arrives Dec 8) is a warm, easy pick.",
    "Something for a coffee lover": "Try the Ceramic Mug, $18.",
    "Cheap gift under $20": "The Ceramic Mug is $18.",
}


def load_traces(run: str = "run2") -> list[dict]:
    lines = (DATA / run / "traces.jsonl").read_text().splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def reply(query: str) -> str:
    canned = EASY | {t["query"]: t["response"] for t in load_traces()}
    if query not in canned:
        raise KeyError(f"no canned reply for: {query!r}")
    return canned[query]

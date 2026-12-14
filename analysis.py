"""Sections 3 and 4: axial codes (failure modes) as yes/no questions, then counts.

The taxonomy lives in error_discovery_data/<run>/axial_codes.json, produced by the
review app's "Group open codes" step (candidate/accept/merge). demo.py reads it
directly, so the terminal summary reflects whatever you confirmed in the UI.
If the file is missing (review not run yet), it falls back to data/labels.json
plus a built-in question per key so the demo still works.
"""
import json
from pathlib import Path

from bot import DATA

RUN = "run2"
AXIAL = DATA.parent / "error_discovery_data" / RUN / "axial_codes.json"
LINKS = DATA.parent / "error_discovery_data" / RUN / "axial_links.json"

# Fallback yes/no question per mode key, used only when axial_codes.json is absent.
_FALLBACK_QUESTIONS = {
    "weak_tool_design": "Did the model guess or waste turns because a tool returned too little or too much?",
    "wrong_or_invented_facts": "Did it state a fact the catalog/policies don't support, or get a date wrong?",
    "tone_mismatch": "Is the tone wrong for the recipient, or does it sound like AI?",
    "assumes_instead_of_asks": "Did it assume preferences when it should have asked a clarifying question?",
    "ignores_constraints": "Did it break a stated budget, deadline, or shipping date?",
}


class AxialCode:
    def __init__(self, key: str, question: str, trace_ids: list[str]):
        self.key = key
        self.question = question
        self.trace_ids = trace_ids


def load_codes() -> list[AxialCode]:
    """Active axial codes from the review app, or a fallback from labels.json."""
    if AXIAL.exists():
        codes = []
        for c in json.loads(AXIAL.read_text()):
            if c.get("status") != "active":
                continue
            codes.append(AxialCode(c["slug"], c.get("definition") or c["name"], c.get("trace_ids", [])))
        if codes:
            return codes
    # Fallback: one code per label key found in labels.json.
    raw = json.loads((DATA / "labels.json").read_text())
    seen: dict[str, list[str]] = {}
    for tid, keys in raw.items():
        for k in keys:
            seen.setdefault(k, []).append(tid)
    return [AxialCode(k, _FALLBACK_QUESTIONS.get(k, k), sorted(tids)) for k, tids in seen.items()]


def load_links() -> dict[str, list[str]]:
    """trace_id -> [code keys], from axial_links.json if present."""
    if LINKS.exists():
        raw = json.loads(LINKS.read_text())
        return {tid: [l["slug"] for l in links] for tid, links in raw.items()}
    return {}


def count(codes: list[AxialCode], total: int) -> list[tuple[AxialCode, int, float]]:
    if not codes:
        raise ValueError("no axial codes")
    if total <= 0:
        raise ValueError("no traces")
    rows = [(c, len(c.trace_ids), len(c.trace_ids) / total) for c in codes]
    return sorted(rows, key=lambda r: r[1], reverse=True)

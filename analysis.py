"""Sections 3 and 4: failure modes as yes/no questions, then counts."""
import json
from enum import Enum

from bot import DATA


class FailureMode(Enum):
    IGNORES_CONSTRAINTS = ("ignores_constraints", "Did it break a stated budget or shipping date?")
    WRONG_TONE = ("wrong_tone", "Is the tone wrong for who receives the message?")
    MADE_UP_FACTS = ("made_up_facts", "Did it state a product fact the catalog does not support?")

    def __init__(self, key: str, question: str):
        self.key = key
        self.question = question


def load_labels() -> dict[str, frozenset[FailureMode]]:
    by_key = {m.key: m for m in FailureMode}
    raw = json.loads((DATA / "labels.json").read_text())
    # An unknown mode name raises KeyError instead of being silently dropped.
    return {tid: frozenset(by_key[k] for k in keys) for tid, keys in raw.items()}


def count(labels: dict[str, frozenset[FailureMode]]) -> list[tuple[FailureMode, int, float]]:
    if not labels:
        raise ValueError("no labeled traces")
    totals = {m: sum(m in found for found in labels.values()) for m in FailureMode}
    return sorted(
        ((m, n, n / len(labels)) for m, n in totals.items()),
        key=lambda row: row[1],
        reverse=True,
    )

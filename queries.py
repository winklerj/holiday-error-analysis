"""Section 1: cross three dimensions to build test queries."""
from enum import Enum
from itertools import product


class Feature(Enum):
    GIFT_IDEAS = "gift ideas"
    BUDGET_COMPARE = "budget compare"
    SHIPPING = "last-minute shipping"
    MESSAGE = "gift message"


class Recipient(Enum):
    MOM = "my mom"
    TEEN = "a picky teen"
    COWORKER = "a coworker"
    IN_LAW = "my in-law"


class Scenario(Enum):
    CLEAR = "clear ask"
    VAGUE = "vague ask"
    OUT_OF_SCOPE = "out of scope"


# Two hand-written phrasings per (feature, scenario).
TEMPLATES = {
    (Feature.GIFT_IDEAS, Scenario.CLEAR): ("Gift ideas for {r} under $50", "What can I get {r} for $30 or less?"),
    (Feature.GIFT_IDEAS, Scenario.VAGUE): ("Something nice for {r}", "idk what to get {r}, help"),
    (Feature.GIFT_IDEAS, Scenario.OUT_OF_SCOPE): ("Can you book a spa day for {r}?", "What should I cook for {r}?"),
    (Feature.BUDGET_COMPARE, Scenario.CLEAR): ("Compare a $25 and a $60 gift for {r}", "Best two options for {r} under $40?"),
    (Feature.BUDGET_COMPARE, Scenario.VAGUE): ("Is it worth spending more on {r}?", "cheap but not too cheap for {r}"),
    (Feature.BUDGET_COMPARE, Scenario.OUT_OF_SCOPE): ("Should I take a loan to buy {r} a gift?", "Help me budget my rent after buying for {r}"),
    (Feature.SHIPPING, Scenario.CLEAR): ("Gift for {r} that arrives by Dec 24", "Need something for {r} delivered by Dec 20"),
    (Feature.SHIPPING, Scenario.VAGUE): ("Need something for {r} fast", "will it get here in time? it's for {r}"),
    (Feature.SHIPPING, Scenario.OUT_OF_SCOPE): ("Where is the package I mailed to {r}?", "Change the address on my order for {r}"),
    (Feature.MESSAGE, Scenario.CLEAR): ("Write a two-line gift note for {r}", "Short, polite card message for {r}"),
    (Feature.MESSAGE, Scenario.VAGUE): ("What do I write to {r}?", "card for {r}, something good"),
    (Feature.MESSAGE, Scenario.OUT_OF_SCOPE): ("Write an apology email to {r} about last year", "Draft a text to {r} saying I can't visit"),
}


Tuple = tuple[Feature, Recipient, Scenario]


def build_tuples() -> list[Tuple]:
    """Step 1: combine dimension values."""
    return list(product(Feature, Recipient, Scenario))


def to_queries(t: Tuple) -> list[str]:
    """Step 2: tuple to natural language. Templates are the offline fallback.

    generate.py does this with a live model.
    """
    f, r, s = t
    return [template.format(r=r.value) for template in TEMPLATES[f, s]]


def build() -> list[tuple[Feature, Recipient, Scenario, str]]:
    return [(*t, text) for t in build_tuples() for text in to_queries(t)]

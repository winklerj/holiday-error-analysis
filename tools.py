"""The bot's two tools. Store rules are invented for the demo."""
import json
from datetime import date, timedelta

from bot import DATA

CATALOG = {p["id"]: p for p in json.loads((DATA / "catalog.json").read_text())}
POLICIES = json.loads((DATA / "store_policies.json").read_text())
BULKY = {"grill-set", "blanket"}  # no overnight
# method -> (price, days faster than standard, earliest possible arrival)
FASTER = {"express": (12, 3, date(2026, 12, 2)), "overnight": (28, 6, date(2026, 12, 1))}
SHIPPING_RULE = (
    "Standard (free) arrives on the catalog date. Express ($12) arrives 3 days sooner, "
    "no earlier than 2026-12-02. Overnight ($28) arrives 6 days sooner, no earlier than "
    "2026-12-01, and is not offered for the grill set or blanket. Sunday arrivals move to Monday."
)


def get_shipping_options(product_id: str, deliver_by: str | None = None) -> dict:
    if product_id not in CATALOG:
        return {"error": f"unknown product_id {product_id!r}", "valid_ids": list(CATALOG)}
    deadline = date.fromisoformat(deliver_by) if deliver_by else None
    standard = date.fromisoformat(CATALOG[product_id]["arrives"])
    options = [("standard", 0, standard)]
    for method, (price, days, floor) in FASTER.items():
        if method == "overnight" and product_id in BULKY:
            continue
        arrives = max(standard - timedelta(days=days), floor)
        if arrives.weekday() == 6:
            arrives += timedelta(days=1)
        options.append((method, price, arrives))
    return {
        "product_id": product_id,
        "options": [
            {"method": m, "price_usd": p, "arrives": a.isoformat()}
            | ({"meets_deadline": a <= deadline} if deadline else {})
            for m, p, a in options
        ],
    }


def get_store_policy(topic: str) -> dict:
    if topic not in POLICIES:
        return {"error": f"unknown topic {topic!r}", "valid_topics": list(POLICIES)}
    return {"topic": topic, "policy": POLICIES[topic]}


FUNCTIONS = {"get_shipping_options": get_shipping_options, "get_store_policy": get_store_policy}


def _spec(name, description, properties, required):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties, "required": required}}}


SPECS = [
    _spec("get_shipping_options", "Shipping methods, prices and arrival dates for one catalog product.",
          {"product_id": {"type": "string", "description": "Catalog id"},
           "deliver_by": {"type": "string", "description": "Optional deadline, YYYY-MM-DD"}},
          ["product_id"]),
    _spec("get_store_policy", "Look up a store policy.",
          {"topic": {"type": "string", "enum": list(POLICIES)}}, ["topic"]),
]


def call(name: str, arguments: str) -> dict:
    """Run a tool call. Bad calls come back to the model as errors."""
    if name not in FUNCTIONS:
        return {"error": f"unknown tool {name!r}"}
    try:
        return FUNCTIONS[name](**json.loads(arguments))
    except (TypeError, ValueError) as e:
        return {"error": f"bad arguments: {e}"}

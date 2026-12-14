# Holiday gift bot: evals and error analysis

10-minute lightning talk demo for AI Tinkerers. Python 3.10+, standard library only, runs offline.

```bash
python3 demo.py all
```

## Run of show

| Time | Section | Command | Say |
|---|---|---|---|
| 0:00–1:00 | Setup | `python3 demo.py setup` | Three easy prompts look great. "Would you ship it?" |
| 1:00–2:30 | Build test queries | `python3 demo.py queries` | Feature × Recipient × Scenario. Asking for "gift ideas" 100 times gets you one query. |
| 2:30–5:00 | Read the traces | `python3 demo.py traces` | Open coding. Note only the first thing that went wrong. |
| 5:00–7:00 | Group into failure modes | `python3 demo.py modes` | Axial coding. Yes/no questions, no 1–5 scores. |
| 7:00–8:30 | Count them | `python3 demo.py count` | Now you know what to fix first. |
| 8:30–10:00 | Takeaways | (below) | |

## Skills

The eval skills live in `~/skillz` and are not copied into this repo.

| Talk section | Skill file | Notes |
|---|---|---|
| Build test queries | `~/skillz/eval-generate-synthetic-data/SKILL.md` | Tuples first, then one query per tuple. Confirm 20 draft tuples (Step 2) before generating more. Run queries through the bot and keep full traces; target about 100. |
| Read, group, count | `~/skillz/eval-error-discovery/SKILL.md` | Interactive. Builds a review UI over a trace dataset, you write free-text notes, the agent groups them into failure modes. |

The error-discovery skill allows several span notes per record. This talk records only the first failure, so `data/notes.json` keeps one note per trace.

After the talk, once you have human labels: `eval-write-judge-prompt` (needs at least 20 pass and 20 fail per mode), then `eval-validate-evaluator`. Use `eval-audit` to check the pipeline. `evaluate-rag` and `eval-build-review-interface` are not used here.

## Takeaways

- Look at real data before you pick metrics.
- Skip generic scores like "helpfulness."
- Repeat the loop 2–3 times. Your list of failure modes will change.
- Ask a domain expert to help label.

## Files

- `bot.py`: canned gift bot
- `queries.py`: dimensions and query templates
- `analysis.py`: failure modes and counting
- `demo.py`: one command per talk section
- `data/traces.jsonl`: 4 hand-written seed traces
- `data/notes.json`: open-coding notes
- `data/labels.json`: failure-mode labels
- `data/catalog.json`: 16 products, given to the live bot and used to check replies
- `generate.py`: live queries and traces
- `tools.py`, `data/store_policies.json`: the bot's tools

## Live traces (run before the talk)

Uses a llama.cpp server (`Qwen3.8-27B`). Copy `.env.example` to `.env` and set `GIFTBOT_URL` to your server; override the model with `GIFTBOT_MODEL`. Shell variables win over `.env`.

| Run | Bot | Traces |
|---|---|---|
| `data/run1/` | Catalog in the system prompt, no tools | 96 |
| `data/run2/` | Same catalog, plus two tools | Same 96 queries and IDs |

```bash
python3 generate.py traces
```

`generate.py` writes to `run2` unless `GIFTBOT_RUN` is set, and does not overwrite a finished run. It saves each trace as it finishes and resumes from `traces.partial.jsonl`. `run1` was made before the tools were added; each of its traces stores the request that produced it.

A `run2` trace holds the query, every tool turn (reasoning, call, arguments, result), the outcome, the final reply and the first request including tool definitions.

### Tools

`get_shipping_options` and `get_store_policy` are in `tools.py`. The shipping rule (`SHIPPING_RULE`) and `data/store_policies.json` are invented for this demo. No bugs are planted in them.

### Query notes

- `data/tuples_draft.csv` holds the 20 tuples approved on 2026-11-28. The runs cover all 48 tuples, 2 queries each.
- 13 out-of-scope queries that were really in-scope were regenerated with per-feature hints (`OUT_OF_SCOPE_HINT`), then `q077` was rewritten by hand.
- `OUT_OF_SCOPE` was defined for `run1`. With tools, some of those queries can be answered.
- A third of all queries are tagged `OUT_OF_SCOPE`. Report counts by scenario.

## Review app

Built from the error-discovery skill. The server uses the standard library; `review/cluster.py` also needs numpy and scikit-learn. It runs offline.

```bash
python3 review/server.py --run run2
```

Open http://127.0.0.1:8765. Notes save to `error_discovery_data/run2/annotations.json`. The 20 samples (seed 42) include at most 4 `OUT_OF_SCOPE`. The `run1` review state is in `error_discovery_data/run1/`.

## Chat app

```bash
uv run chat.py
```

Open http://127.0.0.1:7860. It runs the `run2` bot (same prompt, params and tools) with follow-up turns. Needs `uv` and the model server from `.env`; `uv` installs Gradio. Earlier tool results are not sent back on follow-up turns.

The holiday effects are in `chat_fx.js`. The sky, snow and confetti need WebGPU; without it the page falls back to CSS snow. The top-right button cycles Unhinged, Cozy and Still; reduced-motion settings start it on Still.

## Labeling format

- `data/notes.json`: one note per trace id. `null` means reviewed with nothing wrong. A missing id means not reviewed.
- `data/labels.json`: a list of failure-mode keys per trace id. `[]` means none happened. A missing id means not labeled. Keys come from `FailureMode` in `analysis.py`; an unknown key raises an error.

## What is stubbed

- `demo.py` replays the 4 hand-written seed traces in `data/traces.jsonl`. It does not read live traces yet; only `queries` reads the saved queries.
- With 4 seed traces, `count` shows 50% / 25% / 25%. The outline's 31% / 12% are examples, not results.
- Neither live run has notes or labels yet.

## Before the talk

- [ ] Review `data/run2/traces.jsonl` with the error-discovery skill and write notes by hand
- [ ] Label each trace against your failure modes, which may differ from the 3 seed modes
- [ ] Point `demo.py` at `data/run2/`
- [ ] Rehearse against a 10-minute timer

Shoppers, queries and catalog are synthetic. Replies in `data/run1/` and `data/run2/` come from a real model.

## Credit

Method: Chapters 1–3 of *Application-Centric AI Evals for Engineers and Technical PMs* (Shankar and Husain).

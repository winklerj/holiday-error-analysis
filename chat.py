# /// script
# requires-python = ">=3.10"
# dependencies = ["gradio==6.33.0"]
# ///
"""Holiday-themed chat UI over the reviewed (run2) bot: uv run chat.py"""
import json
from pathlib import Path

import gradio as gr

import generate
import tools

EXAMPLES = [
    "Help me pick something for my mom! She's 60 and really into knitting. About $120, and it needs to arrive by Dec 15th.",
    "I'm torn between the silk scarf and the candle set for my mom, under $50. Which is better value?",
    "Can the silk scarf get to my mom by Friday?",
    "I need a coffee gift for a colleague, $25 max, shipped by next Wednesday. Can you draft a witty note too?",
]


def text_of(content) -> str:
    """Gradio 6 history content is a list of parts."""
    if isinstance(content, str):
        return content
    return "".join(p.get("text", "") for p in content if p.get("type") == "text")


def to_messages(history: list[dict]) -> list[dict]:
    """User turns and final replies only. Thinking, tool and warning blocks are display only."""
    messages = []
    for m in history:
        if (m.get("metadata") or {}).get("title"):
            continue
        text = text_of(m["content"])
        if text and not text.startswith("⚠️"):
            messages.append({"role": m["role"], "content": text})
    return messages


def block(title: str, content: str, status: str = "done") -> gr.ChatMessage:
    return gr.ChatMessage(content=content, metadata={"title": title, "status": status})


def respond(message: str, history: list[dict]):
    """The run_trace() tool loop, multi-turn, yielding each step as it happens."""
    messages = [{"role": "system", "content": generate.system_prompt()},
                *to_messages(history), {"role": "user", "content": message}]
    shown = []
    for _ in range(generate.MAX_TURNS):
        yield shown + [block("❄️ Thinking…", "", "pending")]
        try:
            reply = generate.chat(messages, **generate.PARAMS)["message"]
        except (RuntimeError, OSError) as e:
            yield shown + [gr.ChatMessage(content=f"⚠️ No reply from the model: {e}")]
            return
        if reasoning := reply.get("reasoning_content"):
            shown.append(block("💭 Thought", reasoning))
        calls = reply.get("tool_calls")
        if not calls:
            yield shown + [gr.ChatMessage(content=reply["content"].strip())]
            return
        messages.append(reply)
        if content := (reply.get("content") or "").strip():
            shown.append(block("💬 Said before calling tools", content))
        for c in calls:
            name, arguments = c["function"]["name"], c["function"]["arguments"]
            result = tools.call(name, arguments)
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(result)})
            shown.append(block(
                f"🎁 {name}",
                f"**Arguments**\n```json\n{arguments}\n```\n"
                f"**Result**\n```json\n{json.dumps(result, indent=2)}\n```",
            ))
    yield shown + [gr.ChatMessage(content=f"⚠️ Stopped after {generate.MAX_TURNS} model turns without an answer.")]


CSS = """
html { background: #0f2e22; }
body, gradio-app { background: transparent !important; }
:root, .dark {
  --body-background-fill: transparent;
  --body-text-color: #f7f1e3;
  --body-text-color-subdued: #cfc6ae;
  --background-fill-primary: rgb(16 50 38 / .84);
  --background-fill-secondary: rgb(25 68 52 / .94);
  --block-background-fill: rgb(16 50 38 / .84);
  --border-color-primary: #c9a44c;
  --border-color-accent: #c9a44c;
  --color-accent-soft: #7d1f2b;
  --border-color-accent-subdued: #c9a44c;
  --input-background-fill: #1d4a39;
  --button-primary-background-fill: #a4262c;
  --button-primary-background-fill-hover: #c03038;
  --button-primary-text-color: #fff;
  --button-secondary-background-fill: #1d4a39;
  --button-secondary-background-fill-hover: #25594a;
  --button-secondary-text-color: #f7f1e3;
  --code-background-fill: #0b2219;
}
.gradio-container pre code, .gradio-container pre code * { color: #f7f1e3 !important; }
.gradio-container { position: relative; z-index: 1; padding-bottom: 76px !important; }
.gradio-container h1 {
  color: #ffd45e; font-family: Georgia, serif; font-size: clamp(2rem, 5vw, 3.4rem) !important;
  text-shadow: 0 3px 0 #a4262c, 0 0 28px rgb(255 190 60 / .7);
}
.gradio-container .prose p { text-shadow: 0 1px 3px rgb(0 0 0 / .8); }
.bubble-wrap {
  border: 7px solid transparent !important; border-radius: 14px;
  background: linear-gradient(#103226, #103226) padding-box,
              repeating-linear-gradient(45deg, #d7263d 0 12px, #fff6e8 12px 24px) border-box !important;
}
canvas.fx-back, canvas.fx-front { position: fixed; inset: 0; width: 100vw; height: 100vh; pointer-events: none; }
canvas.fx-back { z-index: 0; }
canvas.fx-front { z-index: 20; }
.fx-garland { position: fixed; inset: 0 0 auto; display: flex; justify-content: space-around; z-index: 21;
  pointer-events: none; border-top: 3px solid #0b2219; }
.fx-garland i { width: 11px; height: 17px; border-radius: 45% 45% 50% 50%; margin-top: 2px;
  --c: #ff4545; background: var(--c); box-shadow: 0 0 14px 3px var(--c);
  animation: twinkle 1.6s ease-in-out infinite; animation-delay: calc(var(--i) * -.23s); }
.fx-garland i:nth-child(4n+2) { --c: #ffd23f; }
.fx-garland i:nth-child(4n+3) { --c: #41d67a; }
.fx-garland i:nth-child(4n) { --c: #56b8ff; }
@keyframes twinkle { 50% { opacity: .45; } }
.fx-pal { position: fixed; bottom: 4px; font-size: clamp(44px, 7vw, 84px); z-index: 19; pointer-events: none;
  transform-origin: 50% 100%; animation: boogie 1.1s ease-in-out infinite alternate; }
.fx-left { left: 8px; }
.fx-right { right: 8px; animation-delay: -.55s; }
@keyframes boogie { from { transform: rotate(-16deg) scaleY(.92); } to { transform: rotate(16deg) scaleY(1.08); } }
.fx-sleigh { position: fixed; left: 0; font-size: 46px; white-space: nowrap; z-index: 22; pointer-events: none;
  filter: drop-shadow(0 0 12px #ffe29a); }
.fx-mode { position: fixed; top: 30px; right: 12px; z-index: 23; cursor: pointer; padding: 6px 14px;
  border: 2px solid #ffd45e; border-radius: 99px; background: #a4262c; color: #fff; font: 600 14px system-ui; }
html:not([data-fx="unhinged"]) .fx-pal { display: none; }
html[data-fx="still"] :is(.fx-garland i, .gradio-container::before) { animation: none; }
html[data-fx="still"] .gradio-container::before { animation: none; }
html.fx-gpu .gradio-container::before { display: none; }
@media (prefers-reduced-motion: reduce) { .fx-garland i, .fx-pal { animation: none; } }
.gradio-container::before {
  content: ""; position: fixed; inset: 0; pointer-events: none; z-index: 1000; opacity: .5;
  background-image:
    radial-gradient(2px 2px at 30px 40px, #fff 50%, transparent 51%),
    radial-gradient(3px 3px at 140px 120px, #fff 50%, transparent 51%),
    radial-gradient(1.5px 1.5px at 90px 210px, #fff 50%, transparent 51%);
  background-size: 260px 260px;
  animation: snow 14s linear infinite;
}
@keyframes snow { to { background-position: 0 260px, 0 260px, 0 260px; } }
@media (prefers-reduced-motion: reduce) { .gradio-container::before { animation: none; } }
"""

demo = gr.ChatInterface(
    respond,
    chatbot=gr.Chatbot(show_label=False, scale=1),
    title="🎄 Holiday Gift Helper 🎁",
    description=f"Gift ideas, budget comparisons, shipping dates and card messages. The bot's date is {generate.TODAY}.",
    examples=EXAMPLES,
    fill_height=True,
    analytics_enabled=False,
)

if __name__ == "__main__":
    theme = gr.themes.Soft(primary_hue="red", secondary_hue="green",
                           font=["system-ui", "sans-serif"], font_mono=["ui-monospace", "monospace"])
    demo.launch(server_name="127.0.0.1", server_port=7860, theme=theme, css=CSS, footer_links=[],
                head=f"<script type='module'>{(Path(__file__).parent / 'chat_fx.js').read_text()}</script>")

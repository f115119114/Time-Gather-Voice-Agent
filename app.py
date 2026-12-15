"""
Voice customer service for 拾光桌遊所 (Time Gather Board Game Cafe).

Speak (or type) -> ASR -> agent with tools and RAG -> answer -> TTS.
The right side shows what happened behind the voice: the three steps with their time, what the
speech recognition heard, one readable card per tool call (raw JSON inside), and the bookings table.

Run it with:  python app.py
"""

import html
import json
import time

import gradio as gr

import cafe_agent
import voice

GREETING = "Hello 您好！Tap the microphone and ask about hours, games, fees, rules, or book a private room."

# ---------------------------------------------------------------- look: light pink
CSS = """
:root { --pink-bg:#FFF5F8; --pink-card:#FFFFFF; --pink-line:#F6CFDD; --pink-soft:#FDE4EC; --pink-main:#E0668F;
        --pink-deep:#B83F6C; --ink:#4A2B38; --ink-soft:#8A6475; --ok:#3F9A72; }
.gradio-container { background: var(--pink-bg) !important; color: var(--ink); max-width: 1500px !important; }
#title h2 { color: var(--pink-deep); margin: 4px 0 2px; }
#title p  { color: var(--ink-soft); margin: 0; }
button.primary { background: var(--pink-main) !important; border-color: var(--pink-main) !important; color: #fff !important; }
button.secondary { background: var(--pink-soft) !important; color: var(--pink-deep) !important; border-color: var(--pink-line) !important; }
.card { background: var(--pink-card); border: 1.5px solid var(--pink-line); border-radius: 16px; padding: 14px 16px; margin-bottom: 12px; }
.card h4 { margin: 0 0 10px; color: var(--pink-deep); font-size: 15px; letter-spacing: .02em; }
.steps { display: flex; gap: 8px; align-items: stretch; }
.step { flex: 1; border-radius: 12px; padding: 8px 10px; background: var(--pink-soft); color: var(--ink-soft); text-align: center; font-size: 14px; }
.step b { display: block; font-size: 15px; color: var(--ink-soft); }
.step.active { background: #FFF; border: 2px dashed var(--pink-main); color: var(--pink-deep); }
.step.active b { color: var(--pink-deep); }
.step.done { background: var(--pink-main); color: #fff; }
.step.done b { color: #fff; }
.arrow { align-self: center; color: var(--pink-main); font-weight: 700; }
.heard { font-size: 17px; color: var(--ink); background: var(--pink-soft); border-radius: 10px; padding: 8px 12px; }
.tool { border: 1px solid var(--pink-line); border-radius: 12px; padding: 8px 12px; margin-bottom: 8px; background: #FFFDFE; }
.tool .name { display: inline-block; background: var(--pink-main); color: #fff; border-radius: 999px; padding: 1px 10px; font-size: 13px; font-family: Consolas, monospace; }
.tool .name.write { background: var(--pink-deep); }
.tool .sum { margin-top: 6px; font-size: 15px; }
.tool details { margin-top: 4px; font-size: 12px; color: var(--ink-soft); }
.tool pre { white-space: pre-wrap; word-break: break-all; background: var(--pink-bg); border-radius: 8px; padding: 6px 8px; margin: 4px 0; }
table.book { width: 100%; border-collapse: collapse; font-size: 14px; }
table.book th { text-align: left; color: var(--pink-deep); border-bottom: 2px solid var(--pink-line); padding: 6px 8px; white-space: nowrap; }
table.book td { padding: 7px 8px; border-bottom: 1px solid var(--pink-soft); white-space: nowrap; }
.tag { border-radius: 999px; padding: 1px 10px; font-size: 12px; font-weight: 600; }
.tag.confirmed { background: #DDF3E8; color: var(--ok); } .tag.cancelled { background: #EEE; color: #888; }
.muted { color: var(--ink-soft); font-size: 14px; }
"""
THEME = gr.themes.Soft(primary_hue="pink", secondary_hue="rose", neutral_hue="stone")

WRITE_TOOLS = {"book_room", "cancel_booking"}


# ---------------------------------------------------------------- the right side (HTML)

def _e(x):
    return html.escape(str(x))


def summarize(tool, args, r):
    """One readable line for a tool call."""
    if "error" in r and tool != "calculate_play_fee":
        return f"Problem: {_e(r['error'])}"
    if tool == "get_shop_info":
        return f"Looked up shop information: <b>{_e(args.get('topic', ''))}</b>" if r.get("found") else "No such topic"
    if tool == "check_game_status":
        if not r.get("found"):
            return "The game is <b>not</b> in the shop list"
        g = r["games"][0]
        how = r["matched_by"]
        how = "exact name" if how == "name" else how.replace("fuzzy alias", "matched by sound and spelling").replace("alias", "known name")
        state = "available" if g["available"] else "not available now"
        return f"Found <b>{_e(g['name'])}</b> ({_e(how)}): {_e(g['players'])}, NT${g['hourly_rate']}/h, {state}"
    if tool == "calculate_play_fee":
        if "error" in r:
            return _e(r["error"])
        return f"{r['people']} people × {r['hours']} h = <b>NT${r['final_total']}</b> ({_e(r['discount_applied'])})"
    if tool == "search_shop_rules":
        if not r.get("found"):
            return "No matching rule in the shop rules"
        c = r["chunks"][0]
        return f"Matched rule: <b>{_e(c['title'])}</b> (score {c['score']})"
    if tool == "check_room_availability":
        rooms = ", ".join(f"{_e(x['room'])} ({x['capacity']})" for x in r.get("available_rooms", []))
        return f"Free rooms for {r['people']} people on {_e(r['date'])} {_e(r['start_time'])}: <b>{rooms or 'none'}</b>"
    if tool == "book_room":
        return (f"<b>Booked #{r['booking_id']}</b>: {_e(r['room'])}, {_e(r['date'])} {_e(r['start_time'])} to "
                f"{_e(r['end_time'])}, {r['people']} people") if r.get("booked") else f"Not booked: {_e(r.get('error', ''))}"
    if tool == "cancel_booking":
        return f"<b>Cancelled #{r['booking_id']}</b>: {_e(r['policy'])}" if r.get("cancelled") else f"Not cancelled: {_e(r.get('error', ''))}"
    if tool == "transfer_to_human":
        return "Handed over to the shop staff"
    return _e(json.dumps(r, ensure_ascii=False)[:120])


def steps_html(heard=None, think=None, speak=None, active=None, typed=False):
    """The three steps. heard/think/speak are seconds when finished; `active` names the running step."""
    def one(key, label, secs):
        if key == "heard" and typed and (active != "heard"):
            cls, text = "done", "Typed"
        elif secs is not None:
            cls, text = "done", f"{label} {secs:.1f} s"
        elif active == key:
            cls, text = "active", f"{label}…"
        else:
            cls, text = "", label
        return f'<div class="step {cls}"><b>{_e(text)}</b></div>'
    labels = [("heard", "Heard", heard), ("think", "Thinking", think), ("speak", "Speaking", speak)]
    return '<div class="steps">' + '<div class="arrow">›</div>'.join(one(k, l, s) for k, l, s in labels) + "</div>"


def panel_html(steps, heard_text="", trace=None):
    out = ['<div class="card" id="steps"><h4>Behind the voice</h4>', steps, "</div>"]
    out.append('<div class="card"><h4>What the speech recognition heard</h4>')
    out.append(f'<div class="heard" id="heard">{_e(heard_text)}</div>' if heard_text else '<div class="muted" id="heard">(nothing yet)</div>')
    out.append("</div>")
    out.append('<div class="card" id="tools"><h4>Tool calls</h4>')
    if trace:
        for e in trace:
            cls = "name write" if e["tool"] in WRITE_TOOLS else "name"
            raw = json.dumps({"arguments": e["arguments"], "result": e["result"]}, ensure_ascii=False, indent=1)
            out.append(f'<div class="tool"><span class="{cls}">{_e(e["tool"])}</span>'
                       f'<div class="sum">{summarize(e["tool"], e["arguments"], e["result"])}</div>'
                       f'<details><summary>raw data</summary><pre>{_e(raw)}</pre></details></div>')
    else:
        out.append('<div class="muted">(no tool was needed)</div>' if heard_text else '<div class="muted">(nothing yet)</div>')
    out.append("</div>")
    return "".join(out)


def bookings_html():
    rows = cafe_agent.list_bookings()
    out = ['<div class="card" id="bookings"><h4>Bookings (SQLite)</h4>']
    if not rows:
        out.append('<div class="muted">No bookings yet.</div>')
    else:
        out.append('<table class="book"><tr><th>No.</th><th>Name</th><th>Room</th><th>Date</th><th>Start</th><th>Hours</th><th>People</th><th>Status</th></tr>')
        for no, name, room, date, start, hours, people, status in rows:
            out.append(f"<tr><td>{no}</td><td>{_e(name)}</td><td>{_e(room)}</td><td>{_e(date)}</td><td>{_e(start)}</td>"
                       f'<td>{hours}</td><td>{people}</td><td><span class="tag {_e(status)}">{_e(status)}</span></td></tr>')
        out.append("</table>")
    out.append("</div>")
    return "".join(out)


IDLE_PANEL = panel_html(steps_html())
SKIP = gr.update()


# ---------------------------------------------------------------- one turn (a generator: the screen updates step by step)

def handle(audio_path, text, history):
    """Outputs: chat, panel, spoken answer, bookings, microphone, textbox."""
    history = history or []
    text = (text or "").strip()
    typed = not audio_path
    t_heard = None

    if audio_path:
        yield history, panel_html(steps_html(active="heard")), SKIP, SKIP, SKIP, SKIP
        try:
            text, t_heard = voice.transcribe(audio_path)
        except Exception as e:
            history = history + [{"role": "assistant", "content": f"(ASR error) {e}"}]
            yield history, IDLE_PANEL, None, bookings_html(), None, ""
            return
    if not text:
        yield history, IDLE_PANEL, None, bookings_html(), None, ""
        return

    history = history + [{"role": "user", "content": text}]
    steps = steps_html(heard=t_heard, active="think", typed=typed)
    yield history, panel_html(steps, text), SKIP, SKIP, None, ""

    convo = [m for m in history if m["content"] != GREETING]   # the greeting is for the screen only
    t0 = time.time()
    try:
        answer, trace = cafe_agent.run_agent(convo)
    except Exception as e:
        answer, trace = f"(system message) API error: {e}", []
    t_think = time.time() - t0
    history = history + [{"role": "assistant", "content": answer}]
    steps = steps_html(heard=t_heard, think=t_think, active="speak", typed=typed)
    yield history, panel_html(steps, text, trace), SKIP, bookings_html(), SKIP, SKIP

    spoken, t_speak = None, None
    try:
        spoken, t_speak = voice.synthesize(answer)
    except Exception as e:
        history[-1]["content"] += f"\n\n(TTS error: {e})"
    steps = steps_html(heard=t_heard, think=t_think, speak=t_speak if t_speak is not None else 0.0, typed=typed)
    yield history, panel_html(steps, text, trace), spoken, bookings_html(), None, ""


def reset():
    return [{"role": "assistant", "content": GREETING}], IDLE_PANEL, None, bookings_html(), None, ""


# ---------------------------------------------------------------- the page

with gr.Blocks(title="拾光桌遊所 - Voice Customer Service") as demo:
    gr.Markdown(
        "## 🎲 拾光桌遊所 Time Gather Board Game Cafe: Voice Customer Service\n"
        "Speak or type. The agent looks up the database, searches the shop rules (RAG), and can book a private room.",
        elem_id="title",
    )
    with gr.Row():
        with gr.Column(scale=5):
            with gr.Row():
                mic = gr.Audio(sources=["microphone"], type="filepath", label="1. Tap record, speak, then stop", scale=1)
                speaker = gr.Audio(label="2. Spoken answer", autoplay=True, interactive=False, scale=1)
            chatbot = gr.Chatbot(value=[{"role": "assistant", "content": GREETING}], height=380, label="Conversation")
            with gr.Row():
                box = gr.Textbox(placeholder="Or type your question here", show_label=False, scale=8)
                send = gr.Button("Send", variant="primary", scale=1)
                clear = gr.Button("Clear", scale=1)
        with gr.Column(scale=5):
            panel = gr.HTML(IDLE_PANEL)
            table = gr.HTML(bookings_html())

    outputs = [chatbot, panel, speaker, table, mic, box]
    mic.stop_recording(handle, [mic, box, chatbot], outputs, show_progress="hidden")
    send.click(handle, [gr.State(None), box, chatbot], outputs, show_progress="hidden")
    box.submit(handle, [gr.State(None), box, chatbot], outputs, show_progress="hidden")
    clear.click(reset, outputs=outputs, show_progress="hidden")

if __name__ == "__main__":
    demo.launch(inbrowser=True, theme=THEME, css=CSS)


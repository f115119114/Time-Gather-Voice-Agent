"""Make the three text slides of the demo video (title, results, closing) as 1280x720 PNG files in video/slides/."""
import re
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent / "slides"
OUT.mkdir(exist_ok=True)

results = (ROOT / "tests" / "results.md").read_text(encoding="utf-8")
m = re.search(r"(\d+)/(\d+) correct", results)
correct, total = (m.group(1), m.group(2)) if m else ("?", "?")
t = re.search(r"ASR ([\d.]+)s, agent ([\d.]+)s", results)
asr_s, agent_s = (t.group(1), t.group(2)) if t else ("?", "?")

CSS = """
*{box-sizing:border-box} body{margin:0;width:1280px;height:720px;font-family:'Segoe UI','Microsoft JhengHei',Arial,sans-serif;
background:#FFF5F8;color:#4A2B38;display:flex;flex-direction:column;justify-content:center;padding:0 110px}
h1{font-size:68px;margin:0 0 8px;line-height:1.1} h2{font-size:40px;margin:0 0 28px}
.zh{font-size:36px;color:#B83F6C;margin:0 0 30px} .sub{font-size:30px;color:#444;margin:0 0 50px}
.note{font-size:22px;color:#B83F6C;border-left:6px solid #E0668F;padding:6px 16px;background:#FDE4EC;width:fit-content}
.bar{width:90px;height:8px;background:#B83F6C;margin-bottom:34px;border-radius:4px}
.big{display:flex;gap:40px;margin-bottom:34px} .card{flex:1;border:2px solid #F6CFDD;border-radius:16px;padding:26px 30px;background:#FFFFFF}
.num{font-size:84px;font-weight:700;color:#B83F6C;line-height:1} .lab{font-size:24px;color:#444;margin-top:10px}
ul{font-size:28px;line-height:1.6;margin:0;padding-left:30px}
"""

slides = {
    "title": f"""<div class="bar"></div><h1>Time Gather Voice Agent</h1><div class="zh">拾光桌遊所 語音客服</div>
<div class="sub">Talk to ask about games, fees and rules, book a private room, and hear the answer.</div>
<div class="sub" style="font-size:24px;margin-bottom:34px">Final project, Deep Learning &nbsp;|&nbsp; 林慧芸</div>
<div class="note">The customer voice and the narrator voice in this video are synthetic (text-to-speech).</div>""",
    "results": f"""<h2>Results: speech in, right tool out</h2>
<div class="big"><div class="card"><div class="num">{correct}/{total}</div><div class="lab">spoken questions: right tool chosen</div></div>
<div class="card"><div class="num">{asr_s} s</div><div class="lab">speech recognition (test average)</div></div>
<div class="card"><div class="num">{agent_s} s</div><div class="lab">agent, model and tools (test average)</div></div></div>
<ul><li>Fuzzy game names: Catan, Katen, Caton all find 卡坦島</li>
<li>Booking: read back, then yes, then saved; the tool re-checks the slot</li>
<li>Not yet: real-time voice, interruption, noisy recordings</li></ul>""",
    "closing": """<div class="bar"></div><h1>Thank you</h1><div class="zh">拾光桌遊所 語音客服</div>
<div class="sub">Code, README, tests and screenshots are on GitHub.</div>
<div class="note">All voices in this video are synthetic.</div>""",
}

with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge")
    pg = b.new_page(viewport={"width": 1280, "height": 720})
    for name, body in slides.items():
        pg.set_content(f"<html><head><meta charset='utf-8'><style>{CSS}</style></head><body>{body}</body></html>")
        pg.screenshot(path=str(OUT / f"{name}.png"))
        print("saved", name)
    b.close()


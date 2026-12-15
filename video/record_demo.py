"""Record the real app in a browser (screen video) while a synthetic customer voice talks to it.

The app must already run on http://127.0.0.1:7861 with CAFE_DB pointing to cafe_demo.db (see build step in
video/README-video.txt). The customer's lines (video/customer/*.mp3) are played into the page's microphone
(WebAudio), so the app really records, recognizes and answers them. Writes video/rec/events.json and the
answer audio files, which build_video.py uses.
"""
import base64
import json
import re
import sqlite3
import subprocess
import time
from pathlib import Path

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
VID = Path(__file__).resolve().parent
REC = VID / "rec"
REC.mkdir(exist_ok=True)
URL = "http://127.0.0.1:7861"
DB = ROOT / "cafe_demo.db"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
W, H = 1600, 900

INIT = """
(() => {
  const md = navigator.mediaDevices;
  const orig = md.getUserMedia.bind(md);
  md.getUserMedia = async (c) => {
    if (c && c.audio) {
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      const dest = ctx.createMediaStreamDestination();
      window.__last = {ctx, dest};
      return dest.stream;
    }
    return orig(c);
  };
  window.__play = async () => {
    const {ctx, dest} = window.__last;
    await ctx.resume();
    const bin = Uint8Array.from(atob(window.__clipB64), ch => ch.charCodeAt(0));
    const buf = await ctx.decodeAudioData(bin.buffer);
    const src = ctx.createBufferSource(); src.buffer = buf; src.connect(dest); src.start();
    return buf.duration;
  };
})();
"""

CLIPS = {"fee": "1_fee", "catan": "2_catan", "book": "3a_book", "name": "3b_name", "yes": "3c_yes"}


def duration(path):
    out = subprocess.run([FFMPEG, "-i", str(path)], capture_output=True).stderr.decode("utf-8", "replace")
    h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", out).groups()
    return int(h) * 3600 + int(m) * 60 + float(s)


def audio_srcs(pg):
    return pg.eval_on_selector_all("audio", "els => els.map(e => e.currentSrc || e.src)")


def clear_bookings():
    if DB.exists():
        con = sqlite3.connect(DB)
        con.execute("DELETE FROM bookings")
        con.commit()
        con.close()


class Recorder:
    def __init__(self, pg, ctx, t0):
        self.pg, self.ctx, self.t0, self.n, self.prev_src = pg, ctx, t0, 0, None

    def now(self):
        return time.time() - self.t0

    def load(self):
        self.prev_src = None
        self.pg.goto(URL)
        self.pg.wait_for_timeout(3000)
        return self.now()

    def fetch(self, src):
        """Download the spoken answer (a blob: or http URL) from inside the page."""
        b64 = self.pg.evaluate("""async (u) => { const r = await fetch(u); const blob = await r.blob();
            return await new Promise(res => { const fr = new FileReader(); fr.onload = () => res(fr.result.split(",")[1]); fr.readAsDataURL(blob); }); }""", src)
        return base64.b64decode(b64)

    def turn(self, name):
        pg = self.pg
        clip = VID / "customer" / f"{CLIPS[name]}.mp3"
        dur = duration(clip)
        pg.evaluate("b => { window.__clipB64 = b; }", base64.b64encode(clip.read_bytes()).decode())
        heard_before = pg.inner_text("#heard").strip()
        pg.get_by_role("button", name=re.compile("Record|錄製")).first.click()
        pg.wait_for_timeout(600)
        pg.evaluate("window.__play()")
        t_play = self.now()
        pg.wait_for_timeout(int((dur + 1.6) * 1000))
        pg.get_by_role("button", name=re.compile("Stop|停止")).first.click()
        t_stop = self.now()
        # The turn is finished when the side panel shows the new "Time ... Agent: ... TTS:" line.
        # (The microphone's own recording also appears as a blob for a moment, so wait for the panel first.)
        src = None
        for _ in range(900):  # up to 90 s
            steps = pg.inner_text("#steps")
            heard = pg.inner_text("#heard").strip()
            if heard and heard != "(nothing yet)" and heard != heard_before and re.search(r"Speaking\s+[\d.]+ s", steps):
                pg.wait_for_timeout(500)
                srcs = [s for s in audio_srcs(pg) if s]
                if srcs and srcs[-1] != self.prev_src:
                    src = srcs[-1]
                    break
            pg.wait_for_timeout(100)
        t_answer = self.now()
        if src is None:
            raise RuntimeError(f"no spoken answer for {name}")
        self.prev_src = src
        self.n += 1
        mp3 = REC / f"answer_{self.n}.mp3"
        mp3.write_bytes(self.fetch(src))
        pg.wait_for_timeout(1500)
        return {"clip": name, "clip_file": str(clip), "clip_dur": dur, "t_play": t_play, "t_stop": t_stop,
                "t_answer": t_answer, "answer_file": str(mp3), "answer_dur": duration(mp3),
                "panel": pg.inner_text("body")}


def main():
    events = {}
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge", args=[
            "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
            "--autoplay-policy=no-user-gesture-required"])
        ctx = b.new_context(viewport={"width": W, "height": H}, locale="en-US", record_video_dir=str(REC),
                            record_video_size={"width": W, "height": H}, permissions=["microphone"])
        ctx.add_init_script(INIT)
        pg = ctx.new_page()
        t0 = time.time()
        rec = Recorder(pg, ctx, t0)
        clear_bookings()

        # Demo 1: a fee question
        for attempt in range(3):
            ready = rec.load()
            turn = rec.turn("fee")
            if "648" in turn["panel"]:
                break
        pg.screenshot(path=str(ROOT / "images" / "screen1.png"))
        events["d1"] = {"ready": ready, "turns": [turn]}

        # Demo 2: speech recognition mishears "Catan"
        for attempt in range(3):
            ready = rec.load()
            turn = rec.turn("catan")
            if "sound and spelling" in turn["panel"]:
                break
        pg.screenshot(path=str(ROOT / "images" / "screen3.png"))
        events["d2"] = {"ready": ready, "turns": [turn], "fuzzy": "sound and spelling" in turn["panel"]}

        # Demo 3: a booking in three spoken turns
        for attempt in range(3):
            clear_bookings()
            ready = rec.load()
            turns = [rec.turn(n) for n in ("book", "name", "yes")]
            con = sqlite3.connect(DB)
            booked = con.execute("SELECT COUNT(*) FROM bookings WHERE status='confirmed'").fetchone()[0]
            con.close()
            if booked:
                break
        pg.screenshot(path=str(ROOT / "images" / "screen2.png"))
        events["d3"] = {"ready": ready, "turns": turns, "booked": bool(booked)}
        pg.wait_for_timeout(1500)
        events["t_end"] = rec.now()
        ctx.close()
        events["video"] = str(pg.video.path())
        b.close()
    (REC / "events.json").write_text(json.dumps(events, ensure_ascii=False, indent=2), encoding="utf-8")
    print("video:", events["video"])
    for k in ("d1", "d2", "d3"):
        print(k, "ready", round(events[k]["ready"], 1), [(t["clip"], round(t["t_play"], 1), round(t["t_stop"], 1),
              round(t["t_answer"], 1), round(t["answer_dur"], 1)) for t in events[k]["turns"]])
    print("checks:", "fuzzy", events["d2"]["fuzzy"], "booked", events["d3"]["booked"])


if __name__ == "__main__":
    main()





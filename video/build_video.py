"""Build the demo video from the screen recording (record_demo.py), the slides, the narration and the subtitles.

Run from the project folder:   python video/build_video.py
Output in video/:  demo.mp4 (subtitles burned in), demo.srt, narration.mp3, narration.srt
All voices are synthetic: the customer (video/customer/*.mp3), the narrator (edge-tts), and the app's own spoken answers.
The app audio is the app's real output; long answers are cut after a few seconds (with a short fade) to keep the video short.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import imageio_ffmpeg
from pydub import AudioSegment

ROOT = Path(__file__).resolve().parent.parent
VID = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import voice  # noqa: E402

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
AudioSegment.converter = FFMPEG
PARTS = VID / "parts"
if PARTS.exists():
    shutil.rmtree(PARTS)
PARTS.mkdir()
(VID / "parts" / "audio").mkdir()
EV = json.loads((VID / "rec" / "events.json").read_text(encoding="utf-8"))
SRC = Path(EV["video"]).relative_to(VID).as_posix()
SR = 44100
OFFSET = 0.8   # the screen video starts about 0.8 s after the clock of events.json (measured from the first record click)

NARRATOR, RATE = "en-US-AriaNeural", "+4%"

NARR = {
    "intro": "Hello, this is Time Gather Voice Agent, a voice customer service for a board game cafe. "
             "The customer voice in this demo is synthetic, made with text-to-speech.",
    "d1": "First, a price question. The right panel shows what was heard, the tool called, and the time of each step.",
    "d2": "Now a hard case. Speech recognition wrote Caton, not Catan, but the game tool matches names by sound and spelling.",
    "d3a": "Next, a booking. The agent reads everything back, and books only after a yes.",
    "d3b": "The booking is saved in the database. This is new since my midterm project.",
    "arch": "Here is how it works. Speech recognition, a language model with eight tools, a SQLite database, "
            "RAG search over the shop rules, and speech synthesis.",
    "results": "The hardest part is that speech makes input uncertain, so I added fuzzy matching and a read-back before every booking. "
               "In thirteen spoken tests, the right tool was chosen thirteen times.",
    "close": "It is not real-time yet. Thank you for watching.",
}

CUSTOMER_SUB = {
    "fee": "We are four people playing for three hours. How much is it?",
    "catan": "Do you have Catan?",
    "book": "I want a private room next Saturday at 2 p.m., eight people, three hours.",
    "name": "My name is Wang Daming. My phone is 0912 345 678.",
    "yes": "Yes, that is right. Please book it.",
}
AGENT_SUB = {
    "fee": "For four people for three hours: NT$720 at the normal price, 10% off for three hours, so you pay NT$648. Welcome to the cafe!",
    "catan": "Yes, we have Catan. It is a strategy game for 3 to 4 players, NT$60 per hour, and it is available.",
    "book": "May I have your name and phone number? I will read the date, time, hours, people and room back to you to confirm.",
    "name": ["Let me confirm: Mr. Wang Daming, phone 0-9-1-2-3-4-5-6-7-8,",
             "December 19 at 2 p.m., three hours, eight people, Misty Hall. Is that correct? If so, please say yes, and I will book it."],
    "yes": "Booked. Number 1, December 19, 2 to 5 p.m., 8 people. Minimum spend: one drink per person, or NT$100 of drinks.",
}
ANSWER_CAP = {k: 99.0 for k in ("fee", "catan", "book", "name", "yes")}   # play every answer to the end


def run(args):
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", *args], check=True, cwd=VID)


def rel(p):
    return os.path.relpath(Path(p).resolve(), VID).replace("\\", "/")


def to_wav(path, name):
    out = PARTS / "audio" / f"{name}.wav"
    run(["-i", rel(path), "-ar", str(SR), "-ac", "1", rel(out)])
    return AudioSegment.from_wav(str(out))


H264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30"]
VF = "scale=1280:720:force_original_aspect_ratio=decrease:flags=lanczos,pad=1280:720:(ow-iw)/2:(oh-ih)/2:white,setsar=1"

parts, audio_events, cues = [], [], []   # audio_events: (time, AudioSegment); cues: (start, end, text)
T = 0.0
n_part = 0


def add_part(path, dur):
    global T
    parts.append(path)
    T += dur
    return T - dur


def next_name(prefix):
    global n_part
    n_part += 1
    return f"parts/{prefix}{n_part:02d}.mp4"


def clip_part(ss, dur, speed=1.0):
    """A piece of the screen recording. speed > 1 plays it faster (the length of the output is dur)."""
    out = next_name("v")
    run(["-ss", f"{max(ss - OFFSET, 0):.3f}", "-t", f"{dur * speed:.3f}", "-i", SRC, "-vf", f"{VF},setpts=PTS/{speed:.4f},fps=30", "-an", *H264, out])
    return add_part(out, dur)


def still_part(image, dur):
    out = next_name("s")
    run(["-loop", "1", "-framerate", "30", "-t", f"{dur:.3f}", "-i", rel(image), "-vf", f"{VF},fps=30", "-an", *H264, out])
    return add_part(out, dur)


def frame_part(at, dur):
    """Freeze one frame of the screen recording."""
    png = PARTS / f"f{n_part + 1:02d}.png"
    run(["-ss", f"{max(at - OFFSET, 0):.3f}", "-i", SRC, "-frames:v", "1", rel(png)])
    return still_part(png, dur)


def synth(sent, p):
    if p.exists():
        return
    for attempt in range(4):
        try:
            voice.synthesize(sent, str(p), voice=NARRATOR, rate=RATE)
            return
        except Exception:
            time.sleep(2)
    raise RuntimeError("narration TTS failed")


def narration(key, start):
    """Synthesize the sentences of one narration block and place them from `start`. Returns the end time."""
    t = start
    for i, sent in enumerate(re.split(r"(?<=[.!?])\s+", NARR[key])):
        p = PARTS / "audio" / f"n_{key}_{i}.mp3"
        synth(sent, p)
        seg = to_wav(p, f"n_{key}_{i}")
        audio_events.append((t, seg, "narr"))
        cues.append((t, t + len(seg) / 1000, sent, "narr"))
        t += len(seg) / 1000 + 0.3
    return t - 0.3


def narr_length(key):
    """Length of a narration block, found by synthesizing it first (the result is reused)."""
    total = 0.0
    for i, sent in enumerate(re.split(r"(?<=[.!?])\s+", NARR[key])):
        p = PARTS / "audio" / f"n_{key}_{i}.mp3"
        synth(sent, p)
        total += len(to_wav(p, f"n_{key}_{i}")) / 1000 + 0.3
    return total - 0.3


def narrated_still_or_frame(key, source, at=None):
    """Hold a picture while the narration block is spoken."""
    dur = narr_length(key) + 0.7
    start = T
    if at is None:
        still_part(source, dur)
    else:
        frame_part(at, dur)
    narration(key, start + 0.3)


def demo_turn(turn, speed_wait=1.0):
    """customer speaks -> (fast-forward while the agent thinks) -> the app speaks its answer."""
    name = turn["clip"]
    lead = 0.6
    a_start = turn["t_play"] - lead
    a_dur = lead + turn["clip_dur"] + 0.4
    t0 = clip_part(a_start, a_dur)
    audio_events.append((t0 + lead, to_wav(turn["clip_file"], f"c_{name}"), "cust"))
    cues.append((t0 + lead, t0 + lead + turn["clip_dur"], f"Customer: {CUSTOMER_SUB[name]}", "cust"))
    wait_from = a_start + a_dur
    wait_len = turn["t_answer"] - 0.3 - wait_from
    if wait_len > 0.6:
        speed = max(1.0, wait_len / speed_wait)
        w0 = clip_part(wait_from, wait_len / speed, speed)
        cues.append((w0, w0 + wait_len / speed, "(sped up: the agent is thinking)", "note"))
    ans = to_wav(turn["answer_file"], f"a_{name}")
    play = min(len(ans) / 1000, ANSWER_CAP[name])
    ans = ans[: int(play * 1000)]
    if play < turn["answer_dur"] - 0.2:
        ans = ans.fade_out(600)
    # The recording keeps only about 1.5 s after the answer appears (then the page is reloaded or the next
    # turn starts), so show 1.3 s of the real video and hold the last good frame while the answer is spoken.
    c0 = clip_part(turn["t_answer"] - 0.3, 1.3)
    frame_part(turn["t_answer"] + 1.0, max(0.1, play + 0.9 - 1.3))
    audio_events.append((c0 + 0.3, ans, "app"))
    sub = AGENT_SUB[name]
    parts_txt = sub if isinstance(sub, list) else [sub]
    weights = [len(x) for x in parts_txt]
    cur = c0 + 0.3
    for i, (txt, w) in enumerate(zip(parts_txt, weights)):
        span = play * w / sum(weights)
        cues.append((cur, cur + span, ("Agent: " if i == 0 else "") + txt, "agent"))
        cur += span
    return c0 + play + 0.6   # a time near the end of the answer (the frame to freeze)


# ---------------------------------------------------------------- build the timeline
SLIDES = VID / "slides"
narrated_still_or_frame("intro", SLIDES / "title.png")

d1 = EV["d1"]
end_frame = d1["turns"][0]["t_answer"] + 1.0
demo_turn(d1["turns"][0])
narrated_still_or_frame("d1", None, at=end_frame)

d2 = EV["d2"]
end_frame = d2["turns"][0]["t_answer"] + 1.0
demo_turn(d2["turns"][0])
narrated_still_or_frame("d2", None, at=end_frame)

d3 = EV["d3"]
narrated_still_or_frame("d3a", None, at=d3["ready"] - 0.4)
for tr in d3["turns"]:
    demo_turn(tr)
last = d3["turns"][-1]
narrated_still_or_frame("d3b", None, at=last["t_answer"] + 1.0)

narrated_still_or_frame("arch", ROOT / "images" / "architecture.png")
narrated_still_or_frame("results", SLIDES / "results.png")
narrated_still_or_frame("close", SLIDES / "closing.png")

# ---------------------------------------------------------------- audio track
total_ms = int((T + 0.5) * 1000)
mix = AudioSegment.silent(duration=total_ms, frame_rate=SR)
narr_only = AudioSegment.silent(duration=total_ms, frame_rate=SR)
for t, seg, kind in audio_events:
    mix = mix.overlay(seg, position=int(t * 1000))
    if kind == "narr":
        narr_only = narr_only.overlay(seg, position=int(t * 1000))
mix.export(str(PARTS / "mix.wav"), format="wav")
narr_only.export(str(PARTS / "narr.wav"), format="wav")
run(["-i", "parts/narr.wav", "-b:a", "128k", "narration.mp3"])

# ---------------------------------------------------------------- subtitles


def srt_time(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


COLOR = {"narr": None, "cust": "#FFD54F", "agent": "#8FD3FF", "note": "#BBBBBB"}
with open(VID / "demo.srt", "w", encoding="utf-8") as f, open(VID / "narration.srt", "w", encoding="utf-8") as g:
    n = m = 0
    for a, b, text, kind in sorted(cues):
        c = COLOR[kind]
        body = f'<font color="{c}">{text}</font>' if c else text
        n += 1
        f.write(f"{n}\n{srt_time(a)} --> {srt_time(b)}\n{body}\n\n")
        if kind == "narr":
            m += 1
            g.write(f"{m}\n{srt_time(a)} --> {srt_time(b)}\n{text}\n\n")

# ---------------------------------------------------------------- put it together
(PARTS / "list.txt").write_text("".join(f"file '{Path(p).name}'\n" for p in parts), encoding="utf-8")
run(["-f", "concat", "-safe", "0", "-i", "parts/list.txt", "-c", "copy", "parts/silent.mp4"])
style = "FontName=Arial,FontSize=11,BorderStyle=3,Outline=1,Shadow=0,BackColour=&H99000000,MarginV=14,Alignment=2"
run(["-i", "parts/silent.mp4", "-i", "parts/mix.wav", "-vf", f"subtitles=demo.srt:force_style='{style}'",
     *H264, "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", "demo.mp4"])
print(f"demo.mp4: {T:.1f} s ({int(T // 60)}:{int(T % 60):02d}), {len(parts)} pieces, {len(cues)} subtitle cues")







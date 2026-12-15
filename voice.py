"""
Speech in and speech out.

ASR (speech -> text): any OpenAI-format /audio/transcriptions server (school iAI "Asr", Groq Whisper, ...).
    Chinese output is converted to Traditional Chinese with OpenCC, because Whisper writes simplified.
TTS (text -> speech): edge-tts (no key needed).
"""

import asyncio
import os
import re
import tempfile
import threading
import time
from pathlib import Path

import edge_tts
from dotenv import load_dotenv
from openai import OpenAI
from opencc import OpenCC

load_dotenv(Path(__file__).parent / ".env")

ASR_MODEL = os.getenv("ASR_MODEL_NAME", "Asr")
asr_client = OpenAI(
    api_key=os.getenv("ASR_API_KEY") or os.getenv("API_KEY"),
    base_url=os.getenv("ASR_API_URL") or os.getenv("LLM_API_URL"),
    timeout=60.0,
)
_to_tw = OpenCC("s2twp")

# Words the shop uses. Whisper-style servers take them as a "prompt" to spell them right.
VOCAB_HINT = "拾光桌遊所，卡坦島、卡卡頌、璀璨寶石、阿瓦隆、狼人殺、機密代號、矮人礦坑、電力公司、農家樂、包廂預約。"

VOICES = {"zh": "zh-TW-HsiaoChenNeural", "en": "en-US-JennyNeural"}
_ZH = re.compile(r"[一-鿿]")


def transcribe(audio_path):
    """Return (text, seconds). The vocabulary hint is optional: if the server rejects it, retry without."""
    t0 = time.time()
    # The school server returns EMPTY text when a prompt is given (tested), so the hint is off by default.
    # Set ASR_USE_PROMPT=1 for servers that support it (for example Groq Whisper).
    attempts = ({"prompt": VOCAB_HINT}, {}) if os.getenv("ASR_USE_PROMPT") == "1" else ({},)
    text = ""
    for kwargs in attempts:
        try:
            with open(audio_path, "rb") as f:
                result = asr_client.audio.transcriptions.create(model=ASR_MODEL, file=f, **kwargs)
            text = (getattr(result, "text", "") or "").strip()
        except Exception:
            if not kwargs:
                raise
        if text:
            break
    if _ZH.search(text):
        text = _to_tw.convert(text)
    return text, time.time() - t0


def _run_async(coro):
    """asyncio.run in a fresh thread, so it also works when an event loop is already running (Gradio)."""
    box = {}

    def worker():
        try:
            box["value"] = asyncio.run(coro)
        except Exception as e:
            box["error"] = e

    t = threading.Thread(target=worker)
    t.start()
    t.join()
    if "error" in box:
        raise box["error"]
    return box.get("value")


def clean_for_speech(text):
    """Remove what should not be read aloud: markdown marks and the (source: ...) tail is kept short."""
    text = re.sub(r"[*_`#>]+", "", text)
    return text.strip()


def synthesize(text, out_path=None, voice=None, rate="+0%"):
    """Return (mp3 path, seconds)."""
    t0 = time.time()
    text = clean_for_speech(text)
    voice = voice or (VOICES["zh"] if _ZH.search(text) else VOICES["en"])
    out_path = out_path or tempfile.mktemp(suffix=".mp3")

    async def go():
        await edge_tts.Communicate(text, voice, rate=rate).save(out_path)

    # edge-tts uses an online service and sometimes fails: retry twice
    for attempt in range(3):
        try:
            _run_async(go())
            break
        except Exception:
            if attempt == 2:
                raise
            time.sleep(1.0)
    return out_path, time.time() - t0

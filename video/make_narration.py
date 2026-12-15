"""Make the customer's lines for the demo (synthetic voices). record_demo.py plays them into the app's microphone.

Run from the project folder:   python video/make_narration.py
Output: video/customer/*.mp3

(The narration itself is made by build_video.py, together with the subtitles and the final video.)
The customer voices are SYNTHETIC (edge-tts): the video says so on the title slide and in the narration.
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import voice  # noqa: E402

OUT = Path(__file__).resolve().parent / "customer"
OUT.mkdir(exist_ok=True)

CUSTOMER = {
    "1_fee": ("我們四個人玩三個小時，總共多少錢？", "zh-TW-HsiaoChenNeural"),
    "2_catan": ("Do you have Catan?", "en-US-JennyNeural"),
    "3a_book": ("我想訂包廂，下個星期六下午兩點，八個人，玩三個小時。", "zh-TW-HsiaoChenNeural"),
    "3b_name": ("我的名字是王大明，電話 0912 345 678。", "zh-TW-HsiaoChenNeural"),
    "3c_yes": ("對，沒問題，請幫我訂。", "zh-TW-HsiaoChenNeural"),
}

for name, (text, v) in CUSTOMER.items():
    path, secs = voice.synthesize(text, str(OUT / f"{name}.mp3"), voice=v)
    print(f"{name:<8} {v:<24} {secs:.1f}s")
    time.sleep(1.0)

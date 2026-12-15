"""Make the test speech files (mp3) from tests/cases.json with edge-tts, for the evaluation in run_eval.py.
Run from the project folder:  python tests/make_test_audio.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
import time
sys.path.insert(0, str(ROOT))
import voice  # noqa: E402

out_dir = ROOT / "tests" / "audio"
out_dir.mkdir(exist_ok=True)
cases = json.loads((ROOT / "tests" / "cases.json").read_text(encoding="utf-8"))

# Alternate two Taiwanese voices and one English voice, so the test is not about one voice only
zh_voices = ["zh-TW-HsiaoChenNeural", "zh-TW-HsiaoYuNeural"]
for i, case in enumerate(cases):
    is_zh = re.search(r"[一-鿿]", case["text"])
    v = zh_voices[i % 2] if is_zh else "en-US-JennyNeural"
    path, secs = voice.synthesize(case["text"], str(out_dir / f"{case['id']}.mp3"), voice=v)
    print(f"{case['id']:<14} {v:<24} {secs:.1f}s")
    time.sleep(1.5)



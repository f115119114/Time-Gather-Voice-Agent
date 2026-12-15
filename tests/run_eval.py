"""Evaluate the whole voice pipeline: speech file -> ASR -> agent -> check which tools were called.
Uses a separate test database. Writes tests/results.md (a table you can paste into the README).
Run from the project folder:  python tests/run_eval.py
"""
import json
import os
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["CAFE_DB"] = str(ROOT / "cafe_test.db")  # must be set before importing cafe_agent
sys.path.insert(0, str(ROOT))
import cafe_agent  # noqa: E402
import voice  # noqa: E402

cases = json.loads((ROOT / "tests" / "cases.json").read_text(encoding="utf-8"))
rows, ok_count, asr_t, agent_t = [], 0, [], []

for case in cases:
    audio = ROOT / "tests" / "audio" / f"{case['id']}.mp3"
    heard, t_asr = voice.transcribe(str(audio))
    t0 = time.time()
    answer, trace = cafe_agent.run_agent([{"role": "user", "content": heard}])
    t_agent = time.time() - t0
    used = [e["tool"] for e in trace]
    ok = all(tool in used for tool in case["expect"]) and bool(case["expect"] or not used)
    ok_count += ok
    asr_t.append(t_asr)
    agent_t.append(t_agent)
    rows.append((case["id"], case["text"], heard, ", ".join(used) or "-", "pass" if ok else "FAIL", t_asr, t_agent))
    print(f"{'PASS' if ok else 'FAIL'}  {case['id']:<12} heard={heard!r} tools={used}")

lines = [
    f"Tool routing from speech: {ok_count}/{len(cases)} correct ({100 * ok_count / len(cases):.0f}%)",
    f"Average time: ASR {statistics.mean(asr_t):.1f}s, agent {statistics.mean(agent_t):.1f}s",
    "",
    "| Case | Said | Heard (ASR) | Tools called | Result | ASR s | Agent s |",
    "|---|---|---|---|---|---|---|",
]
for r in rows:
    lines.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} | {r[5]:.1f} | {r[6]:.1f} |")
(ROOT / "tests" / "results.md").write_text("\n".join(lines), encoding="utf-8")
print("\n" + "\n".join(lines[:2]))

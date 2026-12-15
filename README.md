# Time Gather Voice Agent (拾光桌遊所 語音客服)

A voice customer-service agent for a board game cafe: customers **speak** to ask about games, fees and shop rules, and to **book a private room**; the agent answers from a database and the shop rules and **speaks** back.

**Chinese version:** [README.zh-TW.md](README.zh-TW.md)

▶ **Demo video (2:55):**

[![Watch the demo video](https://img.youtube.com/vi/lstquq0PzL4/hqdefault.jpg)](https://www.youtube.com/watch?v=lstquq0PzL4)

| A fee question by voice | A room booked by conversation | Speech recognition mishears a game name |
|---|---|---|
| ![fee question by voice, with the tool trace](images/screen1.png) | ![room booking saved in the database](images/screen2.png) | ![Katen is matched to Catan](images/screen3.png) |

---

## 1. The problem and who it is for

- **Situation.** Before a visit, customers ask the shop on its website or social media: opening hours, whether a game is in stock, how much it costs, the pet and food rules, and room booking.
- **Users.** Board game players, students, group organisers, and the shop staff, who answer the same questions all day.
- **Problem today.** In my midterm project the agent answered correctly, but only by typing. Customers who are walking, riding or carrying things cannot type, and a booking still had to be done by phone or by a person.
- **Goal.** Let the customer *talk* and get a *spoken* answer, and let the agent finish the booking itself.
- **Strengths.** It never answers from memory (every fact comes from a tool), it reads every booking back before saving, it still finds the game when speech recognition mishears the name, and the right panel shows what happened behind the voice.

## 2. What it does

- Speech in, speech out: microphone → text → agent → spoken answer.
- Shop facts, game stock and rates (SQLite), fee calculation with discounts, and shop rules by semantic search (RAG) with the source named.
- **New since the midterm:** checks which private rooms are free, books a room (writes to the database, no double booking), and cancels a booking and tells which cancellation rule applies.
- Mixed Chinese and English: "我想玩 Power Grid" finds 電力公司; "Katen" finds 卡坦島.
- A light pink screen with a side panel: three steps (heard, thinking, speaking) with their time, what the speech recognition heard, one readable card for every tool call (the raw data can be opened), and the bookings table.

## 3. How it works

```text
 microphone ──► ASR (school iAI "Asr", Whisper large-v3-turbo) ──► OpenCC (simplified → Traditional)
                                                                        │ text
                                                                        ▼
        ┌───────────────────  Agent loop (Furen-large, function calling)  ───────────────────┐
        │ get_shop_info  check_game_status  calculate_play_fee  search_shop_rules (RAG)       │
        │ check_room_availability  book_room  cancel_booking  transfer_to_human               │
        └──────┬───────────────────────────┬──────────────────────────────────┬──────────────┘
               ▼                           ▼                                  ▼
        SQLite (shop_info,           shop_rules.txt ──► Embedding model     bookings table
        games, rooms, bookings)      (cosine similarity, top 2)             (written by book_room)
                                                                        │ answer text
                                                                        ▼
                                                           edge-tts ──► spoken answer
```

![System architecture](images/architecture.png)

| Part | Model or service |
|---|---|
| Speech recognition | school iAI `Asr` (Whisper large-v3-turbo), OpenAI-format API |
| Traditional Chinese | OpenCC `s2twp` |
| Agent / chat | `Furen-large` with function calling |
| RAG embeddings | `Embedding` (school iAI) |
| Speech synthesis | edge-tts (`zh-TW-HsiaoChenNeural`, `en-US-JennyNeural`) |
| Data | SQLite |
| Screen | Gradio, Python 3 |

**The hardest part: speech makes every input uncertain.** Speech recognition mishears game names ("Catan" became "Katen"), writes digits in different ways, and mixes languages. Three things keep the agent safe:

1. **Fuzzy game lookup:** exact match → alias table (English names and known misspellings) → approximate string matching. The tool reports `matched_by`, and the system prompt tells the agent to confirm a fuzzy match with the customer.
2. **Read-back before writing:** the agent may call `book_room` only after reading name, phone number, date, time, hours, people and room back and hearing "yes". The tool itself also checks opening hours, closed Mondays, room size and overlapping bookings, so a wrong call cannot create a bad booking.
3. **Tool descriptions that separate "facts" from "rules"**, kept from the midterm after it misrouted the pet rule to the facts tool.

## 4. Results

Speech-to-answer test with 13 spoken questions (`python tests/run_eval.py`, full table in `tests/results.md`):

| Measure | Result |
|---|---|
| Correct tool chosen from speech | **13 / 13** |
| Average ASR time | 0.4 s |
| Average agent time (model + tools) | 3.1 s |
| Speech synthesis | about 1 to 2 s per answer |

- **Works well:** facts, rules with sources, fees (including the NT$70 games), room availability, complaints and off-topic refusal. A multi-turn booking (ask → name and phone → read-back → yes) writes the booking to the database.
- **Does not work well, and why:**
  - The 13 test questions are short and clearly spoken; real noise, accents and fast speech are not tested yet.
  - The model sometimes writes a room name slightly wrong ("霧廳"); `book_room` now accepts close names, but the read-back can still show the wrong one.
  - The agent step is the slowest (about 3 s, and about 7 s when it checks rooms), so the answer is not instant.
  - Not real-time: the customer speaks, stops, and waits. There is no interruption.
- **Next:** real-time speech with Gemini Live (interruption), a test with noisy recordings, and a LINE bot front end.

The test speech files in `tests/audio/` are **synthetic** (made with edge-tts, `tests/make_test_audio.py`); they are not recordings of real people.

## 5. How to run

```bash
pip install -r requirements.txt
cp .env.example .env        # Windows: copy .env.example .env  -- then fill in the keys
python app.py               # opens http://127.0.0.1:7860
```

Try: "請問週末的營業時間？", "我們四個人玩三小時多少錢？", "我想訂下個星期六下午兩點的包廂，八個人，三小時".

To repeat the evaluation: `python tests/make_test_audio.py` then `python tests/run_eval.py`.

```text
├── app.py              # Gradio screen: microphone, spoken answer, side panel
├── cafe_agent.py       # database, tools, RAG, agent loop
├── voice.py            # ASR and TTS
├── shop_info.csv  games.csv  shop_rules.txt   # sample data (made up)
├── tests/              # test questions, synthetic test audio, evaluation script
├── requirements.txt  .env.example  .gitignore
└── images/             # screenshots and diagram for this README
```

## 6. AI tools used

- **Claude (Claude Code)** and **Gemini**: helped write and debug the code and the system prompt, and drafted this README. I tested the tools and the evaluation myself.
- Models used inside the app: Furen-large, Embedding, Whisper large-v3-turbo (school iAI), edge-tts voices.

## 7. References and credits

- Midterm project (the base of this agent): https://github.com/f115119114/Time-Gather-Board-Game-Cafe
- Course lecture notebooks: Whisper ASR, TTS, and the agent + RAG customer-service unit (NKUST Deep Learning).
- Final project guide: https://github.com/dr-chenglung/term-project-guide
- Libraries: [Gradio](https://www.gradio.app), [OpenAI Python SDK](https://github.com/openai/openai-python), [edge-tts](https://github.com/rany2/edge-tts), [OpenCC (python port)](https://github.com/yichen0831/opencc-python), NumPy, python-dotenv.
- Data: the shop, games, rules and rooms are **made up** for this course.
- Voices: all speech in the tests is synthetic (edge-tts). Add here any real voice you record, with the speaker's permission.

# Time Gather Voice Agent (拾光桌遊所 語音客服)

**English** | [中文](README.zh-TW.md)

> A voice customer-service agent for a board game cafe: customers **speak** to ask about games, fees and shop rules, or to **book a private room**, and the agent answers from a database and **speaks** back.

## Demo Video

[![Watch the demo video (2 min 56 s)](https://img.youtube.com/vi/lstquq0PzL4/hqdefault.jpg)](https://www.youtube.com/watch?v=lstquq0PzL4)

The customer voice in the video and in the tests is **synthetic** (text-to-speech), not a real person.

## Screenshots

| A fee question by voice | A room booked by conversation | Speech recognition mishears a game name |
|---|---|---|
| ![fee question by voice, with the tool trace](images/screen1.png) | ![room booking saved in the database](images/screen2.png) | ![Katen is matched to Catan](images/screen3.png) |

## 1. The Problem and Who It Is For

| | |
|---|---|
| The situation | Before a visit, customers ask the shop on its website or social media: opening hours, whether a game is in stock, the price, the pet and food rules, and room booking. |
| Who uses it | Board game players, students, group organisers, and the shop staff who answer the same questions all day. |
| The problem today | In my midterm project the agent answered correctly, but only by typing. People who are walking or carrying things cannot type, and a booking still had to be made by phone or by a person. |
| My goal | The customer talks and hears an answer, and the agent finishes the booking itself. |
| Its strengths | It never answers from memory (every fact comes from a tool), reads every booking back before saving it, still finds the game when speech recognition mishears the name, and shows on screen what happened behind the voice. |

## 2. What It Does

- Speech in, speech out: microphone → text → agent → spoken answer.
- Shop facts, game stock and rates (SQLite), fee calculation with discounts, and shop rules by semantic search (RAG) with the source named.
- **New since the midterm:** checks which private rooms are free, books a room (written to the database, no double booking), and cancels a booking and tells which cancellation rule applies.
- Mixed Chinese and English: "我想玩 Power Grid" finds 電力公司; "Katen" finds 卡坦島.
- A light pink screen with a side panel: three steps (heard, thinking, speaking) with their time, what the speech recognition heard, one readable card for each tool call, and the bookings table.

## 3. How It Works

### System architecture

![System architecture](images/architecture.png)

The microphone audio goes to the school iAI speech model (Whisper large-v3-turbo), and OpenCC turns the result into Traditional Chinese. The text goes to an agent loop (`Furen-large` with function calling) that chooses among 8 tools: shop facts, game status, fee calculation, shop-rule search (RAG), room availability, booking, cancelling, and transfer to a human. Facts and bookings live in SQLite; the rules are searched by embedding similarity. The final answer text is turned into speech by edge-tts.

### Technologies and frameworks

| | What I used |
|---|---|
| Language | Python 3 |
| Speech models and APIs | School iAI `Asr` (Whisper large-v3-turbo), edge-tts (`zh-TW-HsiaoChenNeural`, `en-US-JennyNeural`) |
| LLM, agent or RAG | `Furen-large` through the OpenAI library (function calling), school iAI `Embedding` with cosine similarity (NumPy) |
| User interface | Gradio |
| Other libraries and tools | SQLite, OpenCC, python-dotenv, FFmpeg and Playwright (only to record the demo video) |
| Where it runs | My Windows laptop, in the browser |

### The hardest part

Speech makes every input uncertain: recognition mishears game names ("Catan" became "Katen"), writes numbers in different ways, and mixes languages. I handled it in three ways. First, game lookup is fuzzy: exact match, then an alias table, then approximate string matching, and the agent is told to confirm a fuzzy match with the customer. Second, the agent may call `book_room` only after it reads name, phone, date, time, hours, people and room back and hears "yes"; the tool also checks opening hours, closed Mondays, room size and overlaps, so a wrong call cannot create a bad booking. Third, the tool descriptions separate "facts" from "rules", which fixed a misrouting of the pet rule in the midterm.

## 4. Results

Speech-to-answer test with 13 spoken questions (`python tests/run_eval.py`, full table in `tests/results.md`): the right tool was chosen **13 / 13** times.

- **What works well**: facts, rules with sources, fees (including the NT$70 games), room availability, complaints and off-topic refusal. A multi-turn booking (ask → name and phone → read-back → yes) writes the booking to the database.
- **What does not work yet, and why**: the 13 test questions are short and clearly spoken, so real noise, accents and fast speech are not tested. The model sometimes writes a room name slightly wrong ("霧廳"); `book_room` accepts close names, but the read-back can still show the wrong one. It is not real-time: the customer speaks, stops, and waits, and cannot interrupt.
- **Speed**: speech recognition about 0.4 s, agent (model and tools) about 3.1 s (about 7 s when it checks rooms), speech synthesis about 1 to 2 s.
- **What I would add next**: real-time speech with Gemini Live (interruption), a test with noisy recordings, and a LINE bot front end.

## 5. How to Run It

1. Install the packages: `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`) and put your own keys in it. **Never upload `.env`.**
3. Run: `python app.py`, then open the link it prints (http://127.0.0.1:7860).

A microphone and a browser are needed. Try: "請問週末的營業時間？", "我們四個人玩三小時多少錢？", "我想訂下個星期六下午兩點的包廂，八個人，三小時". To repeat the evaluation: `python tests/make_test_audio.py`, then `python tests/run_eval.py`.

## 6. AI Tools Used

- **Claude (Claude Code)** and **Gemini**: helped write and debug the code and the system prompt, and drafted this README. I ran and checked the tests myself.
- Models used inside the app: Furen-large, Embedding and Whisper large-v3-turbo (school iAI), and edge-tts voices.

## 7. References and Credits

- **Papers, articles and tutorials**: [Robust Speech Recognition via Large-Scale Weak Supervision (Whisper)](https://arxiv.org/abs/2212.04356); course lecture notebooks on Whisper ASR, TTS, and the agent + RAG customer-service unit (NKUST Deep Learning); [final project guide](https://github.com/dr-chenglung/term-project-guide).
- **Documentation**: [Gradio](https://www.gradio.app), [OpenAI Python SDK](https://github.com/openai/openai-python), [edge-tts](https://github.com/rany2/edge-tts), [OpenCC (Python port)](https://github.com/yichen0831/opencc-python), NumPy, python-dotenv.
- **Models and services**: School iAI `Asr`, `Furen-large` and `Embedding`; edge-tts.
- **Data**: the shop, games, rules and rooms are **made up** for this course.
- **Voices**: all speech in the video and in `tests/audio/` is **synthetic** (edge-tts); no real person's voice is used.
- **Images and icons**: screenshots are from my own app; the architecture diagram was drawn by me with code.
- **Code from others**: my own midterm project, the base of this agent: https://github.com/f115119114/Time-Gather-Board-Game-Cafe

## Project Files

```text
├── app.py              # Gradio screen: microphone, spoken answer, side panel
├── cafe_agent.py       # database, tools, RAG, agent loop
├── voice.py            # ASR and TTS
├── shop_info.csv  games.csv  shop_rules.txt   # sample data (made up)
├── tests/              # test questions, synthetic test audio, evaluation script
├── video/              # scripts used to record and build the demo video, subtitles
├── requirements.txt  .env.example  .gitignore
└── images/             # screenshots and diagram for this README
```

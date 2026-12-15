"""
Core of the voice customer-service agent for Time Gather Board Game Cafe (拾光桌遊所).

This is the midterm agent (SQLite + function calling + RAG), extended for the final project:
  * fuzzy game-name matching, so a speech-recognition mistake ("卡丹島") still finds "卡坦島"
  * three new tools that WRITE to the database: room availability, room booking, booking cancellation
  * the fee tool now knows that some games cost NT$70 per hour

The speech part (ASR and TTS) lives in voice.py, the screen in app.py.
"""

import csv
import difflib
import json
import os
import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from dotenv import load_dotenv
from openai import OpenAI

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")

CHAT_MODEL = os.getenv("MODEL_NAME", "Furen-large")
EMBED_MODEL = os.getenv("EMBEDDING_MODEL_NAME", "Embedding")

client = OpenAI(api_key=os.getenv("API_KEY"), base_url=os.getenv("LLM_API_URL"), timeout=60.0)
embed_client = OpenAI(
    api_key=os.getenv("EMBEDDING_API_KEY") or os.getenv("API_KEY"),
    base_url=os.getenv("EMBEDDING_API_URL") or os.getenv("LLM_API_URL"),
    timeout=60.0,
)

# ---------------------------------------------------------------------------
# 1. Database. shop_info and games are rebuilt at every start from the CSV files.
#    rooms and bookings are kept between runs, so a booking made by voice stays.
# ---------------------------------------------------------------------------

DB_PATH = os.getenv("CAFE_DB", str(BASE_DIR / "cafe.db"))
connection = sqlite3.connect(DB_PATH, check_same_thread=False)
connection.row_factory = sqlite3.Row
cursor = connection.cursor()

cursor.execute("DROP TABLE IF EXISTS shop_info")
cursor.execute("CREATE TABLE shop_info (topic TEXT PRIMARY KEY, content TEXT NOT NULL)")
cursor.execute("DROP TABLE IF EXISTS games")
cursor.execute(
    """CREATE TABLE games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT, category TEXT, players TEXT, hourly_rate INTEGER, available TEXT)"""
)
cursor.execute("CREATE TABLE IF NOT EXISTS rooms (name TEXT PRIMARY KEY, capacity INTEGER NOT NULL)")
cursor.execute(
    """CREATE TABLE IF NOT EXISTS bookings (
        booking_id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_name TEXT NOT NULL,
        phone TEXT NOT NULL,
        room TEXT NOT NULL,
        date TEXT NOT NULL,
        start_time TEXT NOT NULL,
        hours INTEGER NOT NULL,
        people INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'confirmed',
        created_at TEXT NOT NULL)"""
)

with open(BASE_DIR / "shop_info.csv", newline="", encoding="utf-8") as f:
    cursor.executemany(
        "INSERT INTO shop_info (topic, content) VALUES (?, ?)",
        [(r["topic"], r["content"]) for r in csv.DictReader(f)],
    )
with open(BASE_DIR / "games.csv", newline="", encoding="utf-8") as f:
    cursor.executemany(
        "INSERT INTO games (name, category, players, hourly_rate, available) VALUES (?, ?, ?, ?, ?)",
        [(r["name"], r["category"], r["players"], int(r["hourly_rate"]), r["available"]) for r in csv.DictReader(f)],
    )
# Sample data: the shop says "3 private rooms for 6 to 30 people"; these names and sizes are made up.
cursor.executemany(
    "INSERT OR IGNORE INTO rooms (name, capacity) VALUES (?, ?)",
    [("星夜廳", 6), ("迷霧廳", 12), ("王國廳", 30)],
)
connection.commit()

SHOP_TOPICS = [r["topic"] for r in cursor.execute("SELECT topic FROM shop_info")]
GAME_NAMES = [r["name"] for r in cursor.execute("SELECT name FROM games")]

# ---------------------------------------------------------------------------
# 2. RAG over shop_rules.txt (built on first use, so the app starts fast)
# ---------------------------------------------------------------------------

MIN_SCORE = 0.45
_chunks, _chunk_vectors = None, None


def embed(texts):
    response = embed_client.embeddings.create(model=EMBED_MODEL, input=texts)
    return np.array([item.embedding for item in response.data], dtype="float32")


def _load_rules():
    global _chunks, _chunk_vectors
    if _chunks is not None:
        return
    _chunks = []
    rules_file = BASE_DIR / "shop_rules.txt"
    if rules_file.exists():
        content = rules_file.read_text(encoding="utf-8")
        for sec in re.split(r"\n(?=##\s+)", content.strip()):
            lines = sec.strip().split("\n", 1)
            title = lines[0].replace("##", "").strip()
            text = lines[1].strip() if len(lines) > 1 else ""
            if title and text:
                _chunks.append({"title": title, "text": text})
    _chunk_vectors = embed([f"{c['title']}\n{c['text']}" for c in _chunks]) if _chunks else np.empty((0, 0))


# ---------------------------------------------------------------------------
# 3. Tools
# ---------------------------------------------------------------------------

# English names and common speech-recognition variants -> the Chinese name in the database
GAME_ALIASES = {
    "catan": "卡坦島", "settlers of catan": "卡坦島", "卡丹島": "卡坦島", "卡坦": "卡坦島",
    "carcassonne": "卡卡頌", "卡卡松": "卡卡頌",
    "splendor": "璀璨寶石",
    "avalon": "阿瓦隆", "the resistance avalon": "阿瓦隆",
    "werewolf": "狼人殺", "werewolves": "狼人殺",
    "codenames": "機密代號", "code names": "機密代號",
    "dwarf": "矮人礦坑", "saboteur": "矮人礦坑",
    "exploding kittens": "爆炸貓",
    "love letter": "情書",
    "geistesblitz": "閃靈快手", "ghost blitz": "閃靈快手",
    "dixit": "妙語說書人", "說書人": "妙語說書人",
    "power grid": "電力公司", "電力公司": "電力公司",
    "agricola": "農家樂",
    "wingspan": "翼神手記",
    "pandemic": "瘟疫危機",
}


def get_shop_info(topic):
    """Return general store information."""
    row = cursor.execute("SELECT content FROM shop_info WHERE topic = ?", (topic,)).fetchone()
    if row is None:
        return {"found": False, "topics_available": SHOP_TOPICS}
    return {"found": True, "topic": topic, "content": row["content"]}


def _game_rows(names):
    marks = ",".join("?" for _ in names)
    return cursor.execute(
        f"SELECT name, category, players, hourly_rate, available FROM games WHERE name IN ({marks})", names
    ).fetchall()


def check_game_status(game_name):
    """Find a board game by name. Tries: substring, alias table, then fuzzy matching (for ASR mistakes)."""
    query = re.sub(r"[《》「」\s]+", " ", game_name).strip()
    low = query.lower()

    rows = cursor.execute(
        "SELECT name, category, players, hourly_rate, available FROM games WHERE name LIKE ?", (f"%{query}%",)
    ).fetchall()
    matched_by = "name"

    if not rows:
        for alias, real in GAME_ALIASES.items():
            if alias in low or low in alias and len(low) >= 3:
                rows = _game_rows([real])
                matched_by = f"alias ({alias})"
                break

    if not rows and len(low) >= 4:  # an English name mis-spelled by speech recognition: "Caton", "Katen"
        close_alias = difflib.get_close_matches(low, list(GAME_ALIASES), n=1, cutoff=0.6)
        if close_alias:
            rows = _game_rows([GAME_ALIASES[close_alias[0]]])
            matched_by = f"fuzzy alias ({close_alias[0]})"

    if not rows:
        close = difflib.get_close_matches(query.replace(" ", ""), GAME_NAMES, n=1, cutoff=0.5)
        if close:
            rows = _game_rows(close)
            matched_by = "fuzzy"

    if not rows:
        return {"found": False, "note": f"'{game_name}' 目前不在店內的遊戲清單中。"}
    return {
        "found": True,
        "matched_by": matched_by,
        "games": [
            {
                "name": r["name"], "category": r["category"], "players": r["players"],
                "hourly_rate": r["hourly_rate"], "available": r["available"] == "yes",
            }
            for r in rows
        ],
    }


def calculate_play_fee(hours: int, people: int, is_student: bool = False, game_name: str = ""):
    """Table fee. NT$60 per person per hour; games such as 電力公司 and 農家樂 are NT$70."""
    if hours <= 0 or people <= 0:
        return {"error": "時數與人數必須大於 0。"}
    base_rate = 60
    if game_name:
        found = check_game_status(game_name)
        if found.get("found"):
            base_rate = found["games"][0]["hourly_rate"]
    raw_total = hours * people * base_rate
    # Discounts are never combined: the best single one applies (shop_rules.txt)
    if is_student:
        discount_rate, note = 0.8, "學生優惠 8 折 (20% off)"
    elif hours >= 3:
        discount_rate, note = 0.9, "遊玩滿 3 小時享 9 折 (10% off)"
    else:
        discount_rate, note = 1.0, "原價無折扣"
    return {
        "hours": hours, "people": people, "is_student": is_student,
        "base_rate_per_hour_person": base_rate, "raw_total": raw_total,
        "final_total": int(round(raw_total * discount_rate)), "discount_applied": note,
    }


def search_shop_rules(question, k=2):
    """Semantic search (RAG) over the shop rules."""
    _load_rules()
    if not _chunks:
        return {"found": False, "note": "店內規章尚未載入。"}
    q = embed([question])[0]
    scores = _chunk_vectors @ q / (np.linalg.norm(_chunk_vectors, axis=1) * np.linalg.norm(q))
    best = [i for i in np.argsort(scores)[::-1][:k] if scores[i] >= MIN_SCORE]
    if not best:
        return {"found": False, "note": "店內規定中未涵蓋此問題。"}
    return {
        "found": True,
        "chunks": [
            {"title": _chunks[i]["title"], "text": _chunks[i]["text"], "score": round(float(scores[i]), 3)}
            for i in best
        ],
    }


def transfer_to_human():
    return {
        "message": "請至拾光桌遊所櫃檯洽詢現場店長，或撥打 07-123-4567、透過 FB/IG 官方粉絲專頁私訊，我們將由專人為您處理。",
        "note": (
            "The hand-over is done. First politely apologize or explain why in one sentence, "
            "then provide this contact message. Do not say that you will directly transfer the call, "
            "because you cannot. Do not call this tool again."
        ),
    }


# ---- room booking (new in the final project) -------------------------------

def _parse_slot(date, start_time, hours):
    """Return (start datetime, end datetime), or raise ValueError with a message for the customer."""
    try:
        start = datetime.strptime(f"{date} {start_time}", "%Y-%m-%d %H:%M")
    except ValueError:
        raise ValueError("日期或時間格式錯誤，請使用 YYYY-MM-DD 與 HH:MM。")
    if hours < 1 or hours > 8:
        raise ValueError("預約時數必須在 1 到 8 小時之間。")
    end = start + timedelta(hours=hours)
    if start < datetime.now():
        raise ValueError("預約時間已經過去，請選擇未來的時段。")
    weekday = start.weekday()  # Monday = 0
    if weekday == 0:
        raise ValueError("每週一為固定公休日，無法預約。")
    open_hour = 13 if weekday <= 4 else 10
    if start.hour < open_hour or end > start.replace(hour=23, minute=0) or end.date() != start.date():
        raise ValueError(f"營業時間為 {open_hour}:00 到 23:00，預約時段需在營業時間內。")
    return start, end


def _room_is_free(room, start, end):
    rows = cursor.execute(
        "SELECT start_time, hours FROM bookings WHERE room = ? AND date = ? AND status = 'confirmed'",
        (room, start.strftime("%Y-%m-%d")),
    ).fetchall()
    for r in rows:
        b_start = datetime.strptime(f"{start:%Y-%m-%d} {r['start_time']}", "%Y-%m-%d %H:%M")
        b_end = b_start + timedelta(hours=r["hours"])
        if start < b_end and end > b_start:
            return False
    return True


def check_room_availability(date: str, start_time: str, hours: int, people: int):
    """List private rooms that fit the group and are free in the time slot."""
    try:
        start, end = _parse_slot(date, start_time, hours)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    rooms = cursor.execute("SELECT name, capacity FROM rooms WHERE capacity >= ? ORDER BY capacity", (people,)).fetchall()
    if not rooms:
        return {"ok": False, "error": f"目前最大的包廂只能容納 {max(r['capacity'] for r in cursor.execute('SELECT capacity FROM rooms'))} 人。"}
    free = [{"room": r["name"], "capacity": r["capacity"]} for r in rooms if _room_is_free(r["name"], start, end)]
    return {"ok": True, "date": date, "start_time": start_time, "hours": hours, "people": people, "available_rooms": free}


def book_room(customer_name: str, phone: str, date: str, start_time: str, hours: int, people: int, room: str = ""):
    """Create a booking in the database. Only call this after the customer has confirmed all details."""
    try:
        start, end = _parse_slot(date, start_time, hours)
    except ValueError as e:
        return {"booked": False, "error": str(e)}
    digits = re.sub(r"\D", "", phone)
    if len(digits) < 8:
        return {"booked": False, "error": "電話號碼不完整，請客人再說一次。"}
    candidates = cursor.execute(
        "SELECT name, capacity FROM rooms WHERE capacity >= ? ORDER BY capacity", (people,)
    ).fetchall()
    if room:  # accept a slightly wrong room name from the model or from speech ("霧廳" -> "迷霧廳")
        names = [c["name"] for c in candidates]
        match = next((n for n in names if room in n or n in room), None) or (
            difflib.get_close_matches(room, names, n=1, cutoff=0.5) or [None])[0]
        candidates = [c for c in candidates if c["name"] == match]
    chosen = next((c["name"] for c in candidates if _room_is_free(c["name"], start, end)), None)
    if chosen is None:
        return {"booked": False, "error": "該時段沒有符合人數的空包廂，請改選其他時段。"}
    cur = cursor.execute(
        "INSERT INTO bookings (customer_name, phone, room, date, start_time, hours, people, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (customer_name, digits, chosen, date, start_time, hours, people, datetime.now().isoformat(timespec="seconds")),
    )
    connection.commit()
    return {
        "booked": True, "booking_id": cur.lastrowid, "room": chosen, "date": date,
        "start_time": start_time, "end_time": end.strftime("%H:%M"), "hours": hours, "people": people,
        "reminder": "低消為每人一杯店內飲品（或達 100 元飲品消費）。",
    }


def cancel_booking(booking_id: int, phone: str):
    """Cancel a booking and tell the customer which cancellation tier of the shop rules applies."""
    row = cursor.execute("SELECT * FROM bookings WHERE booking_id = ?", (booking_id,)).fetchone()
    digits = re.sub(r"\D", "", phone)
    if row is None or row["phone"] != digits:
        return {"cancelled": False, "error": "查無此預約，或電話號碼與預約資料不符。"}
    if row["status"] != "confirmed":
        return {"cancelled": False, "error": "這筆預約已經取消過了。"}
    start = datetime.strptime(f"{row['date']} {row['start_time']}", "%Y-%m-%d %H:%M")
    left = (start - datetime.now()).total_seconds() / 3600
    if left > 24:
        tier = "開始前 24 小時以上取消，不收取任何手續費。"
    elif left >= 3:
        tier = "開始前 3 至 24 小時內取消，將列入延遲取消紀錄。"
    else:
        tier = "開始前 3 小時內取消，視為違規取消（一年內累計三次將暫停線上與電話預約資格）。"
    cursor.execute("UPDATE bookings SET status = 'cancelled' WHERE booking_id = ?", (booking_id,))
    connection.commit()
    return {"cancelled": True, "booking_id": booking_id, "policy": tier,
            "source": "包廂預約與取消退訂規範 (Private Room Booking and Cancellation)"}


def list_bookings(limit: int = 20):
    """For the screen: latest bookings."""
    rows = cursor.execute(
        "SELECT booking_id, customer_name, room, date, start_time, hours, people, status "
        "FROM bookings ORDER BY booking_id DESC LIMIT ?", (limit,)
    ).fetchall()
    return [list(tuple(r)) for r in rows]


TOOL_FUNCTIONS = {
    "get_shop_info": get_shop_info,
    "check_game_status": check_game_status,
    "calculate_play_fee": calculate_play_fee,
    "search_shop_rules": search_shop_rules,
    "check_room_availability": check_room_availability,
    "book_room": book_room,
    "cancel_booking": cancel_booking,
    "transfer_to_human": transfer_to_human,
}

TOOL_SPECS = [
    {"type": "function", "function": {
        "name": "get_shop_info",
        "description": ("Get general factual store information: address, opening hours, phone number, parking, "
                        "payment, Wi-Fi, room facilities. Do NOT use this for pet rules, outside food, cancellation "
                        "rules or other policies (use search_shop_rules)."),
        "parameters": {"type": "object", "properties": {"topic": {"type": "string", "enum": SHOP_TOPICS}},
                       "required": ["topic"]}}},
    {"type": "function", "function": {
        "name": "check_game_status",
        "description": ("Check if a board game is in the shop: player count, hourly rate, availability. "
                        "Accepts Chinese or English names (卡坦島, Catan, Power Grid). If the name looks like a "
                        "speech-recognition mistake, pass it as heard; the tool matches it approximately."),
        "parameters": {"type": "object", "properties": {"game_name": {"type": "string"}}, "required": ["game_name"]}}},
    {"type": "function", "function": {
        "name": "calculate_play_fee",
        "description": ("Calculate the table fee. Always use this for any price calculation. "
                        "Pass game_name if the customer names a game (some cost more per hour)."),
        "parameters": {"type": "object", "properties": {
            "hours": {"type": "integer"}, "people": {"type": "integer"},
            "is_student": {"type": "boolean"}, "game_name": {"type": "string"}},
            "required": ["hours", "people"]}}},
    {"type": "function", "function": {
        "name": "search_shop_rules",
        "description": ("Search detailed shop rules: pets, outside food, room cancellation, damage compensation, "
                        "Wi-Fi and laptop limits, lost items, birthdays, game teaching, discount combining."),
        "parameters": {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]}}},
    {"type": "function", "function": {
        "name": "check_room_availability",
        "description": "Check which private rooms are free for a date, start time, number of hours and group size.",
        "parameters": {"type": "object", "properties": {
            "date": {"type": "string", "description": "YYYY-MM-DD"},
            "start_time": {"type": "string", "description": "HH:MM, 24-hour"},
            "hours": {"type": "integer"}, "people": {"type": "integer"}},
            "required": ["date", "start_time", "hours", "people"]}}},
    {"type": "function", "function": {
        "name": "book_room",
        "description": ("Book a private room (writes to the database). Call it ONLY after the customer has "
                        "heard all the details read back and said yes."),
        "parameters": {"type": "object", "properties": {
            "customer_name": {"type": "string"}, "phone": {"type": "string"},
            "date": {"type": "string", "description": "YYYY-MM-DD"},
            "start_time": {"type": "string", "description": "HH:MM, 24-hour"},
            "hours": {"type": "integer"}, "people": {"type": "integer"},
            "room": {"type": "string", "description": "Optional room name"}},
            "required": ["customer_name", "phone", "date", "start_time", "hours", "people"]}}},
    {"type": "function", "function": {
        "name": "cancel_booking",
        "description": "Cancel a booking. Needs the booking number and the phone number used for the booking.",
        "parameters": {"type": "object", "properties": {
            "booking_id": {"type": "integer"}, "phone": {"type": "string"}},
            "required": ["booking_id", "phone"]}}},
    {"type": "function", "function": {
        "name": "transfer_to_human",
        "description": "Use for complaints, manager requests, refunds, or questions no other tool can answer.",
        "parameters": {"type": "object", "properties": {}, "required": []}}},
]

SYSTEM_PROMPT = """You are the VOICE customer service agent of Time Gather Board Game Cafe (拾光桌遊所) in Kaohsiung, Taiwan. Prices are in New Taiwan dollars, written like NT$60. Your answers are read aloud, so keep them short and natural: two or three sentences, no lists, no markdown, no emoji.

RULES
1. Answer only from tool results. Never answer from memory, never invent anything. If the tools cannot answer, say so plainly.
2. Only talk about this board game cafe. Politely refuse unrelated topics.
3. Answer in Traditional Chinese (繁體中文) unless the customer speaks English.
4. Store facts (hours, address, phone, parking, payment, Wi-Fi) -> get_shop_info.
5. Game questions -> check_game_status. The customer's words come from speech recognition and may be wrong or mix English and Chinese; pass the name as heard. If the tool reports matched_by "fuzzy", confirm the game name with the customer.
6. Fees and discounts -> calculate_play_fee. Never calculate prices yourself.
7. Rules and policies (pets, outside food, cancellation, damage, lost items, birthdays) -> search_shop_rules. End such answers with the source title, e.g. (source: 遺失物協尋與失物招領處理規範).
8. Private room booking: first ask for anything missing (date, start time, hours, number of people, name, phone). Use check_room_availability, then pick the smallest free room that fits (do not ask the customer to choose unless they ask for options). Write room names exactly as the tool returns them (星夜廳, 迷霧廳, 王國廳). Read ALL details back ONCE (name, phone digit by digit, date, time, hours, people, room) and ask for a yes. When the customer says yes (是的, 對, 好, 沒問題, please book), call book_room immediately with those details and tell the booking number. Do not ask again. Speech recognition can mishear names and digits, so always read them back.
9. Cancel a booking -> cancel_booking, which needs the booking number and the phone number. Tell the customer the policy result it returns.
10. Complaints, manager requests, or anything no tool can answer -> transfer_to_human."""

MAX_STEPS = 8
_ZH = re.compile(r"[一-鿿]")


def run_agent(messages_in):
    """messages_in: list of {"role": "user"|"assistant", "content": str}; the last one is the question.
    Returns (answer, trace)."""
    question = messages_in[-1]["content"]
    language = "Traditional Chinese" if _ZH.search(question) else "English"
    now = datetime.now()
    weekday = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"][now.weekday()]
    messages = (
        [{"role": "system", "content": SYSTEM_PROMPT},
         {"role": "system", "content": f"Now: {now:%Y-%m-%d %H:%M}, {weekday}. Resolve words like tomorrow or next Saturday from this date. Reply in {language}."}]
        + [{"role": m["role"], "content": str(m["content"])} for m in messages_in]
    )
    trace = []
    for step in range(MAX_STEPS):
        response = client.chat.completions.create(model=CHAT_MODEL, messages=messages, tools=TOOL_SPECS, temperature=0.2)
        message = response.choices[0].message
        if not message.tool_calls:
            return (message.content or "").strip(), trace
        messages.append(message)
        for call in message.tool_calls:
            try:
                arguments = json.loads(call.function.arguments or "{}")
                result = TOOL_FUNCTIONS[call.function.name](**arguments)
            except Exception as error:  # a bad call must not crash the conversation
                arguments, result = {}, {"error": f"tool call failed: {error}"}
            trace.append({"step": step + 1, "tool": call.function.name, "arguments": arguments, "result": result})
            messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result, ensure_ascii=False)})
    return "抱歉，目前系統忙碌中無法處理您的請求，請至現場櫃檯洽詢店長或私訊官方粉絲專頁。", trace

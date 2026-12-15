# 拾光桌遊所 語音客服 (Time Gather Voice Agent)

桌遊店的語音客服 Agent：顧客**用講的**詢問桌遊、費用與店規，也能**預約包廂**；Agent 依資料庫與店內規章回答，並**用語音**回覆。

**English version:** [README.md](README.md)（評分以英文版為準）

▶ **Demo 影片（2:56）：**

[![Watch the demo video](https://img.youtube.com/vi/lstquq0PzL4/hqdefault.jpg)](https://www.youtube.com/watch?v=lstquq0PzL4)

| 語音詢問費用 | 對話式預約包廂 | 語音辨識聽錯遊戲名稱 |
|---|---|---|
| ![語音詢問費用，右側顯示工具呼叫](images/screen1.png) | ![包廂預約已寫入資料庫](images/screen2.png) | ![Katen 被對應到 Catan](images/screen3.png) |

---

## 1. 問題與使用對象

- **情境。** 顧客到店前會在官網或社群詢問：營業時間、某款桌遊有沒有庫存、費用怎麼算、寵物與外食規定、包廂預約。
- **使用者。** 桌遊玩家、學生、聚會主辦人，以及每天回答同樣問題的店員。
- **現況的問題。** 我的期中專案雖然能正確回答，但只能打字。走路、騎車或手上拿東西的顧客沒辦法打字；預約也仍須打電話或由人處理。
- **目標。** 讓顧客「開口講」就能得到「口語回答」，並由 Agent 直接完成預約。
- **特色。** 所有事實都來自工具、不憑記憶回答；預約前一定把內容念回確認；語音辨識聽錯遊戲名稱時仍能找到；右側面板會顯示語音背後發生了什麼事。

## 2. 主要功能

- 語音輸入、語音輸出：麥克風 → 文字 → Agent → 語音回答。
- 店家資訊、桌遊庫存與費率（SQLite）、含折扣的費用計算、以語意檢索（RAG）查詢店規並標明出處。
- **期中之後新增：** 查詢包廂空檔、預約包廂（寫入資料庫，不會重複預約）、取消預約並說明適用的取消規定。
- 中英夾雜：「我想玩 Power Grid」會找到「電力公司」；辨識成「Katen」也會找到「卡坦島」。
- 淺粉色介面，側邊面板顯示三個步驟（聽到、思考、說話）與各自耗時、語音辨識聽到的文字、每次工具呼叫的易讀卡片（可展開原始資料），以及預約資料表。

## 3. 運作方式

![系統架構圖](images/architecture.png)

| 部分 | 使用的模型或服務 |
|---|---|
| 語音辨識 | 學校 iAI `Asr`（Whisper large-v3-turbo），OpenAI 格式 API |
| 轉繁體中文 | OpenCC `s2twp` |
| Agent／對話 | `Furen-large`，使用 function calling |
| RAG 嵌入向量 | `Embedding`（學校 iAI） |
| 語音合成 | edge-tts（`zh-TW-HsiaoChenNeural`、`en-US-JennyNeural`） |
| 資料 | SQLite |
| 介面 | Gradio、Python 3 |

**最困難的部分：語音讓每個輸入都帶有不確定性。** 語音辨識會聽錯遊戲名稱（例如 Catan 變成 Katen）、數字寫法不一，還會中英夾雜。我用三個做法讓 Agent 保持安全：

1. **模糊的遊戲名稱查詢：** 完全比對 → 別名表（英文名稱與常見錯字）→ 近似字串比對。工具會回傳 `matched_by`，系統提示要求模糊比對的結果須向顧客確認。
2. **寫入前先念回確認：** Agent 要把姓名、電話、日期、時間、時數、人數與包廂念回給顧客，聽到「是」之後才能呼叫 `book_room`。工具本身也會再檢查營業時間、週一公休、包廂人數與時段重疊，就算呼叫錯誤也不會產生不合理的預約。
3. **工具描述明確區分「事實」與「規定」：** 沿用期中專案的作法；當時曾把寵物規定誤判成基本資訊。

## 4. 結果

13 句口說問題的「語音到回答」測試（`python tests/run_eval.py`，完整表格見 `tests/results.md`）：

| 項目 | 結果 |
|---|---|
| 由語音選對工具 | **13 / 13** |
| 平均語音辨識時間 | 0.4 秒 |
| 平均 Agent 時間（模型加工具） | 3.1 秒 |
| 語音合成 | 每則回答約 1 至 2 秒 |

- **做得好的部分：** 店家資訊、附出處的店規、費用（含 NT$70 的遊戲）、包廂空檔、客訴轉人工，以及離題問題的拒答。多輪預約（詢問 → 姓名電話 → 念回確認 → 說「是」）能把預約寫入資料庫。
- **做得不好的部分與原因：**
  - 13 句測試問題都很短、發音清楚，尚未測試雜訊、口音與快速說話。
  - 模型偶爾會把包廂名稱寫錯（例如「霧廳」）。`book_room` 現在能接受相近的名稱，但念回確認時仍可能念成錯的名稱。
  - Agent 這一步最慢（約 3 秒，查包廂時約 7 秒），回答不是即時的。
  - 不是即時對話：顧客說完、停下來、等待回答，目前不能打斷。
- **下一步：** 改用 Gemini Live 做即時語音（可打斷）、用有雜訊的錄音測試，以及做成 LINE 機器人。

`tests/audio/` 裡的測試語音都是**合成語音**（用 edge-tts 產生，見 `tests/make_test_audio.py`），不是真人錄音。

## 5. 如何執行

```bash
pip install -r requirements.txt
cp .env.example .env        # Windows：copy .env.example .env，然後填入金鑰
python app.py               # 會開啟 http://127.0.0.1:7860
```

可以試試：「請問週末的營業時間？」、「我們四個人玩三小時多少錢？」、「我想訂下個星期六下午兩點的包廂，八個人，三小時」。

重現評測：先執行 `python tests/make_test_audio.py`，再執行 `python tests/run_eval.py`。

```text
├── app.py              # Gradio 介面：麥克風、語音回答、側邊面板
├── cafe_agent.py       # 資料庫、工具、RAG、Agent 迴圈
├── voice.py            # 語音辨識與語音合成
├── shop_info.csv  games.csv  shop_rules.txt   # 範例資料（虛構）
├── tests/              # 測試問題、合成測試語音、評測程式
├── requirements.txt  .env.example  .gitignore
└── images/             # README 用的截圖與架構圖
```

## 6. 使用的 AI 工具

- **Claude (Claude Code)** 與 **Gemini**：協助撰寫與除錯程式碼、系統提示詞，並協助草擬 README。工具測試與評測由我自己執行。
- App 內使用的模型：Furen-large、Embedding、Whisper large-v3-turbo（學校 iAI）、edge-tts 語音。

## 7. 參考資料與來源

- 期中專案（本 Agent 的基礎）：https://github.com/f115119114/Time-Gather-Board-Game-Cafe
- 課程講義 notebook：Whisper ASR、TTS，以及 Agent + RAG 客服單元（高雄科技大學 深度學習）。
- 期末專題指引：https://github.com/dr-chenglung/term-project-guide
- 套件：[Gradio](https://www.gradio.app)、[OpenAI Python SDK](https://github.com/openai/openai-python)、[edge-tts](https://github.com/rany2/edge-tts)、[OpenCC（Python 版）](https://github.com/yichen0831/opencc-python)、NumPy、python-dotenv。
- 資料：店家、桌遊、店規與包廂皆為本課程**虛構**的範例資料。
- 聲音：測試中的所有語音皆為合成語音（edge-tts）。若另有錄製真人聲音，請在此補上並註明已取得本人同意。

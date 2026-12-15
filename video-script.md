# Demo video: Time Gather Voice Agent (about 3 minutes)

The finished video is **`video/demo.mp4`** (2:55, 5.4 MB, English subtitles burned in). It was made automatically:
the real app was recorded in a browser, a synthetic customer voice talked into its microphone, the app answered
with its own voice, and a synthetic narrator explains. The title slide, the narration and the closing slide all say
that the voices are synthetic.

Order, as the term-project guide suggests: **the app in use first, then the method and the architecture.**

## What happens in the video

| Time | Part | On screen | Sound |
|---|---|---|---|
| 0:00 | Intro | title slide | narration: what it is, voices are synthetic |
| about 0:20 | Demo 1: a fee question | the app, customer asks (4 people, 3 hours) | customer voice, then the app's spoken answer, then narration about the right panel |
| about 0:55 | Demo 2: a mistake of the speech recognition | customer says "Catan", ASR writes "Caton"; the tool still finds the game | customer voice, app answer, narration |
| about 1:15 | Demo 3: book a room by talking | three spoken turns, then the bookings table | narration, then customer and app voices, then narration: saved in the database |
| about 2:35 | How it works | `images/architecture.png` | narration |
| about 2:55 | Results and the hardest part | results slide (13/13, 0.4 s, 3.1 s) | narration |
| about 3:15 | Closing | closing slide | narration |

While the agent thinks, the video is sped up and the subtitle says so. Every spoken answer of the app is played to the end.

## Narration (simple English)

1. *Intro.* Hello, this is Time Gather Voice Agent, a voice customer service for a board game cafe. The customer voice in this demo is synthetic, made with text-to-speech.
2. *Demo 1.* First, a price question. The right panel shows what was heard, the tool called, and the time of each step.
3. *Demo 2.* Now a hard case. Speech recognition wrote Caton, not Catan, but the game tool matches names by sound and spelling.
4. *Demo 3, before.* Next, a booking. The agent reads everything back, and books only after a yes.
5. *Demo 3, after.* The booking is saved in the database. This is new since my midterm project.
6. *Architecture.* Here is how it works. Speech recognition, a language model with eight tools, a SQLite database, RAG search over the shop rules, and speech synthesis.
7. *Results.* The hardest part is that speech makes input uncertain, so I added fuzzy matching and a read-back before every booking. In thirteen spoken tests, the right tool was chosen thirteen times.
8. *Closing.* It is not real-time yet. Thank you for watching.

The customer's lines (Chinese, English subtitles are in the video): 「我們四個人玩三個小時，總共多少錢？」, "Do you have Catan?", 「我想訂包廂，下個星期六下午兩點，八個人，玩三個小時。」, 「我的名字是王大明，電話 0912 345 678。」, 「對，沒問題，請幫我訂。」

## Files (in `video/`)

| File | Use |
|---|---|
| `demo.mp4` | the finished video (subtitles burned in) |
| `demo.srt` | all subtitles: narration (white), customer (yellow), agent (blue), notes (grey). Upload to YouTube if you want selectable captions |
| `narration.mp3`, `narration.srt` | the narration alone, in sync with `demo.mp4` |
| `customer/*.mp3` | the customer's lines (synthetic) |
| `slides/*.png` | title, results and closing slides |
| `make_narration.py` | makes `customer/*.mp3` |
| `make_slides.py` | makes the slides |
| `record_demo.py` | records the real app (needs the app running on port 7861) |
| `build_video.py` | builds `demo.mp4`, `demo.srt`, `narration.*` from the recording, the slides and the images |

To change the interface and make the video again: edit `app.py`, start the app with `CAFE_DB=cafe_demo.db` on port 7861,
run `python video/record_demo.py` (it also saves `images/screen1.png`, `screen2.png`, `screen3.png`), then
`python video/build_video.py`.

## Before you upload

- [ ] Watch the whole video once and check every voice can be heard.
- [ ] No API key or `.env` file is visible on screen (the app screen shows none).
- [ ] Upload to YouTube as *Unlisted*, then put the link at the top of `README.md` and `README.zh-TW.md`, and in the hand-in form.
- [ ] Open the link in a private window to check that it plays without logging in.
- [ ] The video is 2:55. To shorten it more, shorten the narration in `video/build_video.py` and rebuild (the app answers are always played in full).



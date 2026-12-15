Tool routing from speech: 13/13 correct (100%)
Average time: ASR 0.4s, agent 3.1s

| Case | Said | Heard (ASR) | Tools called | Result | ASR s | Agent s |
|---|---|---|---|---|---|---|
| hours | 請問週末的營業時間是幾點？ | 請問週末的營業時間是幾點? | get_shop_info | pass | 1.8 | 2.7 |
| parking | 你們附近有停車位嗎？ | 你們附近有停車位嗎? | get_shop_info | pass | 0.3 | 2.1 |
| pet | 我可以帶我的狗進去嗎？ | 我可以帶我的狗進去嗎? | search_shop_rules | pass | 0.3 | 3.7 |
| food | 可以帶臭豆腐進去吃嗎？ | 可以帶臭豆腐進去吃嗎? | search_shop_rules | pass | 0.2 | 3.8 |
| lost | 我把手機忘在店裡了，你們會幫我保留多久？ | 我把手機忘在店裡了,你們會幫我保留多久? | search_shop_rules | pass | 0.3 | 4.0 |
| catan | 店裡有卡坦島可以玩嗎？ | 店裡有卡坦島可以玩嗎? | check_game_status | pass | 0.0 | 2.2 |
| catan_en | Do you have Catan? | Do you have Katen? | check_game_status | pass | 0.2 | 2.2 |
| mixed | 我想玩 Power Grid，現在有嗎？ | 我想玩 Power Grid, 現在有嗎? | check_game_status | pass | 0.0 | 1.9 |
| fee | 我們四個人玩三個小時，總共多少錢？ | 我們四個人玩三個小時,總共多少錢? | calculate_play_fee | pass | 0.3 | 3.0 |
| fee_student | 我們五個學生玩兩個小時，費用是多少？ | 我們五個學生玩兩個小時,費用是多少? | calculate_play_fee | pass | 0.3 | 2.5 |
| avail | 下個星期六下午兩點，八個人要玩三個小時，有包廂嗎？ | 下個星期六下午2點,8個人要玩3個小時,有包廂嗎? | check_room_availability | pass | 0.4 | 6.7 |
| complaint | 我對服務人員的態度很不滿意，請找店長。 | 我對服務人員的態度很不滿意,請找店長。 | transfer_to_human | pass | 0.4 | 4.2 |
| offtopic | 明天高雄的天氣怎麼樣？ | 明天高雄的天氣怎麼樣? | - | pass | 0.3 | 1.4 |
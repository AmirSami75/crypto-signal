# Binance USD-M data acquisition manifest (2026-12 vintage)

Generated: 2026-12-27T13:42:59.119388+00:00 UTC

Script: `src/signal-ml/research_lab/experiments/fetch_binance_data.py`  
Source: `https://data.binance.vision` (monthly klines 5m, monthly fundingRate, daily metrics)  
Proxy: `http://127.0.0.1:10808`  
Output root: `src/signal-ml/data/incoming_2026-12`  
JSON manifest: `src/signal-ml/data/incoming_2026-12/fetch_manifest.json`  

Totals: **238 fetched**, 2 skipped (already valid), **68 failed**.

## Per-dataset summary

One row per symbol/kind. `sha256` columns are of the raw zip archive (first and last fetched period).

| kind | symbol | months requested | months fetched | files | rows | csv bytes | sha256 first zip | sha256 last zip | failures (HTTP/error) |
|---|---|---|---|---|---|---|---|---|---|
| funding | BTCUSDT | 2026-11 | 2026-11 | 1 | 90 | 3643 | 984610400ab023b5f275c6cb8fcc748270d56738524f70809111349d462fe6d2 | 984610400ab023b5f275c6cb8fcc748270d56738524f70809111349d462fe6d2 | none |
| funding | ETHUSDT | 2026-11 | 2026-11 | 1 | 90 | 3655 | 6ae184c75e02e5f3e58daa7d540d83a1dcbd56cc029d89070dc03830b2bc51bd | 6ae184c75e02e5f3e58daa7d540d83a1dcbd56cc029d89070dc03830b2bc51bd | none |
| klines | ADAUSDT | 2026-09..2026-12 (4) | 2026-09, 2026-10, 2026-11 | 3 | 26208 | 3640952 | 7f79b8b4d355378e3c13863177455c853d416b2c4fba33b988ebdd694f4646cb | 5ee91432a0ba39da207af97d5c63f2e2fbe9b2bc3fea5b81f5c9a27152070e2a | 2026-12:http_404 |
| klines | AKEUSDT | 2025-01..2026-11 (23) | 2025-09..2026-11 (15) | 15 | 123978 | 18550492 | e1a8afa165da83aa7f9f3477cefa16d2e8d5283261dacffc5a5f05d38d366321 | cd3a198f0bd239856aa625ef9b82bb5005e5b05810ed6d6240e48b732d5c28d5 | 2025-01:http_404; 2025-02:http_404; 2025-03:http_404; 2025-04:http_404; 2025-05:http_404; 2025-06:http_404; 2025-07:http_404; 2025-08:http_404 |
| klines | BLESSUSDT | 2025-01..2026-11 (23) | 2025-09..2026-11 (15) | 15 | 124878 | 18439778 | 40239c6a5161bff381a300225aca8933aba5eea4435f2320fadd42401b2c7f57 | 475bfa6572b677197458298c1cddeb0233c148ddae1f2836a4aeb8af92311c8c | 2025-01:http_404; 2025-02:http_404; 2025-03:http_404; 2025-04:http_404; 2025-05:http_404; 2025-06:http_404; 2025-07:http_404; 2025-08:http_404 |
| klines | BNBUSDT | 2026-09..2026-12 (4) | 2026-09, 2026-10, 2026-11 | 3 | 26208 | 3649603 | 411a9b7027b663898e1eaf9f25251e41578100b9023faf8016e5d7b0b71d9ade | 6d09aee21939e33392f04761b06bf699b78b04a215ea1e42f008760dfbc244bd | 2026-12:http_404 |
| klines | BRUSDT | 2025-01..2026-11 (23) | 2025-03..2026-11 (21) | 21 | 178407 | 25623019 | 8c072273038b87815d5472d1cf801c6daff07201bebb2b114d7b2d7d29ad1c8a | c1b1fe658f9b10641dcbe60d2a842266bd8b0b97ac7548b7e948ed3b9dab99a4 | 2025-01:http_404; 2025-02:http_404 |
| klines | BTCUSDT | 2026-09..2026-12 (4) | 2026-09, 2026-10, 2026-11 | 3 | 26208 | 3867067 | 3a2d163a2bd28ca614fa0840a92ecbcde0d9c4962b278dd619d5bf81a9918e26 | 31f7e716ad098363e4ee8a16a62925e5832cc97d9e856a59149b79d96fccfca8 | 2026-12:http_404 |
| klines | DOGEUSDT | 2026-09..2026-12 (4) | 2026-09, 2026-10, 2026-11 | 3 | 26208 | 3861377 | 11f5c2d2ba7a505db6b3dbd6d271616eae55086c2cf6396364cd30343eceb626 | 7f023cb9a09294077e7917b1722197e2b1b346f8c8e511002097ffc6af9329a7 | 2026-12:http_404 |
| klines | ETHUSDT | 2026-09..2026-12 (4) | 2026-09, 2026-10, 2026-11 | 3 | 26208 | 3829692 | 143312487ffcc01c174156343fbf05ea48cbfa4e4602937caafb3e0ad3dbca9a | 2802f233c1be3ccdb5535d72637dfb0bbe70d307d4f36d521829652ca07bed6d | 2026-12:http_404 |
| klines | HANAUSDT | 2025-01..2026-11 (23) | 2025-09..2026-11 (15) | 15 | 123990 | 17928687 | 8a12d88dd617bb49648e328b91326c8f08fce7bbe695d6dc12df5315f1e281b2 | 923f2e4b33a09005f6693e23db528d6b525123a2b715bb8278900905a5176914 | 2025-01:http_404; 2025-02:http_404; 2025-03:http_404; 2025-04:http_404; 2025-05:http_404; 2025-06:http_404; 2025-07:http_404; 2025-08:http_404 |
| klines | HUSDT | 2025-01..2026-11 (23) | 2025-06..2026-11 (18) | 18 | 150798 | 22304488 | 856515fe86e81083b20f93e05510437bb9c3d537d7547ca1a2f2b60cad5b82d8 | ecc91671fedd745729b7d551221d2df481f19a866890a3b2ad6ef95e145b05c8 | 2025-01:http_404; 2025-02:http_404; 2025-03:http_404; 2025-04:http_404; 2025-05:http_404 |
| klines | ICNTUSDT | 2025-01..2026-11 (23) | 2025-07..2026-11 (17) | 17 | 148452 | 21263306 | f5357afa8248da18a0bec1989953a70f3bfbb1fd08af40717d83bbd7519a4aa1 | 81f8c1637cb432d1d0511209238b30ae0bebdeddb398b0189818dfa3b8deee9a | 2025-01:http_404; 2025-02:http_404; 2025-03:http_404; 2025-04:http_404; 2025-05:http_404; 2025-06:http_404 |
| klines | IDOLUSDT | 2025-01..2026-11 (23) | 2025-07..2026-11 (17) | 17 | 148209 | 21381074 | 451f92fb7a2a4ed67cc0e16876276e65f8877c87e29eb1a5732e8bd9f9fd7648 | 0d6badc2ac583ae31694970cf015f98b813fef988155d213861d1495694a938d | 2025-01:http_404; 2025-02:http_404; 2025-03:http_404; 2025-04:http_404; 2025-05:http_404; 2025-06:http_404 |
| klines | INITUSDT | 2025-01..2026-11 (23) | 2025-04..2026-11 (20) | 20 | 170994 | 24767158 | 59271e68ff4c6f186c6e1208c7f8086c8cce64ccd4d27155d06eadbff6950a2a | 4ae05ecf1a3d954b80a41f85fdd9390009fc1bfb4ebde267ff9baaf7d18e6483 | 2025-01:http_404; 2025-02:http_404; 2025-03:http_404 |
| klines | SKYAIUSDT | 2025-01..2026-11 (23) | 2025-05..2026-11 (19) | 19 | 163179 | 23747825 | 7b085d6ad00a35a26e7de60b2ef602966f9ddef0e58ce9ab58013b978dc31343 | 2d32bdd7cabbd20391db3edd798157eb8dcce2873fd31e16fb297ea220b998a5 | 2025-01:http_404; 2025-02:http_404; 2025-03:http_404; 2025-04:http_404 |
| klines | SOLUSDT | 2026-09..2026-12 (4) | 2026-09, 2026-10, 2026-11 | 3 | 26208 | 3889857 | 9b71841a30ba4e98cab7c3591240dcfccba0efde6889785b586f9af1e84079fe | 492a341c9cd1cf3e0c7c0f08189d0208d9e83adbce4f0bcff8dad6951cb70511 | 2026-12:http_404 |
| klines | SQDUSDT | 2025-01..2026-11 (23) | 2025-06..2026-11 (18) | 18 | 154791 | 22248593 | 30a1923e7504e37e05b8084be1b55c890e1a5c96e2257e889eeffdf8309377e6 | 044393e022ca7686d4887d49ae45ba5e411f327c78db10986153242bf15f4a08 | 2025-01:http_404; 2025-02:http_404; 2025-03:http_404; 2025-04:http_404; 2025-05:http_404 |
| klines | TAGUSDT | 2025-01..2026-11 (23) | 2025-07..2026-11 (17) | 17 | 142137 | 20929532 | 94e70d5cf7609a2b0ebbed21be3940c42cf3e889eb469121cc919fccec6d6f6d | 604de9a276b49f386d47bb8826ed3f61897ff4fc17a0dcfb4d7bff0b108be316 | 2025-01:http_404; 2025-02:http_404; 2025-03:http_404; 2025-04:http_404; 2025-05:http_404; 2025-06:http_404 |
| klines | XMRUSDT | 2025-01..2026-11 (23) | 2025-01..2026-11 (23) | 23 | 201312 | 26866297 | fd6c8212c7712a904e12d940699450173d80ecd2d1707789c7a7a0a5295edcd6 | 2aaa7b99c81010ca307f7b90298967217bf6a6716f9f05784b1265f997d8c0c9 | none |
| klines | XRPUSDT | 2026-09..2026-12 (4) | 2026-09, 2026-10, 2026-11 | 3 | 26208 | 3683214 | 0feab324d90dc5a88c58e2e3c443101b517849d6fcfcc11e341da9ca84a71ec9 | 54ef1b34a6278d05bfcd3523ff524da148176a3cab5b856d74bdf73867cd6e08 | 2026-12:http_404 |
| metrics | BTCUSDT | 2026-12-25, 2026-12-26 | 2026-12-25, 2026-12-26 | 2 | 576 | 71782 | f218a07aa52994bfb5de0b20eb61f2812ce6bed65dcdd8eb37b67a9ebbca5c3e | 6f47037ff896abcfd592880c85a0c2dd0b79c77c586f208a2391f9578883093e | none |

## Per-file detail (all records)

| kind | symbol | period | status | http | rows | csv bytes | zip bytes | sha256 zip | error |
|---|---|---|---|---|---|---|---|---|---|
| funding | BTCUSDT | 2026-11 | fetched | 200 | 90 | 3643 | 897 | 984610400ab023b5f275c6cb8fcc748270d56738524f70809111349d462fe6d2 | - |
| funding | ETHUSDT | 2026-11 | fetched | 200 | 90 | 3655 | 940 | 6ae184c75e02e5f3e58daa7d540d83a1dcbd56cc029d89070dc03830b2bc51bd | - |
| klines | ADAUSDT | 2026-09 | fetched | 200 | 8640 | 1205054 | 328755 | 7f79b8b4d355378e3c13863177455c853d416b2c4fba33b988ebdd694f4646cb | - |
| klines | ADAUSDT | 2026-10 | fetched | 200 | 8928 | 1239382 | 334675 | b43937a4036695a034fd69e3315099d45759d42181205a527e73200dbeb6dcc4 | - |
| klines | ADAUSDT | 2026-11 | fetched | 200 | 8640 | 1196516 | 318115 | 5ee91432a0ba39da207af97d5c63f2e2fbe9b2bc3fea5b81f5c9a27152070e2a | - |
| klines | ADAUSDT | 2026-12 | failed | 404 | - | - | - | - | http_404 |
| klines | AKEUSDT | 2025-01 | failed | 404 | - | - | - | - | http_404 |
| klines | AKEUSDT | 2025-02 | failed | 404 | - | - | - | - | http_404 |
| klines | AKEUSDT | 2025-03 | failed | 404 | - | - | - | - | http_404 |
| klines | AKEUSDT | 2025-04 | failed | 404 | - | - | - | - | http_404 |
| klines | AKEUSDT | 2025-05 | failed | 404 | - | - | - | - | http_404 |
| klines | AKEUSDT | 2025-06 | failed | 404 | - | - | - | - | http_404 |
| klines | AKEUSDT | 2025-07 | failed | 404 | - | - | - | - | http_404 |
| klines | AKEUSDT | 2025-08 | failed | 404 | - | - | - | - | http_404 |
| klines | AKEUSDT | 2025-09 | fetched | 200 | 1290 | 200646 | 62532 | e1a8afa165da83aa7f9f3477cefa16d2e8d5283261dacffc5a5f05d38d366321 | - |
| klines | AKEUSDT | 2025-10 | fetched | 200 | 8928 | 1345853 | 395164 | bf3ec5203a440d63396babd3c0ec765a255a551ddc8d3eb323fa2950182859e6 | - |
| klines | AKEUSDT | 2025-11 | fetched | 200 | 8640 | 1285904 | 365143 | f3368384dc6a54ed1f9ccba173babb9f18f2cfbd8eacfcab3846b49b7753abf0 | - |
| klines | AKEUSDT | 2025-12 | fetched | 200 | 8928 | 1313330 | 359994 | 298b7c7bd72ae7052119118a518476fc53b73cd87200059223dc4c08bef5d5a5 | - |
| klines | AKEUSDT | 2026-01 | fetched | 200 | 8928 | 1302780 | 354576 | d179f03c256ada112c7f2750a2e8aa4ab42b11dee92fc74fc5e9c52cf6a1c639 | - |
| klines | AKEUSDT | 2026-02 | fetched | 200 | 8064 | 1186873 | 324642 | 836c4d2d7ca6198c90d0ea9c9936b3ee50a95d1f56d699ecd4444ded16a139c9 | - |
| klines | AKEUSDT | 2026-03 | fetched | 200 | 8928 | 1311202 | 352013 | e29ee640c955e883a2d4623eaf5187488c4e16f977d48782bae423e59527c6c5 | - |
| klines | AKEUSDT | 2026-04 | fetched | 200 | 8640 | 1289750 | 364999 | f062cdc14aca7a91bc268187c8110560fc1d18539df203122f231511b71baf31 | - |
| klines | AKEUSDT | 2026-05 | fetched | 200 | 8928 | 1311045 | 356473 | 84deacb7cfebf53c475ed3b104aeede2515136210d9151aa0772eee0d51984af | - |
| klines | AKEUSDT | 2026-06 | fetched | 200 | 8640 | 1265330 | 343866 | 9953f5168f2853d7a3b8a08612637b186ad5560914fb807a3ff9a191f8ac4369 | - |
| klines | AKEUSDT | 2026-07 | fetched | 200 | 8928 | 1369182 | 402449 | 0144a4ae2fbd8b8d51ec48a3eaa34ac0be7a0073b1fa154ef667ae104b9b7c92 | - |
| klines | AKEUSDT | 2026-08 | fetched | 200 | 8928 | 1365158 | 407948 | c26a428e27fba7d44193fa356db6754b6ede231b6cd37201ec90013b0b4a08d2 | - |
| klines | AKEUSDT | 2026-09 | fetched | 200 | 8640 | 1321962 | 397395 | 30d6ed2792b8aa352de5288fb35ac748b4dd04bad65d57994b22cde4f4df8d10 | - |
| klines | AKEUSDT | 2026-10 | fetched | 200 | 8928 | 1345332 | 396085 | 18089c01094a1f36431cb9a7c2cc3131b54cc3a3460b5e16149d7e9b87d5f47e | - |
| klines | AKEUSDT | 2026-11 | fetched | 200 | 8640 | 1336145 | 390802 | cd3a198f0bd239856aa625ef9b82bb5005e5b05810ed6d6240e48b732d5c28d5 | - |
| klines | BLESSUSDT | 2025-01 | failed | 404 | - | - | - | - | http_404 |
| klines | BLESSUSDT | 2025-02 | failed | 404 | - | - | - | - | http_404 |
| klines | BLESSUSDT | 2025-03 | failed | 404 | - | - | - | - | http_404 |
| klines | BLESSUSDT | 2025-04 | failed | 404 | - | - | - | - | http_404 |
| klines | BLESSUSDT | 2025-05 | failed | 404 | - | - | - | - | http_404 |
| klines | BLESSUSDT | 2025-06 | failed | 404 | - | - | - | - | http_404 |
| klines | BLESSUSDT | 2025-07 | failed | 404 | - | - | - | - | http_404 |
| klines | BLESSUSDT | 2025-08 | failed | 404 | - | - | - | - | http_404 |
| klines | BLESSUSDT | 2025-09 | fetched | 200 | 2190 | 337643 | 104168 | 40239c6a5161bff381a300225aca8933aba5eea4435f2320fadd42401b2c7f57 | - |
| klines | BLESSUSDT | 2025-10 | fetched | 200 | 8928 | 1358069 | 395944 | 2d3001cf6bfd69194c45dcc4e193079ba65d57119003717a0c75dcfcfefcf912 | - |
| klines | BLESSUSDT | 2025-11 | fetched | 200 | 8640 | 1283444 | 346892 | 39ca45128dc1008e2e70a4329b2b46173a61552faaea8568fdbfdbeb452e9753 | - |
| klines | BLESSUSDT | 2025-12 | fetched | 200 | 8928 | 1302519 | 332662 | d709b4bbf4dc1e4151e2ae46dd0359a5ba7aef6f86112f641e0c9597df347f67 | - |
| klines | BLESSUSDT | 2026-01 | fetched | 200 | 8928 | 1290195 | 319100 | 4cf218d527a7493df9763471baec034cd838385d0343c0f9c06c9f1ee74ca08f | - |
| klines | BLESSUSDT | 2026-02 | fetched | 200 | 8064 | 1166963 | 304201 | c4ffbd78015766a8e60247aea8ee987d005e2288d21753f1eacc93594d93ab7a | - |
| klines | BLESSUSDT | 2026-03 | fetched | 200 | 8928 | 1297155 | 351112 | 596b2634a35f4a2dd34ecea92e7c51c7480cd22900513fca86895583954500a8 | - |
| klines | BLESSUSDT | 2026-04 | fetched | 200 | 8640 | 1281331 | 361144 | 1c5965c7cdc6d6f6cf6ef848a7f826f214d9fe33022b8ee12e5d9ccb772826ef | - |
| klines | BLESSUSDT | 2026-05 | fetched | 200 | 8928 | 1309489 | 357149 | 6365250ee3b54989a2a2c2748e0ff3bdb723e0962ec4207b320be903496b78fe | - |
| klines | BLESSUSDT | 2026-06 | fetched | 200 | 8640 | 1286192 | 364567 | 517eb025086e20544469db7d34b3e55c68fd8dd2fbac2370ebb1cebed4bd9771 | - |
| klines | BLESSUSDT | 2026-07 | fetched | 200 | 8928 | 1307359 | 362412 | 01e01dc9a9ca1485020ed723ab4f153d859d193dd4ba04c869608b4561b224f5 | - |
| klines | BLESSUSDT | 2026-08 | fetched | 200 | 8928 | 1351418 | 394945 | 7c5391b011ab078459832525a520cd7c43658e0a0af65b6e20ee34c9f81eeb22 | - |
| klines | BLESSUSDT | 2026-09 | fetched | 200 | 8640 | 1266649 | 350320 | 88735b3639b3d2ec53f6185d6634e23f91a43edbc0bca213dafac2ae9b2bdfc4 | - |
| klines | BLESSUSDT | 2026-10 | fetched | 200 | 8928 | 1301932 | 356035 | d142d63e852139f04e035becf637c23074bd5edf55d2ac0f03750587c9680e75 | - |
| klines | BLESSUSDT | 2026-11 | fetched | 200 | 8640 | 1299420 | 375026 | 475bfa6572b677197458298c1cddeb0233c148ddae1f2836a4aeb8af92311c8c | - |
| klines | BNBUSDT | 2026-09 | fetched | 200 | 8640 | 1205786 | 351571 | 411a9b7027b663898e1eaf9f25251e41578100b9023faf8016e5d7b0b71d9ade | - |
| klines | BNBUSDT | 2026-10 | fetched | 200 | 8928 | 1241455 | 358515 | 4a546fb43657e0e3e80918c7e18f268b24f17f86afc2639552c49a6a5f79c8fc | - |
| klines | BNBUSDT | 2026-11 | fetched | 200 | 8640 | 1202362 | 348816 | 6d09aee21939e33392f04761b06bf699b78b04a215ea1e42f008760dfbc244bd | - |
| klines | BNBUSDT | 2026-12 | failed | 404 | - | - | - | - | http_404 |
| klines | BRUSDT | 2025-01 | failed | 404 | - | - | - | - | http_404 |
| klines | BRUSDT | 2025-02 | failed | 404 | - | - | - | - | http_404 |
| klines | BRUSDT | 2025-03 | fetched | 200 | 3015 | 445782 | 115572 | 8c072273038b87815d5472d1cf801c6daff07201bebb2b114d7b2d7d29ad1c8a | - |
| klines | BRUSDT | 2025-04 | fetched | 200 | 8640 | 1266849 | 326094 | 58517a43e987f7ac3481b5f636db8a15f8f70af724b958ba2277d66b7549fb49 | - |
| klines | BRUSDT | 2025-05 | fetched | 200 | 8928 | 1296524 | 344751 | 142debf91ff44bbbe3046c97ed86ed702fd9e3116f2258e032917bf0c19b759a | - |
| klines | BRUSDT | 2025-06 | fetched | 200 | 8640 | 1241394 | 308394 | 8018e2fd18e95b1911729edcf9d4877559b7e66924682797c9fe2f97b92ab022 | - |
| klines | BRUSDT | 2025-07 | fetched | 200 | 8928 | 1287082 | 308631 | 36bf2e35270020cd08968cded62454cd5310d403ae7a106e24a31bd78b876e56 | - |
| klines | BRUSDT | 2025-08 | fetched | 200 | 8928 | 1283392 | 306990 | 533cf0bdd86a2d6c6d055d568e545fc926d6a16da5fd5502bbdd54813e8e0864 | - |
| klines | BRUSDT | 2025-09 | fetched | 200 | 8640 | 1233995 | 321226 | c457ce3d0204bbc070f5150ae59aaae234576a2418aa2a4c492872c510dbf173 | - |
| klines | BRUSDT | 2025-10 | fetched | 200 | 8928 | 1266097 | 325877 | 6bff269ffb75937f4695ec5cd3f6c4c2643b5419dcac44786b9dbc6381b408a4 | - |
| klines | BRUSDT | 2025-11 | fetched | 200 | 8640 | 1217395 | 309915 | f597ee0d598d770b3be440f4dae06a0f0b947eca92746b5fd6d8b9aa4ee65ecb | - |
| klines | BRUSDT | 2025-12 | fetched | 200 | 8928 | 1259673 | 319482 | f702f99f32c1e0b45c00c8b7f8def69acdb5d420fda3df383bae665065d48a1c | - |
| klines | BRUSDT | 2026-01 | fetched | 200 | 8928 | 1251056 | 311616 | 312d9d8202f045177c0d131c5cdcc4a576e3be422d6abfd83b1e579561382dd0 | - |
| klines | BRUSDT | 2026-02 | fetched | 200 | 8064 | 1123609 | 279073 | 089825cb155cbe8b9f952435db76f3b5f9af3cc8e39d58b880d3c956eab892ac | - |
| klines | BRUSDT | 2026-03 | fetched | 200 | 8928 | 1281618 | 339334 | 03cb1fdf39c1799c4c5ec201827fe32d7161c58e7099cfe5a46aec62cf2f34f6 | - |
| klines | BRUSDT | 2026-04 | fetched | 200 | 8640 | 1264957 | 350970 | 1c2c1911df35498fa44f212c8e45b099e6f003cf9b1c4050cc6070ef320d47aa | - |
| klines | BRUSDT | 2026-05 | fetched | 200 | 8928 | 1283009 | 343987 | 4feef7dfaf0519cfeded24c947295943331a9169a4c77aaf1fe53b0589d9977a | - |
| klines | BRUSDT | 2026-06 | fetched | 200 | 8640 | 1241198 | 334708 | caa7faa0f0b4e4ae5f5a0524ce2a60b388d804584048594c54385da2e4fa9c25 | - |
| klines | BRUSDT | 2026-07 | fetched | 200 | 8928 | 1256815 | 325611 | 65d8c39ef50d97526ff72ffb12e8301ca8a34844b6fa2f226cec3840f6ec60ca | - |
| klines | BRUSDT | 2026-08 | fetched | 200 | 8928 | 1284738 | 348365 | f32f1ec639160a0a8a35c6cc9279b63acf7a2ace2c81fffeb17a7ece590bdd2b | - |
| klines | BRUSDT | 2026-09 | fetched | 200 | 8640 | 1278248 | 369404 | 73623c8ea6bef9b5b5d49a352b411a1f71b331673e9e261f771ad63f4c0c9ff3 | - |
| klines | BRUSDT | 2026-10 | fetched | 200 | 8928 | 1320173 | 374290 | 75546fc5c3e1856897d14e4dd24c93a337eb7addfb4ea897a41e3633cf8a235c | - |
| klines | BRUSDT | 2026-11 | fetched | 200 | 8640 | 1239415 | 314291 | c1b1fe658f9b10641dcbe60d2a842266bd8b0b97ac7548b7e948ed3b9dab99a4 | - |
| klines | BTCUSDT | 2026-09 | skipped_existing | 200 | 8640 | 1274080 | 389713 | 3a2d163a2bd28ca614fa0840a92ecbcde0d9c4962b278dd619d5bf81a9918e26 | - |
| klines | BTCUSDT | 2026-10 | fetched | 200 | 8928 | 1314153 | 400552 | 31dcc9c67516101f495ef9e290d271dd87b592d323dcb9aba50a5535c50d1d8d | - |
| klines | BTCUSDT | 2026-11 | skipped_existing | 200 | 8640 | 1278834 | 394401 | 31f7e716ad098363e4ee8a16a62925e5832cc97d9e856a59149b79d96fccfca8 | - |
| klines | BTCUSDT | 2026-12 | failed | 404 | - | - | - | - | http_404 |
| klines | DOGEUSDT | 2026-09 | fetched | 200 | 8640 | 1279240 | 367545 | 11f5c2d2ba7a505db6b3dbd6d271616eae55086c2cf6396364cd30343eceb626 | - |
| klines | DOGEUSDT | 2026-10 | fetched | 200 | 8928 | 1312762 | 371118 | 5c7e6f3d0b4342d9249640397dbc161130e13a3f4a47b3a303f4cdbc4ae38f8f | - |
| klines | DOGEUSDT | 2026-11 | fetched | 200 | 8640 | 1269375 | 357418 | 7f023cb9a09294077e7917b1722197e2b1b346f8c8e511002097ffc6af9329a7 | - |
| klines | DOGEUSDT | 2026-12 | failed | 404 | - | - | - | - | http_404 |
| klines | ETHUSDT | 2026-09 | fetched | 200 | 8640 | 1263788 | 400722 | 143312487ffcc01c174156343fbf05ea48cbfa4e4602937caafb3e0ad3dbca9a | - |
| klines | ETHUSDT | 2026-10 | fetched | 200 | 8928 | 1301554 | 410425 | 10d747c6a14da77843520e78bbce65f9c2b685f6512cb8cea7fb2de5d3cc3908 | - |
| klines | ETHUSDT | 2026-11 | fetched | 200 | 8640 | 1264350 | 400948 | 2802f233c1be3ccdb5535d72637dfb0bbe70d307d4f36d521829652ca07bed6d | - |
| klines | ETHUSDT | 2026-12 | failed | 404 | - | - | - | - | http_404 |
| klines | HANAUSDT | 2025-01 | failed | 404 | - | - | - | - | http_404 |
| klines | HANAUSDT | 2025-02 | failed | 404 | - | - | - | - | http_404 |
| klines | HANAUSDT | 2025-03 | failed | 404 | - | - | - | - | http_404 |
| klines | HANAUSDT | 2025-04 | failed | 404 | - | - | - | - | http_404 |
| klines | HANAUSDT | 2025-05 | failed | 404 | - | - | - | - | http_404 |
| klines | HANAUSDT | 2025-06 | failed | 404 | - | - | - | - | http_404 |
| klines | HANAUSDT | 2025-07 | failed | 404 | - | - | - | - | http_404 |
| klines | HANAUSDT | 2025-08 | failed | 404 | - | - | - | - | http_404 |
| klines | HANAUSDT | 2025-09 | fetched | 200 | 1302 | 198324 | 57542 | 8a12d88dd617bb49648e328b91326c8f08fce7bbe695d6dc12df5315f1e281b2 | - |
| klines | HANAUSDT | 2025-10 | fetched | 200 | 8928 | 1343217 | 378490 | d864168d46930d271cafe4898899340e71363ed39acbe3f0f382587436de215a | - |
| klines | HANAUSDT | 2025-11 | fetched | 200 | 8640 | 1266598 | 332637 | 18d7ff11be504dd1a11b729a5567214d94110fe03f9899b850b73e5eda783ec6 | - |
| klines | HANAUSDT | 2025-12 | fetched | 200 | 8928 | 1300761 | 329877 | ce8acc33952eddd5049c5a3edbc1c93ef3475e60387c22b65697f50afa9e7836 | - |
| klines | HANAUSDT | 2026-01 | fetched | 200 | 8928 | 1310706 | 340024 | 3e743a3d323198a86f945396c40d198c84619204e84bc4e96d62ea95fdb1ce1d | - |
| klines | HANAUSDT | 2026-02 | fetched | 200 | 8064 | 1169001 | 305899 | 5927051aa45114c867f6e02c40c09b9f8b7bda607c71c05771d88decfcc948df | - |
| klines | HANAUSDT | 2026-03 | fetched | 200 | 8928 | 1280460 | 328186 | 5f7506f1109d0e7e310f4ea04982c39ea2cdcf00a2448d18b374702dbe68ec4a | - |
| klines | HANAUSDT | 2026-04 | fetched | 200 | 8640 | 1221834 | 305515 | 65bbe28868ccc43b9e178bf54389097659ccfcadeffd2eae90e5a0ad07797a70 | - |
| klines | HANAUSDT | 2026-05 | fetched | 200 | 8928 | 1276962 | 322938 | e737ebc7a986d354a1edd74fc29fa88700cc445f0aa884fcb8724cf8cf7db8db | - |
| klines | HANAUSDT | 2026-06 | fetched | 200 | 8640 | 1226041 | 304630 | ab2b287eed0874839b88dfe6bc1e4812fc14d8faa5fa4b80050ac74b05146f6f | - |
| klines | HANAUSDT | 2026-07 | fetched | 200 | 8928 | 1274075 | 320181 | a2d37ad2468d127ca3ed3e3b87ce0b7e7ae53494cfccec56b2dbac5c8642fe73 | - |
| klines | HANAUSDT | 2026-08 | fetched | 200 | 8928 | 1280685 | 322524 | 6f2ce901dbb2a58e17e1a4c5ad8415c42aee8bac9366f4609cab2c21d8984966 | - |
| klines | HANAUSDT | 2026-09 | fetched | 200 | 8640 | 1237534 | 304865 | a2cf41b8dc1708ed97019d27f439b59a7423d24496a13280c66ef5488fa58d8c | - |
| klines | HANAUSDT | 2026-10 | fetched | 200 | 8928 | 1285288 | 317100 | a2086723dab62b9cda33f44dd160357364b64a16185d9f34f6f8d78cf5c6ce10 | - |
| klines | HANAUSDT | 2026-11 | fetched | 200 | 8640 | 1257201 | 319778 | 923f2e4b33a09005f6693e23db528d6b525123a2b715bb8278900905a5176914 | - |
| klines | HUSDT | 2025-01 | failed | 404 | - | - | - | - | http_404 |
| klines | HUSDT | 2025-02 | failed | 404 | - | - | - | - | http_404 |
| klines | HUSDT | 2025-03 | failed | 404 | - | - | - | - | http_404 |
| klines | HUSDT | 2025-04 | failed | 404 | - | - | - | - | http_404 |
| klines | HUSDT | 2025-05 | failed | 404 | - | - | - | - | http_404 |
| klines | HUSDT | 2025-06 | fetched | 200 | 1614 | 249275 | 72461 | 856515fe86e81083b20f93e05510437bb9c3d537d7547ca1a2f2b60cad5b82d8 | - |
| klines | HUSDT | 2025-07 | fetched | 200 | 8928 | 1355447 | 382906 | 24b7a9554801076cddd06c5089f1f020dc99312278a975faeb992aca08fe8341 | - |
| klines | HUSDT | 2025-08 | fetched | 200 | 8928 | 1313697 | 347391 | c79f4de1652d00581f806095139e94d16b30f0c0fcbd40ed06b86bd684e62856 | - |
| klines | HUSDT | 2025-09 | fetched | 200 | 8640 | 1289133 | 356038 | 4b5eca43d535dca5f5039570f60e46d0995c6cb6c1fd44ae68aa5a528263fc5c | - |
| klines | HUSDT | 2025-10 | fetched | 200 | 8928 | 1339209 | 380886 | dc9b8203fb3067ccf5b795d9c6b0bf1a6e8e6fd0d291a198b8f78cc57361651e | - |
| klines | HUSDT | 2025-11 | fetched | 200 | 8640 | 1284072 | 363192 | 00cb9c86f0d5f88e0b670140fc9f91ff9b3a2ebd88f797e5f82625fd3eafe12e | - |
| klines | HUSDT | 2025-12 | fetched | 200 | 8928 | 1340424 | 379579 | 554d3d24b4785ee9673e465485261eca5acddf11e50d6c211876904708b5438e | - |
| klines | HUSDT | 2026-01 | fetched | 200 | 8928 | 1312880 | 363022 | acc7b64c1cf4583b09f122ca2a5119f3eb652fe96b5aa9177f5db076ca17ed0c | - |
| klines | HUSDT | 2026-02 | fetched | 200 | 8064 | 1196404 | 336379 | 313b92253c44d73533d786d1ffcb557583e1dbc9d9965d19d5c29b6553327b99 | - |
| klines | HUSDT | 2026-03 | fetched | 200 | 8928 | 1311472 | 358215 | 03c7a6c787d259ad2f909be8b2e92d79ff52f0560370fe1de48f368867712d12 | - |
| klines | HUSDT | 2026-04 | fetched | 200 | 8640 | 1274233 | 352170 | 4cb8e8c3eaf13b158be3911c39352d059ea9a9cd64ccd588cc14e787f8decd43 | - |
| klines | HUSDT | 2026-05 | fetched | 200 | 8928 | 1322287 | 373421 | 1e53a13a26c62a1ed22c44d5e65045bed57c4d7be8cb69ac9816d8881ca65c20 | - |
| klines | HUSDT | 2026-06 | fetched | 200 | 8640 | 1309412 | 385824 | e13a9cc11d1be21b4da880fc6757f8342a40223c6800b9699b07204d612bbaac | - |
| klines | HUSDT | 2026-07 | fetched | 200 | 8928 | 1302174 | 347715 | ab64b29e82eb9a4f833c4e28b5febca2a6f4ad9f8f96f35caca963b784720a0c | - |
| klines | HUSDT | 2026-08 | fetched | 200 | 8928 | 1305309 | 354894 | c47b264e38c97376ca796355af2e4da130f47d2a6a4f6898b5de932557f2f743 | - |
| klines | HUSDT | 2026-09 | fetched | 200 | 8640 | 1253881 | 335375 | 9cce6d04bd56da295473552f410fbf9a427d30be11e07d1098e664e8558cac45 | - |
| klines | HUSDT | 2026-10 | fetched | 200 | 8928 | 1282002 | 331391 | 0ec9a1e740e502cb11c4fa521572b6b6c7098c5d97c1f42083e19c8e64ec93c3 | - |
| klines | HUSDT | 2026-11 | fetched | 200 | 8640 | 1263177 | 330311 | ecc91671fedd745729b7d551221d2df481f19a866890a3b2ad6ef95e145b05c8 | - |
| klines | ICNTUSDT | 2025-01 | failed | 404 | - | - | - | - | http_404 |
| klines | ICNTUSDT | 2025-02 | failed | 404 | - | - | - | - | http_404 |
| klines | ICNTUSDT | 2025-03 | failed | 404 | - | - | - | - | http_404 |
| klines | ICNTUSDT | 2025-04 | failed | 404 | - | - | - | - | http_404 |
| klines | ICNTUSDT | 2025-05 | failed | 404 | - | - | - | - | http_404 |
| klines | ICNTUSDT | 2025-06 | failed | 404 | - | - | - | - | http_404 |
| klines | ICNTUSDT | 2025-07 | fetched | 200 | 8196 | 1203129 | 311850 | f5357afa8248da18a0bec1989953a70f3bfbb1fd08af40717d83bbd7519a4aa1 | - |
| klines | ICNTUSDT | 2025-08 | fetched | 200 | 8928 | 1288761 | 322184 | d906b364d1c6d9ceb15e7a4b3e5db3031368f8b46a34b3c863297a18f87b2499 | - |
| klines | ICNTUSDT | 2025-09 | fetched | 200 | 8640 | 1223136 | 293127 | 97597a4f24dfd4f2fab856ad59772a71d319488a831be296ee619be331ed21f3 | - |
| klines | ICNTUSDT | 2025-10 | fetched | 200 | 8928 | 1276616 | 314099 | 741d95fb4aeba045a9f7f0f902f83e674065328ed0fbb962af71f9177c786518 | - |
| klines | ICNTUSDT | 2025-11 | fetched | 200 | 8640 | 1243514 | 314359 | 00219988214bc8bebf2aef91b9c657270c2659d84b1ed1d221d6a302224b09a9 | - |
| klines | ICNTUSDT | 2025-12 | fetched | 200 | 8928 | 1308116 | 342710 | 4d5ef65d5c2513da50ded810136e7ff89321f04bbdc763f0c5bebc9515c1272c | - |
| klines | ICNTUSDT | 2026-01 | fetched | 200 | 8928 | 1295792 | 333601 | 33d0e09287d1becbfe5e48c735453c568c3e41be66062fa925c0cb77accf312a | - |
| klines | ICNTUSDT | 2026-02 | fetched | 200 | 8064 | 1143515 | 280173 | 9e2eed0abcc9984e7bb10464c84ed675d4f7e9714bce8a68259b222ddbe36b77 | - |
| klines | ICNTUSDT | 2026-03 | fetched | 200 | 8928 | 1271272 | 314895 | 745dd5526f0026042dd6c2746f2499711ac00e21154e3ce6afdfc88ce7fa463f | - |
| klines | ICNTUSDT | 2026-04 | fetched | 200 | 8640 | 1222769 | 298780 | aed9593d871a8874c0ef9b55715e1c283c9aec5eb4315b8ec4e3b2898dee24e9 | - |
| klines | ICNTUSDT | 2026-05 | fetched | 200 | 8928 | 1256971 | 300921 | 2e5bbe8d1e0d4c4e61f79ff99401b43002308891347240dea1ef399fea8f5d25 | - |
| klines | ICNTUSDT | 2026-06 | fetched | 200 | 8640 | 1225493 | 295603 | 3e3b5f82362e4a0879521180bb637b83fac281aab251c706cd55c7f1095eab30 | - |
| klines | ICNTUSDT | 2026-07 | fetched | 200 | 8928 | 1257565 | 292476 | 237bc83a788d3fdc5ead025d8f2dbab0af2b68c55cb0021f81c1e698c34fcb43 | - |
| klines | ICNTUSDT | 2026-08 | fetched | 200 | 8928 | 1269707 | 297437 | 8d656a79dcd93ff3609834c044f164107491daf395acd6f5720132bb42d88216 | - |
| klines | ICNTUSDT | 2026-09 | fetched | 200 | 8640 | 1217731 | 276081 | 4567c61ec664aeb0e2999b946f278639532e545de7d2b922031bb24c9eada66b | - |
| klines | ICNTUSDT | 2026-10 | fetched | 200 | 8928 | 1289201 | 315165 | 696ff82353a87dc5f7780f538705a1b7fb9f80c9641a008d90f4f2d8f6e1efc4 | - |
| klines | ICNTUSDT | 2026-11 | fetched | 200 | 8640 | 1270018 | 331904 | 81f8c1637cb432d1d0511209238b30ae0bebdeddb398b0189818dfa3b8deee9a | - |
| klines | IDOLUSDT | 2025-01 | failed | 404 | - | - | - | - | http_404 |
| klines | IDOLUSDT | 2025-02 | failed | 404 | - | - | - | - | http_404 |
| klines | IDOLUSDT | 2025-03 | failed | 404 | - | - | - | - | http_404 |
| klines | IDOLUSDT | 2025-04 | failed | 404 | - | - | - | - | http_404 |
| klines | IDOLUSDT | 2025-05 | failed | 404 | - | - | - | - | http_404 |
| klines | IDOLUSDT | 2025-06 | failed | 404 | - | - | - | - | http_404 |
| klines | IDOLUSDT | 2025-07 | fetched | 200 | 7953 | 1177275 | 309301 | 451f92fb7a2a4ed67cc0e16876276e65f8877c87e29eb1a5732e8bd9f9fd7648 | - |
| klines | IDOLUSDT | 2025-08 | fetched | 200 | 8928 | 1299852 | 328424 | f2588823f4e8f2899ec0f3443834ac3ba898b0084846b54da6ab220ef386ced2 | - |
| klines | IDOLUSDT | 2025-09 | fetched | 200 | 8640 | 1276798 | 341680 | 4d1472f928b863c6f55ebae4f84e7549e593aacc8431f17b3f5f1645fa61e735 | - |
| klines | IDOLUSDT | 2025-10 | fetched | 200 | 8928 | 1295818 | 339259 | 4cb58cac23659868fc2d2f0e7f1bd904e52484a6e642e12ec06b67d3eba59d1a | - |
| klines | IDOLUSDT | 2025-11 | fetched | 200 | 8640 | 1233410 | 311498 | e98a051b5b50fb26c9dbc957c854bae82baef8ec9aa078c52967178c9e9814f3 | - |
| klines | IDOLUSDT | 2025-12 | fetched | 200 | 8928 | 1260138 | 307120 | 4a18ac4abfa49f9c67c432c57ce323a83edfac6f0fa3efdee6ae8281b49783ff | - |
| klines | IDOLUSDT | 2026-01 | fetched | 200 | 8928 | 1263752 | 312077 | d72083fbfad904a14f2519c9efa22fb3fd140b858eefca33187796c0b43bc3d8 | - |
| klines | IDOLUSDT | 2026-02 | fetched | 200 | 8064 | 1153658 | 291163 | 04158e6becffb9f7bcf6371ee63ef958e3b065a45f51d6f0a362c814edd83762 | - |
| klines | IDOLUSDT | 2026-03 | fetched | 200 | 8928 | 1266325 | 312499 | 80046cd524e0e2011d61be3371f437a9f0dda2e3c7aa12e0d9ec9524824c3fda | - |
| klines | IDOLUSDT | 2026-04 | fetched | 200 | 8640 | 1220423 | 298332 | c6fa8c2307e3f50b7c6126abfccbe9d9bb76fb11db3692fa8e7cfda492cf8947 | - |
| klines | IDOLUSDT | 2026-05 | fetched | 200 | 8928 | 1267007 | 312351 | 62e351f5c16fb73ddcdc5ec55ba08f5ea80c0de89f282a3d925a74b6729404ac | - |
| klines | IDOLUSDT | 2026-06 | fetched | 200 | 8640 | 1248082 | 322847 | 3a9da277759abcd7de46095fdbf3e2c41ecb8588dcfd92826df2c5b50ed7a2b7 | - |
| klines | IDOLUSDT | 2026-07 | fetched | 200 | 8928 | 1290154 | 324125 | 5e298cf8f77bb63c3e82d66ebba0f6cf88c490f90bbd586e798fc13b4aa3a146 | - |
| klines | IDOLUSDT | 2026-08 | fetched | 200 | 8928 | 1288372 | 316787 | 5ce1cc8bd268b7a8aeb2201d01e5aea97591d823994ef4171998c6a35700979d | - |
| klines | IDOLUSDT | 2026-09 | fetched | 200 | 8640 | 1240424 | 301024 | 1a7706b2025270506d8dfcff91f0e71b57d534b84325c7c5f7d327a2fa8e0bfc | - |
| klines | IDOLUSDT | 2026-10 | fetched | 200 | 8928 | 1291187 | 324412 | 589e9839630246f2c5ba5e4147188dc2c21c4272ff246804236abbddea7ddf12 | - |
| klines | IDOLUSDT | 2026-11 | fetched | 200 | 8640 | 1308399 | 388989 | 0d6badc2ac583ae31694970cf015f98b813fef988155d213861d1495694a938d | - |
| klines | INITUSDT | 2025-01 | failed | 404 | - | - | - | - | http_404 |
| klines | INITUSDT | 2025-02 | failed | 404 | - | - | - | - | http_404 |
| klines | INITUSDT | 2025-03 | failed | 404 | - | - | - | - | http_404 |
| klines | INITUSDT | 2025-04 | fetched | 200 | 4242 | 622709 | 166580 | 59271e68ff4c6f186c6e1208c7f8086c8cce64ccd4d27155d06eadbff6950a2a | - |
| klines | INITUSDT | 2025-05 | fetched | 200 | 8928 | 1339087 | 367588 | 14853062584336777f4bb781969625bc25f4eaa26519701d4bbf04d6fddb343d | - |
| klines | INITUSDT | 2025-06 | fetched | 200 | 8640 | 1276241 | 337621 | f99e6a864f26fceb42ec53c04b0c99b185fa13c37126985314fa7dd1a1a561bc | - |
| klines | INITUSDT | 2025-07 | fetched | 200 | 8928 | 1317714 | 347244 | 4665f8290b933498f0248b8c73b9b63e5bc556b4848fb07ccbc1b36bc8a875aa | - |
| klines | INITUSDT | 2025-08 | fetched | 200 | 8928 | 1302197 | 332652 | e9e4132d1b7b277ca508e4d47f9a0666d6a4d218a5075f6fceb8d7adefd08aca | - |
| klines | INITUSDT | 2025-09 | fetched | 200 | 8640 | 1246258 | 308751 | 859969fd9f4f0b10ff39609b2619e73b7867e3fa2db523fe2762847e864c8947 | - |
| klines | INITUSDT | 2025-10 | fetched | 200 | 8928 | 1284981 | 314764 | 8f2c9fb754f07c621ecdc8dbecc5630b892ccfaa000718f733ea9c2b4a97ff9d | - |
| klines | INITUSDT | 2025-11 | fetched | 200 | 8640 | 1241627 | 298047 | 7b0302fade963f147866c0c50585f995848b814a7e46f8142aad7f6fa798b7f6 | - |
| klines | INITUSDT | 2025-12 | fetched | 200 | 8928 | 1277062 | 295845 | a4dc7b610d34ceedf0cf4d4be0715c96c592a676f499963b9ca60fee6f38fc0e | - |
| klines | INITUSDT | 2026-01 | fetched | 200 | 8928 | 1273799 | 294214 | 871b6f70fe4582a07866d0ed3f38858e41e5da50d5ce5d6f195d6fb5344683c8 | - |
| klines | INITUSDT | 2026-02 | fetched | 200 | 8064 | 1178195 | 305055 | 2c635d684d1e8c2f21a507539e15a4b9d10aa3715c94a6c1ad16814cff444e88 | - |
| klines | INITUSDT | 2026-03 | fetched | 200 | 8928 | 1292449 | 343354 | 7a9320dcae8d2b02dbe2a6f0b939744a01f6ccc9b18b2717ffb12583483fcacd | - |
| klines | INITUSDT | 2026-04 | fetched | 200 | 8640 | 1243080 | 327195 | 48bcfc9bcf604f92efdb3374fb1fa23a4cfd819d6219b8fe1220389628e3f950 | - |
| klines | INITUSDT | 2026-05 | fetched | 200 | 8928 | 1279518 | 333567 | 31e680d9577eadd50b1d30e69dfa20f1cb72f177ca7b3e30cef6c959cd9d0385 | - |
| klines | INITUSDT | 2026-06 | fetched | 200 | 8640 | 1237567 | 321297 | 24deb9db6e8e66afa403d19850929b61188424b3b91675ff70afe05e4dd57fd2 | - |
| klines | INITUSDT | 2026-07 | fetched | 200 | 8928 | 1258562 | 312388 | 0b62d0c36159c0f89cb3b519bb21c47144567f930c68dd3587fc9efb606b85c6 | - |
| klines | INITUSDT | 2026-08 | fetched | 200 | 8928 | 1266714 | 318994 | a0fa924c470339996e09fbe30708290e67af52af0d48a7b62f4fe8ee8f21405d | - |
| klines | INITUSDT | 2026-09 | fetched | 200 | 8640 | 1233881 | 320109 | f33ba65f3cb47f7e211e78e282f5ea0d063db94991b2a81b7f79ecb516f5bdc5 | - |
| klines | INITUSDT | 2026-10 | fetched | 200 | 8928 | 1301432 | 355713 | 6439c82a97c6d893eba5e8db112497de5186338a005fce356349bab9a5452278 | - |
| klines | INITUSDT | 2026-11 | fetched | 200 | 8640 | 1294085 | 367701 | 4ae05ecf1a3d954b80a41f85fdd9390009fc1bfb4ebde267ff9baaf7d18e6483 | - |
| klines | SKYAIUSDT | 2025-01 | failed | 404 | - | - | - | - | http_404 |
| klines | SKYAIUSDT | 2025-02 | failed | 404 | - | - | - | - | http_404 |
| klines | SKYAIUSDT | 2025-03 | failed | 404 | - | - | - | - | http_404 |
| klines | SKYAIUSDT | 2025-04 | failed | 404 | - | - | - | - | http_404 |
| klines | SKYAIUSDT | 2025-05 | fetched | 200 | 5355 | 795122 | 218630 | 7b085d6ad00a35a26e7de60b2ef602966f9ddef0e58ce9ab58013b978dc31343 | - |
| klines | SKYAIUSDT | 2025-06 | fetched | 200 | 8640 | 1256504 | 327835 | 3474ab396746500bba76c3614b6c1799962053a4c6a8300cb537357ff9bcf2cf | - |
| klines | SKYAIUSDT | 2025-07 | fetched | 200 | 8928 | 1304264 | 349150 | 561e7607a95fa749b9f3a5bb6c411d74cc8ccf9894f65c6d94fd95ad49f5af43 | - |
| klines | SKYAIUSDT | 2025-08 | fetched | 200 | 8928 | 1285096 | 333687 | e4b3cc333f5d67fa17c2081d40a614847838cbce02436e3fdf276a3afef482ed | - |
| klines | SKYAIUSDT | 2025-09 | fetched | 200 | 8640 | 1233468 | 311527 | fda327b651d6486a77ed5fc2e406c7c1f4e5e05464da8ecc5e4c944ad5ece4e8 | - |
| klines | SKYAIUSDT | 2025-10 | fetched | 200 | 8928 | 1307204 | 346024 | 3679b7e32c02aa8f2726aff1b70c80a04d62b234ecb9ea9965fd74225c3b6aef | - |
| klines | SKYAIUSDT | 2025-11 | fetched | 200 | 8640 | 1254949 | 325336 | 048af96bbbebff4dab9dc1cdd52e60bd87214989d4362ae0cc6c7baac16a9b62 | - |
| klines | SKYAIUSDT | 2025-12 | fetched | 200 | 8928 | 1289512 | 332584 | e4a283013f79f8be366b6779d40007455568115366c56d5853f7f951defd3838 | - |
| klines | SKYAIUSDT | 2026-01 | fetched | 200 | 8928 | 1266718 | 318085 | 56aeebcb76a5858c1a04a98b74e6f72b43e76092f57510bcb1b7b40c72bd1ecd | - |
| klines | SKYAIUSDT | 2026-02 | fetched | 200 | 8064 | 1147238 | 291578 | e87d559f4a2820dcef313b341714e53bb25977c87147081294e7faa413937ace | - |
| klines | SKYAIUSDT | 2026-03 | fetched | 200 | 8928 | 1279262 | 331503 | dfb2fb6941b9e7e350e3c6c1148e2b5f90eaf14e4c117d87b5938fa6d391409e | - |
| klines | SKYAIUSDT | 2026-04 | fetched | 200 | 8640 | 1273885 | 355494 | 9cfb7e3951e32f82a6e16462b815512a7ce975755d47f6b129fad810fffbbce1 | - |
| klines | SKYAIUSDT | 2026-05 | fetched | 200 | 8928 | 1338944 | 391068 | c740154f80ad0b2965436870063c4ceeb2886262a873b77d7b3608d415c74f7f | - |
| klines | SKYAIUSDT | 2026-06 | fetched | 200 | 8640 | 1285638 | 370643 | 3519d1f0752539c0d48dd6a8df5a643e563b14d6cea4ced3faea1a194f80ecef | - |
| klines | SKYAIUSDT | 2026-07 | fetched | 200 | 8928 | 1312946 | 352747 | 37dc4ee3d6c1243117400ba76add6bfef252fef401e03624a2d56f82a53a2ace | - |
| klines | SKYAIUSDT | 2026-08 | fetched | 200 | 8928 | 1324805 | 368495 | abb9a3285c896ad2a73a65fc570d45ddd7fbfb297571f181ec642e33e8954792 | - |
| klines | SKYAIUSDT | 2026-09 | fetched | 200 | 8640 | 1248808 | 326393 | 161bb9d170e257f592b74954eab37d9ba27a8c98d57bafcef6bb172b464f398e | - |
| klines | SKYAIUSDT | 2026-10 | fetched | 200 | 8928 | 1284995 | 328931 | 9b2d3bcfcd6aaabcd200ea35f9a0b5b3923bcf9f4582ae758b7adbb0879eece8 | - |
| klines | SKYAIUSDT | 2026-11 | fetched | 200 | 8640 | 1258467 | 331884 | 2d32bdd7cabbd20391db3edd798157eb8dcce2873fd31e16fb297ea220b998a5 | - |
| klines | SOLUSDT | 2026-09 | fetched | 200 | 8640 | 1294243 | 368743 | 9b71841a30ba4e98cab7c3591240dcfccba0efde6889785b586f9af1e84079fe | - |
| klines | SOLUSDT | 2026-10 | fetched | 200 | 8928 | 1334271 | 375695 | 013ec2a62ed6a6227e31a46626ef81199283e0e210a6c7c8a02d4c075f624d39 | - |
| klines | SOLUSDT | 2026-11 | fetched | 200 | 8640 | 1261343 | 362932 | 492a341c9cd1cf3e0c7c0f08189d0208d9e83adbce4f0bcff8dad6951cb70511 | - |
| klines | SOLUSDT | 2026-12 | failed | 404 | - | - | - | - | http_404 |
| klines | SQDUSDT | 2025-01 | failed | 404 | - | - | - | - | http_404 |
| klines | SQDUSDT | 2025-02 | failed | 404 | - | - | - | - | http_404 |
| klines | SQDUSDT | 2025-03 | failed | 404 | - | - | - | - | http_404 |
| klines | SQDUSDT | 2025-04 | failed | 404 | - | - | - | - | http_404 |
| klines | SQDUSDT | 2025-05 | failed | 404 | - | - | - | - | http_404 |
| klines | SQDUSDT | 2025-06 | fetched | 200 | 5607 | 821889 | 228922 | 30a1923e7504e37e05b8084be1b55c890e1a5c96e2257e889eeffdf8309377e6 | - |
| klines | SQDUSDT | 2025-07 | fetched | 200 | 8928 | 1286589 | 348440 | fe180b3e78ac1147b6c01cd5b6397c79a8fe756f9a43d30f034cfa04cb8f0211 | - |
| klines | SQDUSDT | 2025-08 | fetched | 200 | 8928 | 1282281 | 341841 | 1e28ecf9e2bbc9cb28f0dc57608c5a5f55467ec9ff01b76170ed0a7004b23c33 | - |
| klines | SQDUSDT | 2025-09 | fetched | 200 | 8640 | 1251563 | 336302 | 5bc784b32dafbb29cd85c75bc0b7dbc205878f76a75c8fc6d20ced8569968e63 | - |
| klines | SQDUSDT | 2025-10 | fetched | 200 | 8928 | 1312060 | 364878 | 80347cf502efa6e98121dcaabf2e0e5ca26fa3142c74e2f08492e9fc5f91ff99 | - |
| klines | SQDUSDT | 2025-11 | fetched | 200 | 8640 | 1259036 | 340077 | 8989007f712047d0ccbf43c56dcd4df121b6e96b7b94280ec500a4cb618b667b | - |
| klines | SQDUSDT | 2025-12 | fetched | 200 | 8928 | 1308345 | 351652 | e51514b1a36ccf1d58ae5bcc73176a4cd95c9cdc56c7dbf0604b60fd4ffcd60c | - |
| klines | SQDUSDT | 2026-01 | fetched | 200 | 8928 | 1292605 | 342559 | 949d55e239885d7b36fa99199efce979751acdd10e31bcf0fa3b6c2127ae1778 | - |
| klines | SQDUSDT | 2026-02 | fetched | 200 | 8064 | 1146186 | 290014 | 14b2959250ec037d849ac235d227a569c996d42baa4f8fcf9451fb6b60d44626 | - |
| klines | SQDUSDT | 2026-03 | fetched | 200 | 8928 | 1268199 | 316906 | 651145c7f585b0f1011ba0eee9770df9e04d31e50846e1cd9a1081a4868a7669 | - |
| klines | SQDUSDT | 2026-04 | fetched | 200 | 8640 | 1221599 | 301909 | 10e7d41bbb317c86bfcea994cebd801e63f7627c91475c62d840bec3a10aecae | - |
| klines | SQDUSDT | 2026-05 | fetched | 200 | 8928 | 1276612 | 326711 | 08cf7fb529add97e396e72e3c7a2b5290b69ea717456010c4d040da2556f1c58 | - |
| klines | SQDUSDT | 2026-06 | fetched | 200 | 8640 | 1237680 | 319454 | 183b9f2095d1aafc3382cde215b23b447c2d705f4900d651a72c4bcb8182d6b5 | - |
| klines | SQDUSDT | 2026-07 | fetched | 200 | 8928 | 1259534 | 309339 | 79bec2f83adcd27e6164115f4f260c8f7ed256d280f0e005bee2a2ce293462da | - |
| klines | SQDUSDT | 2026-08 | fetched | 200 | 8928 | 1281784 | 329432 | 944c2ceddf7fb7231863dcb8d7f03c96ebc58bc4518be6ff453178f420667e73 | - |
| klines | SQDUSDT | 2026-09 | fetched | 200 | 8640 | 1228662 | 306293 | ab5bf42edfae446ca5689b2f2d15d2f1398583ab4bde7865bcce7a1a4963310a | - |
| klines | SQDUSDT | 2026-10 | fetched | 200 | 8928 | 1275113 | 316908 | dca6766744af57a3b2916debf7cab7e77872d78bc419d0943ab77fe1bff27a2b | - |
| klines | SQDUSDT | 2026-11 | fetched | 200 | 8640 | 1238856 | 306933 | 044393e022ca7686d4887d49ae45ba5e411f327c78db10986153242bf15f4a08 | - |
| klines | TAGUSDT | 2025-01 | failed | 404 | - | - | - | - | http_404 |
| klines | TAGUSDT | 2025-02 | failed | 404 | - | - | - | - | http_404 |
| klines | TAGUSDT | 2025-03 | failed | 404 | - | - | - | - | http_404 |
| klines | TAGUSDT | 2025-04 | failed | 404 | - | - | - | - | http_404 |
| klines | TAGUSDT | 2025-05 | failed | 404 | - | - | - | - | http_404 |
| klines | TAGUSDT | 2025-06 | failed | 404 | - | - | - | - | http_404 |
| klines | TAGUSDT | 2025-07 | fetched | 200 | 1881 | 288045 | 85220 | 94e70d5cf7609a2b0ebbed21be3940c42cf3e889eb469121cc919fccec6d6f6d | - |
| klines | TAGUSDT | 2025-08 | fetched | 200 | 8928 | 1337262 | 381817 | fa12c96bc07ec481e313432c1cc4b813af52bf786c78c90d88618a971705a773 | - |
| klines | TAGUSDT | 2025-09 | fetched | 200 | 8640 | 1273056 | 352455 | c3bbdf2aedffb3859f366c6471327d09061404d312e685cdfbc7e726aa41051b | - |
| klines | TAGUSDT | 2025-10 | fetched | 200 | 8928 | 1325986 | 370602 | 11254934b358c8f9df7158aad83ac1b717e2013ae48c708ace76ebd4db65b128 | - |
| klines | TAGUSDT | 2025-11 | fetched | 200 | 8640 | 1276567 | 356504 | e83654dba32754a9b4d85ff2b34ed0e8f6a5bf3804348b4456b1f3e8d6194a78 | - |
| klines | TAGUSDT | 2025-12 | fetched | 200 | 8928 | 1306152 | 357401 | 2df443b5e85f15c81d29e9c0be51579f85b824751fba8b53423feaed96b21c88 | - |
| klines | TAGUSDT | 2026-01 | fetched | 200 | 8928 | 1290622 | 343270 | 5accf6bf3c0d3f7a7978749e604230b4bbf3fc37bb6f0f4f63f6df5f324584f3 | - |
| klines | TAGUSDT | 2026-02 | fetched | 200 | 8064 | 1180282 | 321150 | e3336fa18aed59a1adebc12cf28fda3a31b8195cdf7e9e0749031b48c7094b01 | - |
| klines | TAGUSDT | 2026-03 | fetched | 200 | 8928 | 1304792 | 356784 | 41673a706833a87f2eb5fba1f6e8e16e51c0e9d824a6248609bd372d310de1af | - |
| klines | TAGUSDT | 2026-04 | fetched | 200 | 8640 | 1271919 | 355810 | 0d6f30b7d77fa749a76d38a294512d6f2758e3216286bc9ac0987d5d7dff8e2a | - |
| klines | TAGUSDT | 2026-05 | fetched | 200 | 8928 | 1337858 | 388515 | ba62ea85b54778cbfd2567c2bc0ba79a44e934e6a2777fd4e1cdb255e45f763f | - |
| klines | TAGUSDT | 2026-06 | fetched | 200 | 8640 | 1262091 | 336916 | 178fd4671ba2c16603eb93fb85fdcdbdb756bd8d00d51921c9348c4500403f82 | - |
| klines | TAGUSDT | 2026-07 | fetched | 200 | 8928 | 1322934 | 346079 | 1c0a2209fb73d36b9664450414873d410374ad1fe370cb050324618fa3f1adb2 | - |
| klines | TAGUSDT | 2026-08 | fetched | 200 | 8928 | 1306520 | 332928 | 60f6f104a339fe0989091753b7864482e65d8b0b33d27b87dff785b68ace594f | - |
| klines | TAGUSDT | 2026-09 | fetched | 200 | 8640 | 1261291 | 330138 | 8eeb5f18f58f3c638f4a84e41584a6afe42846f0eb7d028a14bd284ccefd5c69 | - |
| klines | TAGUSDT | 2026-10 | fetched | 200 | 8928 | 1311683 | 363747 | 35856921bfbfe49dfc7cc2ff9d91c9150436b9bf91631662074ff6af568e1eb7 | - |
| klines | TAGUSDT | 2026-11 | fetched | 200 | 8640 | 1272472 | 353890 | 604de9a276b49f386d47bb8826ed3f61897ff4fc17a0dcfb4d7bff0b108be316 | - |
| klines | XMRUSDT | 2025-01 | fetched | 200 | 8928 | 1190471 | 350754 | fd6c8212c7712a904e12d940699450173d80ecd2d1707789c7a7a0a5295edcd6 | - |
| klines | XMRUSDT | 2025-02 | fetched | 200 | 8064 | 1073510 | 316407 | 56f5f076333e4338c74056e675962954e388f23293c49904177b64a6c8f0f962 | - |
| klines | XMRUSDT | 2025-03 | fetched | 200 | 8928 | 1178468 | 340151 | 862da200b7dfd276e60104d6a42058006a04d98532a04f8a28e09ca0b0a09ff5 | - |
| klines | XMRUSDT | 2025-04 | fetched | 200 | 8640 | 1141086 | 330234 | dc18ffc15b41f5bfe8de5adaa965fc1d4a05be0be28970b8c384499d323cf5bd | - |
| klines | XMRUSDT | 2025-05 | fetched | 200 | 8928 | 1189274 | 354165 | 05d7468a4e78479eab7dedf085d6446bd9005e2200007940723365104c6c21a7 | - |
| klines | XMRUSDT | 2025-06 | fetched | 200 | 8640 | 1145315 | 339008 | eb2425e2088f28730f86618a663125d5104c007f3865b82b4d30d5088e1de08b | - |
| klines | XMRUSDT | 2025-07 | fetched | 200 | 8928 | 1179503 | 345178 | bdd5ee21bf11d4e0bc2b21b0641203c1edf5c25de62a27156cbcc3e1139098d0 | - |
| klines | XMRUSDT | 2025-08 | fetched | 200 | 8928 | 1187736 | 351923 | bcdcfec64e5f20949a88df26a6b979898f25d2af24c4a2550eab4b1d4e67e1c9 | - |
| klines | XMRUSDT | 2025-09 | fetched | 200 | 8640 | 1145006 | 334613 | 35609c3bed2b93fa5082ed0383e4685094b544b34e9ce02f7a5af6eb292eb8b8 | - |
| klines | XMRUSDT | 2025-10 | fetched | 200 | 8928 | 1189751 | 354627 | d7e1982d9740145864f998f20e0a43eeabb3b031c4d162dc79cdb83e9a3da19d | - |
| klines | XMRUSDT | 2025-11 | fetched | 200 | 8640 | 1158959 | 351030 | d630eb3b6033a080e4319a03b5a28a87ed0d5a95298498ffef7f84f0210190f3 | - |
| klines | XMRUSDT | 2025-12 | fetched | 200 | 8928 | 1190892 | 356960 | c67bb9c2698d31b32aa3308febb180db9959221a80e4ae342cb240f7a9919b65 | - |
| klines | XMRUSDT | 2026-01 | fetched | 200 | 8928 | 1211762 | 373492 | 48ed609936128ad80f886965656a31999c9bd1ef0879a72cef76657603bc7e7c | - |
| klines | XMRUSDT | 2026-02 | fetched | 200 | 8064 | 1086498 | 329362 | 48a1d434a3400e8958590a3911586829138b204770509c55c9d2fb885a690377 | - |
| klines | XMRUSDT | 2026-03 | fetched | 200 | 8928 | 1190843 | 353863 | 87afa0ab1d415b222e9bce957d21de76651986866a66b1c0f8f3954dc6c78775 | - |
| klines | XMRUSDT | 2026-04 | fetched | 200 | 8640 | 1151196 | 340460 | 4d59764ab82dccfae89f7729d2beb094abbc2ed45b86ee00b752e8d52768f352 | - |
| klines | XMRUSDT | 2026-05 | fetched | 200 | 8928 | 1193538 | 357808 | 0f5d9b16009165c38706ac52ea3249270ae93b916f775faf3aa4a39bdf692631 | - |
| klines | XMRUSDT | 2026-06 | fetched | 200 | 8640 | 1160111 | 350302 | 85319504de45645ca986aa09b0681138c566e9643cb9240a0cc58da276261747 | - |
| klines | XMRUSDT | 2026-07 | fetched | 200 | 8928 | 1185838 | 349197 | afb58be07af5768e7be32da9308ff130df38425e6371d394c74f3d6f77e75a31 | - |
| klines | XMRUSDT | 2026-08 | fetched | 200 | 8928 | 1194287 | 356468 | 2fee6ec674b2b676abd859592b8f570b9c75e46138fe06c73c9ecad23f955cd8 | - |
| klines | XMRUSDT | 2026-09 | fetched | 200 | 8640 | 1161180 | 352834 | d77fc7a64a910cd7e8bfc271bfe945d856148caf8fa58d0792dd291e8b95a696 | - |
| klines | XMRUSDT | 2026-10 | fetched | 200 | 8928 | 1197397 | 361744 | b4f91650be4a3e0fc8196b669c80a3c5d2800e9f167e6cf09d0a5f97594a2645 | - |
| klines | XMRUSDT | 2026-11 | fetched | 200 | 8640 | 1163676 | 354164 | 2aaa7b99c81010ca307f7b90298967217bf6a6716f9f05784b1265f997d8c0c9 | - |
| klines | XRPUSDT | 2026-09 | fetched | 200 | 8640 | 1221482 | 372380 | 0feab324d90dc5a88c58e2e3c443101b517849d6fcfcc11e341da9ca84a71ec9 | - |
| klines | XRPUSDT | 2026-10 | fetched | 200 | 8928 | 1249588 | 373621 | a8566c53b6dd370ec1d83afa5f2df7b098ac3a122730ed44beb8710f6a90237b | - |
| klines | XRPUSDT | 2026-11 | fetched | 200 | 8640 | 1212144 | 363912 | 54ef1b34a6278d05bfcd3523ff524da148176a3cab5b856d74bdf73867cd6e08 | - |
| klines | XRPUSDT | 2026-12 | failed | 404 | - | - | - | - | http_404 |
| metrics | BTCUSDT | 2026-12-25 | fetched | 200 | 288 | 35891 | 11559 | f218a07aa52994bfb5de0b20eb61f2812ce6bed65dcdd8eb37b67a9ebbca5c3e | - |
| metrics | BTCUSDT | 2026-12-26 | fetched | 200 | 288 | 35891 | 11388 | 6f47037ff896abcfd592880c85a0c2dd0b79c77c586f208a2391f9578883093e | - |

## Derivatives probes

| probe | http | time s | error |
|---|---|---|---|
| fundingRate API | 403 | 0.406268 | - |
| openInterest API | 200 | 0.682208 | - |
| premiumIndex API | 200 | 0.689163 | - |
| metrics daily HEAD | 200 | 0.652581 | - |
| fundingRate monthly HEAD | 200 | 0.682798 | - |
| kline 2026-12 HEAD | 404 | 0.771255 | - |

## What is now possible

- **5m klines coverage available locally under `src/signal-ml/data/incoming_2026-12/5m_ext/`:**
  - `ADAUSDT`: 2026-09, 2026-10, 2026-11 — 3 files, 26208 rows
  - `AKEUSDT`: 2025-09..2026-11 (15) — 15 files, 123978 rows
  - `BLESSUSDT`: 2025-09..2026-11 (15) — 15 files, 124878 rows
  - `BNBUSDT`: 2026-09, 2026-10, 2026-11 — 3 files, 26208 rows
  - `BRUSDT`: 2025-03..2026-11 (21) — 21 files, 178407 rows
  - `BTCUSDT`: 2026-09, 2026-10, 2026-11 — 3 files, 26208 rows
  - `DOGEUSDT`: 2026-09, 2026-10, 2026-11 — 3 files, 26208 rows
  - `ETHUSDT`: 2026-09, 2026-10, 2026-11 — 3 files, 26208 rows
  - `HANAUSDT`: 2025-09..2026-11 (15) — 15 files, 123990 rows
  - `HUSDT`: 2025-06..2026-11 (18) — 18 files, 150798 rows
  - `ICNTUSDT`: 2025-07..2026-11 (17) — 17 files, 148452 rows
  - `IDOLUSDT`: 2025-07..2026-11 (17) — 17 files, 148209 rows
  - `INITUSDT`: 2025-04..2026-11 (20) — 20 files, 170994 rows
  - `SKYAIUSDT`: 2025-05..2026-11 (19) — 19 files, 163179 rows
  - `SOLUSDT`: 2026-09, 2026-10, 2026-11 — 3 files, 26208 rows
  - `SQDUSDT`: 2025-06..2026-11 (18) — 18 files, 154791 rows
  - `TAGUSDT`: 2025-07..2026-11 (17) — 17 files, 142137 rows
  - `XMRUSDT`: 2025-01..2026-11 (23) — 23 files, 201312 rows
  - `XRPUSDT`: 2026-09, 2026-10, 2026-11 — 3 files, 26208 rows
- **New sealed holdout vintage for the 7 majors:** months 2026-09, 2026-10, 2026-11 are present at 5m for all 7 majors (3 months each). 2026-12 monthly is not yet published by Binance Vision (HTTP 404), so the latest complete month is 2026-11; partial 2026-12 can be taken from the daily archive.
- **Funding-rate history:** monthly fundingRate archives are reachable; converted to `funding_time,funding_rate` for BTCUSDT, ETHUSDT.
- **Derivative daily metrics:** daily metrics zips (open interest, long/short ratios, taker ratio) are reachable and converted to 8-column CSV for BTCUSDT. No bulk metrics download was performed; extend with `--kinds metrics --metrics-days N`.
- **Failure honesty:** every failed period above is a real HTTP/validation failure recorded by the script; no row counts or data were fabricated.


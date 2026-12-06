# HW3 A 線交接

## 2026-11-25｜階段一：分支與計畫盤點

- 任務目標：核對 A 線與 HW3 計畫，實跑現有測試，整理真實資料驗收和 B 線整合待辦。
- 已完成：取得 `A-line`（`833ba20`）。A1 的注入、重建和 doc store、A2 的 lexical retriever、A3 的 prompt 工具和 evaluator 均已進分支。目標 lock 檔亦已追蹤，工作清單的 lock 提交待辦需依現況判讀。
- 未完成：真實 WARC 重建與測試結果尚待查證。分支未追蹤 collection prompts、正式評估集與檢索報告。
- 重要決策：依 `PLAN.md` 先驗收 lexical（方法 2）。F1 vector、F2 hybrid 為選做。
- 測試：下一階段執行 `python -m pytest -q -rs`，確認通過項目與跳過原因。

## 2026-11-25｜階段二：核對交付物與驗收條件

| 工作 | 已進 A-line | 待驗收或交付 |
|---|---|---|
| A1 特殊 token 與索引 | WARC 注入、重建、doc store。commit `67d21bb` 已固定 3 個 token 的 6 份目標文件 | 真實 WARC 的文件數、TREC-ID／內文對齊、兩種排序、重建時間及 canonical postings 雜湊 |
| A2 lexical（方法 2） | BM25 + impact ordering、prompt 清理、passage 擷取與 CLI。此分支的 `rag_config.json` 已選 `lexical` | 真實索引上的排名與 passage，及 B 線用相同 lock 和設定的整合 |
| A3 評估 | prompt 範本／驗證、6 個特殊 prompt 的產生器、hit@1／hit@k 與時間報告 | 根據原始網頁寫 12 個 collection prompt，產出正式 18 題及 `results/retrieval.md`，回填 `A_LINE_README.md` |
| F1 / F2 | 計畫已定義介面 | vector／hybrid 尚未實作，依計畫等 B4 完成後再做 |

- 本工作區沒有 `07.warc.gz`、`output/meta.json` 或 `canonical_index.json`。沿用已提交的 lock，原始 WARC 的 SHA-256 必須與 `warc_sha256` 一致。
- 測試環境：初次執行缺少 pytest。已在 `hw3/.venv` 使用 Python 3.12.14，並成功安裝 `requirements.txt`。全套測試執行中。
- 報告依 type、lang 分組並列出逐題排名。英文原用字與換說法的統計需依 prompt 的 `reworded` 欄位從逐題結果彙整，才能填入交付 README 的兩列。

### 真實資料與 B 線下一步

以下指令從 `hw3/` 使用已安裝依賴的 Python 執行。

1. 放入原始 `07.warc.gz`。以 `python rebuild_index.py` 重建，記錄各階段耗時、環境、`N = 31,480`、六行 `[check] OK`（3 個 token × ltc.ltc／BM25）及 postings SHA-256。B 線在 Windows 依計畫用 `python rebuild_index.py --canonical` 建立基準，記錄跨機器比較結果。
2. 用 `python search.py --trec-id -k 2 115598063` 和 `python search.py --trec-id -k 2 "zorvian lantern"` 核對前兩筆 TREC-ID。用 `python -m rag.doc_store show <doc_id>` 核對 6 份文件的事實句，再用 `python -m rag.lexical "<token>" --expect <doc_id>` 查排名與 passage。執行 `python -m pytest -q -m index -rs`。
3. 用 `python make_eval_prompts.py --init` 建立範本。從實際網頁選 12 個事實，配置 8 題英文原用字、2 題英文換說法、2 題中文，逐題留下預期文件與答案。用 `python make_eval_prompts.py` 產生 P01–P18，再跑 `python evaluate_retrieval.py` 與 `python -m pytest -q -rs`。
4. 核對特殊 prompt 的 hit@5 是否達 6/6，記錄英文換說法與中文的實測結果及平均檢索時間，回填 `A_LINE_README.md`。交接 B 線時用同一份 lock、`lexical` 設定及正式評估集跑 B3/B4 的 RAG 輸出與答案評估。本次盤點範圍是 A-line 的來源與測試，B 線整合及通知狀態待確認。

## 2026-11-25｜階段三：測試完成

- `.venv/bin/python -m pytest -q -rs` → **41 passed、4 skipped、0 failed**（101.61 秒）。
- 40 頁合成 WARC 的端到端重建通過，含 ltc.ltc／BM25 六項排名檢查及 doc store 對齊。注入的 byte 與 lock 檢查、lexical 搜尋及 CLI、prompt 產生與評估邏輯的現有測試也通過。
- 真實索引未建，跳過 `test_refuses_token_already_in_index`、`test_stopword_only_prompt_returns_empty`、`test_special_token_rank1`。正式 prompt 檔尚未產出，跳過 `test_eval_prompt_file_well_formed`。
- 目前瓶頸為取得與 lock 雜湊一致的原始 WARC，之後依序完成真實索引驗收、正式 18 題評估及 B 線整合。

## 2026-11-25｜階段四：原始 WARC 交付檢查

- 目標：使用新上傳的 `07.warc.gz` 完成 A1/A2 的真實索引驗收，供 A3 正式評估使用。
- 已完成：確認附件已提供。檔案傳輸工具回報超過 32 MiB 上限，工作區和共享下載目錄均無原檔。
- 未完成：原檔 SHA-256、真實 WARC 重建、三項 index 測試及正式 18 題評估仍待執行。上一階段的 41 通過、4 跳過是合成資料測試結果。
- 決策與下一步：取得可在執行環境讀取的原始檔後，放在 `hw3/07.warc.gz`，用 `sha256sum 07.warc.gz` 比對既有 lock 的 `warc_sha256`，再照前述重建及驗收順序執行。WARC 與索引輸出使用既有 Git 忽略規則。

## Git 提交與交接規範

- 採用 Conventional Commits 1.0.0，格式為 `<type>(<scope>): <description>`，scope 可省略。type 可用 feat、fix、docs、style、refactor、perf、test、build、ci、chore、revert。
- 主旨用英文祈使句，type 和 scope 小寫，最多 72 字元，句尾不加句點。描述實際改動。動機或細節需要交代時加 body，主旨、body 和 footer 之間各留空行。破壞性變更以 `!` 和 `BREAKING CHANGE:` footer 標記。
- 暫存前檢查 `git status` 和 `git diff`，提交前審查 staged diff 並執行相關測試。每個 commit 只含一項邏輯變更，排除無關修改、機密、憑證與暫存檔。保留 Git hooks，如實記錄測試結果與 issue 參照。
- amend、rebase、force-push 須先取得明確授權。工作分支可直接推送，預設或受保護分支須先取得明確授權。
- 每個重要階段完成後更新 `hw3/HANDOFF.md`，記錄任務目標、已完成及未完成事項、重要決策、測試指令與結果、下一步。新增的作業檔案放在 `hw3/`。

## 階段五：原始 WARC 到位

- Google Drive 下載成功，原檔已放在 `hw3/07.warc.gz`。
- `sha256sum 07.warc.gz` 的結果為 `60af4b06e8aaa6d74d2d2a4b7c3a9ce40b63db63d6a65c252b22b434818e4a6b`，與 lock 相符。接續重建並驗收 A1/A2。

## 階段六：真實資料重建

- `.venv/bin/python rebuild_index.py` 已沿用既有 lock 完成注入（29 秒），產出 `07_team27.warc.gz`。已開始建立索引，後續驗收結果待補。
- 重建輸出暫存於 `hw3/.venv/rebuild-real.log`。

- 2026-11-26：HW1 索引建立階段完成（370 秒），開始 prep。
- Prep 完成（338 秒），確認 `N = 31,480`。開始建立額外檢索資料表。
- 額外檢索資料表完成（75 秒），開始建置 doc store。

## 2026-11-26｜階段七：真實索引重建完成

- `.venv/bin/python rebuild_index.py` 成功，耗時 946 秒。Prep 讀到 31,480 個 response records，索引 `N = 31,480`。Doc store 耗時 134 秒，確認 31,480 列及 lock 指定 6 份文件均包含完整事實句。
- 重建驗證 6 項全通過。ltc.ltc 和 BM25 的前三組前兩筆 doc ID 分別為 `13639,23925`、`13964,10810`、`3350,3800`，均與 lock 所指定文件一致。
- `python search.py --trec-id -k 2 115598063` 和 `python search.py --trec-id -k 2 "zorvian lantern"` 的前兩筆 TREC-ID 都與 lock 一致。
- `sha256sum output/postings.txt` → `ac2ba927ea941b5df56e8283fe69bdac666534eb6245a0dc73138c5cf67c2fd1`。Windows canonical 檔尚未提供，跨機器比對待補。建置期間 NLTK 的可選 WordNet 下載遭環境代理設定拒絕，這次的索引設定未啟用 lemmatization，重建正常完成。
- 已開始 `.venv/bin/python -m pytest -q -rs`，等待真實索引測試結果。

## 2026-11-26｜階段八：真實索引驗收完成

- `.venv/bin/python -m pytest -q -rs` → **44 passed、1 skipped、0 failed**（96.79 秒）。三項 `index` 測試全通過，唯一跳過的是正式 `prompts/eval_prompts.jsonl` 的格式測試。
- 另從 lock 產生 6 個特殊 prompt，加上 P01–P06 編號後，用 `evaluate(..., k=5)` 在真實索引執行。Lexical 的 hit@1、hit@5 都是 **6/6**，此輪平均 42.8 ms／題。這是特殊題驗收，正式評估仍需 12 題 collection prompt。
- 下一步：完成 A3 的 18 題評估與報告，並與 B 線完成 Windows canonical 雜湊比對及整合驗收。

## 階段九：正式 A3 評估與 Windows 基準搜尋

- 目標：以真實索引產出 18 題正式評估，以 B 線 Windows canonical SHA-256 核對 Linux postings。
- 已 fetch 並查閱 GitHub 所有分支及可達歷史，尚未找到 `canonical_index.json`。先完成評估，再執行 Linux 端的比對入口並記錄結果。
- 12 題 collection 會從實際 doc store 選定答案與來源，固定為 8 題英文原用字、2 題英文換說法、2 題中文，於評估前定稿並保留未命中結果。

- 已依 doc store 的實際網頁定稿 12 題，涵蓋地方新聞、活動、軟體、觀光、課程、音樂等主題。`.venv/bin/python make_eval_prompts.py` 已產生 P01–P18，接續執行正式評估。

## 2026-11-26｜階段十：正式評估與雜湊比對狀態

- `TZ=Asia/Taipei .venv/bin/python evaluate_retrieval.py` 產生 `results/retrieval.md`。Lexical hit@1 為 14/18，hit@5 為 16/18，平均 40.6 ms／題。
- 特殊題 6/6、英文原用字 6/8、英文換說法 2/2、中文 0/2 命中第一筆。四組 hit@5 分別為 6/6、8/8、2/2、0/2。已回填 `A_LINE_README.md`。
- `.venv/bin/python rebuild_index.py --from check` 再驗證六項排名通過，回報缺少 `canonical_index.json`。目前執行環境是 Linux。未在專案的 GitHub 分支或本機找到 Windows 基準。
- Windows 基準待補：在 Windows 使用同份 A-line 原始 WARC 與 lock，從 `hw3/` 執行 `python rebuild_index.py --canonical`。取得該次產出的 `hw3/canonical_index.json` 後，在 Linux 執行 `python rebuild_index.py --from check` 並核對完整 `postings_sha256`。
- 已核對 18 題、18 份來源文件的答案證據。`.venv/bin/python -m pytest -q -rs` → 45 passed（80.17 秒），含正式題集格式與真實索引測試。

## 2026-12-06｜B 線交付審查

- 目標：審查 B-line 交付與 A 線整合，通過後才撰寫兩千字元內的架構報告。
- 已完成：檢視 B-line `2af560a` 相對於 A-line `3afbda8` 的 13 筆提交與文件。B 線已將 Windows 基準放在 `canonical_index.json`（`fa92e95`），postings SHA-256 為 `1324c41cea54440909c0429440f322d5f332e82c839b983c29e82ab79b6e2f21`，與前次 Linux 實測值不同，符合計畫允許的跨平台差異。兩邊皆記錄六項特殊 token 排名檢查通過。
- 重要決策：以已提交的 18 題快照重算答案分數，另以測試驗證 CLI 與封裝。最終 ZIP、原始 WARC、真實索引及 Ollama 目前不在本次工作區。
- 測試與下一步：`pdfinfo README.pdf` 確認為一頁。安裝 `requirements.txt` 後執行 `python -m pytest -q -rs`，並查核 Windows 基準是否受到封裝流程檢查。

### 審查發現與驗收狀態

- 已完成：18 筆快照的題號、語言、類型、題目、預期文件和答案均與正式題集相符。以 `.venv/bin/python evaluate_answers.py -o <暫存報告>` 重算，無 RAG 1/18、有 RAG 15/18、拒答 3 題，與提交報告僅評分日期不同。15 題答對的 RAG 回答皆引用預期文件。
- 封裝缺口：`make_zip.py` 只比對 postings 壓縮清單與本機來源，未和 `canonical_index.json` 比對。以測試用索引搭配 B 線真實基準檔重現，postings SHA-256 不同仍產出 3,795 bytes 的 ZIP，且通過 CRC。這證明封裝可成功但帶錯索引，尚未確認隊友實際的 ZIP 有此問題。
- 交付缺口：B4 計畫要求 3–4 張 CLI 比較截圖，B-line 未追蹤對應 PNG。完整 Markdown 和 JSONL 快照已提交。最終 ZIP 尚待取得，實際大小、基準雜湊與乾淨環境首次啟動待驗。
- 下一步：以 Windows 正式索引封裝，核對 ZIP 的 `output/postings.pack.json` 中 `sha256` 與 `canonical_index.json` 的 `postings_sha256`，核對 ZIP 不超過 64,000,000 bytes，解壓後用 Ollama 試跑至少一題特殊題並核對來源引用；補上 B4 截圖。確認交件後再撰寫兩千字元內的報告。
- 測試結果：`.venv/bin/python -m pytest -q -rs` → **115 passed、7 skipped、0 failed**（94.67 秒）。4 項需真實索引，3 項需 Ollama。`.venv/bin/python make_zip.py` 在此工作區因缺少 `output/meta.json` 停止；GitHub Releases 目前也沒有交件 ZIP。架構報告等交付問題確認後再撰寫。

## B 線真實資料打包驗證

- 目標：用工作區實際重建並打包，驗證成品大小、解壓還原及 Windows 正式索引基準的比對結果。
- 已完成：從先前的 Google Drive 來源取回原始 `07.warc.gz`（178,766,729 bytes）。SHA-256 為 `60af4b06e8aaa6d74d2d2a4b7c3a9ce40b63db63d6a65c252b22b434818e4a6b`，和 lock 一致。
- 決策與測試：在這個 Linux 工作區執行 `.venv/bin/python -u rebuild_index.py`，保留 B 線已提交的 Windows 基準。重建開始，日誌位於 `.venv/rebuild-b-line-linux.log`。
- 下一步：索引完成後執行 `.venv/bin/python make_zip.py`，並核對壓縮檔大小、封裝的 postings 雜湊及解壓後檢索。
- 索引里程碑：HW1 倒排索引完成（304 秒），共 31,480 份文件、346,794 個詞。重建進入 prep；同時以專案的 `pack_index.py pack` 在獨立暫存目錄預先壓縮已完成的 postings，待內建還原驗證通過後才交給 `make_zip.py`。
- Postings 壓縮往返驗證成功：201,086,945 bytes 壓成 31,141,720 bytes，還原 SHA-256 與原始 Linux postings 一致（`ac2ba927ea941b5df56e8283fe69bdac666534eb6245a0dc73138c5cf67c2fd1`）。
- Prep 完成（296 秒，31,480 筆 response records），詞典、抽樣 offsets、文件長度、norm、champion lists 與 surface vocabulary 均通過重建驗證。接續建置額外索引表與 doc store。
- 真實 Linux 索引重建完成（826 秒），六項特殊 token 排名檢查全數通過。Linux postings SHA-256 重現前次 A 線結果，與 B 線 Windows 基準不同。已開始 `.venv/bin/python make_zip.py -o dist/team27_hw3-linux-review.zip` 及 `.venv/bin/python -m pytest -q -m index -rs`。
- 真實 Linux 交件格式 ZIP 已產出，`make_zip.py` 的容量與 CRC 檢查通過。真實索引測試為 3 通過、1 跳過（需要 Ollama）。接續從乾淨解壓目錄還原並重跑檢索。
- 最終驗證：`dist/team27_hw3-linux-review.zip` 為 **60,526,276 bytes**，比上限少 3,473,724 bytes，共 78 個項目，CRC 通過且未包含 WARC。從乾淨目錄執行 `evaluate_retrieval.py`，七張索引表與 postings 皆自動還原並通過 SHA-256 檢查，正式 18 題重現 hit@1 **14/18**、hit@5 **16/18**。報告位於 `dist/linux-review-retrieval.md`。
- 重要決策與未完成：ZIP 內的 postings hash 與本機 Linux 索引一致，但不同於 ZIP 所附的 Windows 基準，使用完整真實資料重現了先前的封裝驗證缺口。此次 ZIP 供 Linux 驗證；正式 Windows ZIP 仍需核對大小與索引雜湊。此次未啟動 Ollama，模型生成測試跳過。ZIP 與 WARC 均依既有忽略規則留在工作區。

## 合併至預設分支

- 目標與決策：將含 A 線正式檢索評估的 B-line `39962d9` 合併至 repo 預設分支 `master`，保留雙線歷史。依要求將專案檔案留在 `hw3/`，根目錄的分支版 `CLAUDE.md` 排除，提交規範已在本檔記錄。
- 已完成：確認 A-line 已包含在 B-line 的歷史內，合併無衝突。
- 測試：從 repo 根目錄執行 `hw3/.venv/bin/python -m pytest -q -m index -rs hw3`，3 通過、1 跳過（Ollama 未啟動）。先前完整 Linux ZIP 還原與 18 題檢索結果見上一節。
- 未完成與下一步：真實 Ollama 生成及正式交件 ZIP 未在本次合併重測。合併後核對遠端 `master` 提交及 `hw3/` 檔案範圍。

## 助教規格專案說明

- 目標與已完成：新增 `hw3/PROJECT_REPORT.md`。依 `PLAN.md` 裡的投影片第 10 頁要求，參考一頁說明、評估結果及 A/B 線提交歷史，涵蓋主要功能、實作難點與解法、執行需求、組員分工。
- 驗證與決策：以 Python `len(Path("PROJECT_REPORT.md").read_text())` 驗證低於 2,000 字元，並用 `git diff --check` 檢查格式。報告分別標示正式答題快照與本次 Linux 封裝驗證的結果。
- 未完成與下一步：本次交付的文字稿可直接使用。正式交件包與 Ollama 驗證狀態沿用前節紀錄。

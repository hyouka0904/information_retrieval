# IR HW3：LLM + RAG（team27）

使用者的 prompt 先用 HW2 的搜尋（BM25）在 HW1 的 inverted index 找出相關文件，把每份文件最相關的 150 字編號後放進最終 prompt，交給本機 Ollama 上的開源 LLM `qwen2.5:7b` 回答並標出來源。同一個 prompt 也用同一個模型、相同設定、不附文件再回答一次，直接顯示**有／沒有 RAG** 的差別。完整說明見 `README.md`，所有輸出見 `results/snapshots.md`。

## Major features

- **方法 2（為 LLM 寫 retriever，呼叫 HW2 搜尋）**：HW2 的 `Ranker`（BM25 + impact ordering）直接讀 HW1 的 index，不另建資料庫。自然語言 prompt 先清理，不會誤觸 HW2 的 wildcard／Boolean 語法。18 題評估集的檢索 hit@5 = 16/18，特殊 token 6/6 都排第 1，平均 40.6 ms／題。
- **RAG 確實有效**：答對題數從沒有 RAG 的 **1/18** 提高到 **15/18**；特殊 token **0/6 → 6/6**，collection 內容 **1/12 → 9/12**。有 RAG 答對的題目全部引用了正確文件；沒答對的 3 題都是回答「文件裡沒有答案」，沒有一題答錯。
- **特殊 token 確實嵌入**：3 個 token（兩位組員的學號、`zorvian lantern`）各配一句虛構的事實，插進 `07.warc.gz` 中 2 個網頁後重建 index，重建程式會檢查目標文件排在前 2 名。
- **知識引用**：回答中每個事實標 `[n]`，來源清單照投影片第 9 頁列出 `Document ID# <id> (<TREC-ID>) <URL>`，passage 中的查詢詞以粗體標示。
- **完全離線、可替換**：只呼叫本機 Ollama，不用 LangChain；retriever 和模型都透過 `rag_config.json` 或 `--retriever`、`--model` 切換，方法 1／3 的介面已預留。
- **介面**：命令列單一 prompt、互動模式（`prompt>`）、批次輸出 Markdown；`--show-prompt` 顯示送給 LLM 的完整 prompt。122 個自動化測試；錯誤輸入只印一行說明，不會印 traceback。

## Major difficulties

- **自然語言 prompt 觸發 HW2 查詢語法**：句尾 `?` 是 wildcard、大寫 AND/OR/NOT 是 Boolean。檢索前先清理 prompt。
- **Ollama 會默默截掉過長 prompt 的開頭**（也就是指示）：送出前自己把 passage 裁到 16,000 字元內，最後一段在字的邊界截斷。
- **插入的事實要出現在 LLM 看到的 passage**：事實插在 `<body>` 開頭，passage 視窗退到句首，並用測試確認。
- **跨平台**：lxml 在 Windows／Linux 抽出的文字不同，所以目標網頁寫進 lock 檔共用；兩平台 postings 雜湊不同但目標文件排名相同，交件用 Windows 版。
- **模型行為**：「用問題的語言回答」不夠明確，沒有 RAG 時 7/18 題用中文回答英文問題，改成明確以英文為預設後降到 0/18（提到中文反而變成 14/18）；temperature 0 加固定 seed，兩次執行仍有 7/36 個回答用字不同（答對題數相同）；P15 的答案在第 1 段 passage，放 5 段時模型卻說找不到（放 2 段答對）。沒有用評估題目調參數，照實記錄。
- **lexical 的限制**：用中文問英文網頁時沒有共同的詞（0/2），需要多語 embedding（方法 1／3）。
- **64 MB 上傳限制**：RAG 需要文件內文（145 MB），index 本身壓縮後也有 55 MB。postings 改存間隔後 xz（31 MB）、內文 xz（23 MB），只用於 HW2 加分功能的表格不放，第一次執行時自動還原並驗證 SHA-256。

## Special requirements for execution environments

- **Python 3.10+**，`pip install -r requirements.txt`（lxml、nltk、tqdm、numpy、pytest）。測試過 Windows 11 / Python 3.12.2、Linux / Python 3.12.14。
- **Ollama**（https://ollama.com）並先執行 `ollama pull qwen2.5:7b`（4.7 GB）。建議有 6 GB 以上 VRAM 的 NVIDIA GPU（測試用 RTX 3060 12 GB）。
- 執行：`python rag_cli.py 115598063`。**不需要 WARC，也不需要重建 index**；第一次執行會還原 index 並建 `tf_index`（約 20 秒）、Ollama 載入模型（約 25–60 秒），之後每個回答約 3 秒。解壓後約需 0.5 GB 硬碟空間。已在全新資料夾與 venv 實測。
- 自己重建 index（選用）：放入原始 `07.warc.gz` 後執行 `python rebuild_index.py`（約 11 分鐘）。

## Team members

| 姓名 | 學號 | 負責部分 |
|---|---|---|
| 陳長壻 | 115598095 | 資料與檢索：特殊 token 設計與嵌入、index 重建與驗證、passage 擷取、lexical retriever（方法 2）、評估 prompt 集與檢索評估 |
| 鄧存正 | 115598063 | 生成與介面：共用介面與設定、Ollama client、最終 prompt 與引用、RAG pipeline、命令列介面、輸出結果與答案評估、Windows 正式 index 建置、64 MB 封裝、文件 |

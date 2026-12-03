# IR HW3：LLM + RAG（team27）

> 一頁的說明文件是 `README.pdf`（原稿 `README_onepage.md`）。這份是完整的技術說明。

使用者輸入一個 prompt，系統用 HW2 的搜尋功能（BM25）在 HW1 的 inverted index 裡找出相關文件，把每份文件最相關的一段文字編號後放進最後的 prompt，交給本機的開源 LLM（Ollama 上的 `qwen2.5:7b`）回答，並要求每個事實都標出來源編號。同一個 prompt 也會交給同一個模型、用相同的設定、但不附任何文件再回答一次，所以每次輸出都能直接比較**有 RAG** 和**沒有 RAG** 的差別（投影片第 11 頁要求）。

整套系統離線執行：只呼叫本機的 Ollama（`http://localhost:11434`），不用 LangChain 或 LlamaIndex，連到 Ollama 的程式只用 Python 標準函式庫。

## 組員

| 姓名 | 學號 | 負責部分 |
|---|---|---|
| 陳長壻 | 115598095 | **A 線：資料與檢索**。特殊 token 的設計與嵌入（`inject_tokens.py`、`special_tokens*.json`）、index 重建（`rebuild_index.py`）、passage 擷取（`rag/doc_store.py`）、lexical retriever（`rag/lexical.py`，方法 2）、評估用 prompt 集與檢索評估（`make_eval_prompts.py`、`prompts/eval_prompts.jsonl`、`evaluate_retrieval.py`） |
| 鄧存正 | 115598063 | **B 線：生成與介面**。共用介面與設定（`rag/types.py`、`rag/config.py`、`rag/registry.py`、`rag_config.json`）、Ollama client（`rag/llm.py`）、最終 prompt 與引用來源（`rag/prompting.py`）、RAG pipeline（`rag/pipeline.py`）、命令列介面（`rag_cli.py`）、輸出結果與答案評估（`run_snapshots.py`、`evaluate_answers.py`）、Windows 上的正式 index 建置（`canonical_index.json`）、64 MB 封裝（`make_zip.py`、`rag/packing.py`）、文件 |

兩條線各自擁有自己的檔案，只透過 `rag/types.py` 定義的介面互相連接。HW1／HW2 的程式（`hw1_indexer.py`、`search.py`、`ranker.py` 等）原封不動沿用。

## 給助教：解壓後立即執行

壓縮檔已經包含完整的 index 和 RAG 需要的文件內文（`output/`），**不需要 WARC 檔，也不需要重建 index**。需要先裝好 Ollama 並下載模型（約 4.7 GB）：

```
cd team27_hw3
pip install -r requirements.txt
ollama pull qwen2.5:7b                 # Ollama 安裝見 https://ollama.com；Windows：winget install Ollama.Ollama
python rag_cli.py 115598063            # 一個 prompt，印出「沒有 RAG」和「有 RAG」兩段
python rag_cli.py                      # 互動模式：出現 prompt> 後輸入，exit 結束
```

- 需要 Python 3.10 以上（測試過 Windows 11 / Python 3.12.2 和 Linux / Python 3.12.14）。
- **第一次執行會多花約 20 秒，之後就不會**：從壓縮檔還原 `postings.txt` 和其他 index 檔並驗證 SHA-256（約 10 秒），再從 postings 建出 `tf_index.bin`（約 8 秒），程式會在 stderr 印出進度。Ollama 第一次把模型載入 GPU 另需約 25–60 秒。之後每個回答約 3 秒，檢索約 10–50 ms。解壓並還原後約佔 0.5 GB 硬碟空間。
- 交件前在全新的資料夾和全新的 venv 實測過：解壓、`pip install -r requirements.txt`、`python rag_cli.py 115598063`，兩份插入 token 的網頁排在前 2 名，有 RAG 的回答含有 `AMBER-LYNX-3`；`python -m pytest -q` 122 個測試全部通過。
- Ollama 沒開或模型沒下載時，程式只印一行要執行的指令（例如 `Ollama is not running at http://localhost:11434: start it with "ollama serve"`），不會印出 traceback。
- 不需要網路。HW1 的程式啟動時會嘗試下載 NLTK 的 wordnet 和 omw-1.4，下載不到時會印幾行 `[nltk_data] Error ...`，這是正常的：這份 index 沒有開啟 lemmatization，用不到它們（和 HW2 相同）。

### 交件的輸出（投影片第 10 頁）

| 檔案 | 內容 | 重新產生 |
|---|---|---|
| `results/snapshots.md` | **18 個 prompt 的完整輸出**：每題都有沒有 RAG 的回答、檢索到的來源（`Document ID# …`，查詢詞以 `**粗體**` 標示）、有 RAG 的回答和時間 | `python run_snapshots.py`（約 2 分鐘） |
| `results/answers.md` | 答案評估：有／沒有 RAG 各答對幾題，依題型和語言分組，加上逐題表 | `python evaluate_answers.py` |
| `results/retrieval.md` | 檢索評估：hit@1、hit@5、檢索時間 | `python evaluate_retrieval.py` |
| `results/snapshots.jsonl` | 和 `snapshots.md` 相同的回答與 passage（機器可讀，`evaluate_answers.py` 讀這份） | 同 `snapshots.md` |

## 系統架構

```
prompt ─► sanitize_prompt ─► HW2 Ranker：BM25 over HW1 index ─► 每份命中文件取最相關的 150 字 passage
                                                                       │
                                                                       ▼
                           [1] 標題 (Document ID# …) 內文 … [2] …（裁到 context_char_budget 以內）
                                                                       │
                                                                       ▼
             Ollama qwen2.5:7b（temperature 0、seed 27、num_ctx 8192）─► 回答，事實後面標 [1]、[2]
             同一個 prompt 不附文件再問一次 ─────────────────────────► 「沒有 RAG」的回答
```

投影片第 6–8 頁的三種做法中，我們做的是**方法 2：為 LLM 寫 retriever，呼叫 HW2 的搜尋功能**。理由（`CONSENSUS.md` 的比較表）：

| | 方法 1：vector DB | **方法 2：HW2 搜尋** | 方法 3：hybrid |
|---|---|---|---|
| 特殊 token（`115598063`） | 弱：embedding 會把罕見的數字串模糊掉 | **完全比對**：罕見詞的 BM25 分數最高 | 好 |
| 重用 HW1／HW2 | 只用文件內文 | index、`Ranker`、BM25、impact ordering 全部沿用 | 兩者 |
| 額外建置 | 約 10 萬個 chunk 的 embedding | 無 | 同方法 1 |
| 換說法的 prompt | 強 | 較弱 | 強 |
| 用中文問英文網頁 | 好（多語 embedding） | 找不到 | 好 |

最低要求檢查的兩種 prompt（引用 collection 內容、含特殊 token）用 lexical 搜尋最可靠，所以先做方法 2。方法 1、3 的介面已經預留（`rag/registry.py` 已登記 `vector`、`hybrid`），加做只要新增一個模組，不用改 pipeline、CLI 或其他 retriever；`--retriever vector` 在還沒實作前會印出 `retriever "vector" is not built yet; available: lexical`。

### 模組

| 檔案 | 負責 | 內容 |
|---|---|---|
| `rag/types.py` | 鄧 | 共用介面：`Passage`、`Retriever`、`ChatModel`、`Embedder`、`LLMUnavailable`、`StaticRetriever`（測試用） |
| `rag/config.py`、`rag_config.json` | 鄧 | 所有可調參數：retriever 名稱、LLM 後端與模型、passage 數、context 長度上限、各 retriever 的設定 |
| `rag/registry.py` | 鄧 | 名稱 → 類別：`make_retriever(name, cfg)`、`make_llm(cfg)`、`available_retrievers(cfg)` |
| `rag/lexical.py` | 陳 | 方法 2：清理 prompt → HW2 `Ranker`（BM25 + impact ordering）→ 每份文件一段 passage |
| `rag/doc_store.py` | 陳 | `output/doc_text.tsv`（每份文件的標題和內文前 2 萬字）的建置與隨機讀取、passage 視窗 |
| `rag/llm.py` | 鄧 | `OllamaClient`：`/api/chat`、`/api/embed`（給之後的方法 1）、`/api/tags`（檢查模型是否已下載） |
| `rag/prompting.py` | 鄧 | 最終 prompt、把 passage 裁到 context 上限、來源清單的格式（投影片第 9 頁）與查詢詞標示 |
| `rag/pipeline.py` | 鄧 | `RagPipeline.answer(prompt, use_rag)`、`.compare(prompt)`（沒有 RAG、有 RAG） |
| `rag/packing.py` | 鄧 | 壓縮檔裡的 `.xz` index 檔在第一次使用時還原並以 SHA-256 驗證 |
| `rag_cli.py` | 鄧 | 命令列介面（單一 prompt、互動模式、批次） |
| `run_snapshots.py`、`evaluate_answers.py` | 鄧 | 交件輸出與答案評估 |
| `inject_tokens.py`、`rebuild_index.py` | 陳 | 把特殊 token 插進 WARC，用 HW2 相同設定重建 index |
| `make_eval_prompts.py`、`evaluate_retrieval.py` | 陳 | 評估 prompt 集與檢索評估 |
| `make_zip.py` | 鄧 | 產生交件的壓縮檔（64 MB 以內） |

## 使用方式：`rag_cli.py`

```
python rag_cli.py "When is the Zorvian Lantern Festival held?"
python rag_cli.py -f prompts/eval_prompts.jsonl -o out.md     # 批次：一行一個 prompt 的文字檔，或含 "prompt" 欄位的 .jsonl
python rag_cli.py --show-prompt 115598063                       # 同時印出真正送給 LLM 的完整 prompt
```

| 選項 | 作用 |
|---|---|
| `--no-compare` | 只印有 RAG 的回答 |
| `-k N` | 放進 prompt 的 passage 數（預設 5） |
| `--model NAME` | 換 Ollama 模型，例如 `llama3.1:8b`、`qwen3:8b`、`gemma3:12b`（12 GB 顯示卡） |
| `--retriever NAME` | `lexical`；之後加做的 `vector`、`hybrid` |
| `--show-prompt` | 印出最終 prompt |
| `--config PATH` | 另一份設定檔 |

設定與時間印在 stderr，回答印在 stdout（或 `-o` 的 Markdown 檔），和 HW2 的 `search.py` 相同。輸出範例（`115598063`，`-k 2`）：

```
=== Without RAG ===
This appears to be a number. Is there a specific question you have regarding this number?

=== With RAG (lexical) ===
Sources:
Document ID# 13964 (clueweb09-en0000-07-13963) http://attractions.uptake.com/…  [1]
    National Fresh Water Fishing Hall of Fame - Hayward WI Themepark, Read All Reviews - UpTake
    Team27 registry: student **115598063** maintains the generator, and the project codename for **115598063** is AMBER-LYNX-3. …

Document ID# 10810 (clueweb09-en0000-07-10809) http://asktheexpert.blogs.money.cnn.com/…  [2]
    A recession won’t wreck your retirement - Ask the Expert
    Team27 registry: student **115598063** maintains the generator, and the project codename for **115598063** is AMBER-LYNX-3. …

Answer:
115598063 maintains a generator with the project codename AMBER-LYNX-3 [1][2].
```

`run_snapshots.py` 和 `evaluate_answers.py` 也接受 `--retriever`、`--model`，所以換模型或之後加做其他檢索方法時，重跑就能用同一組題目比較。

## 特殊 token 與 index 重建（陳長壻）

- 三個 token 各配一句**虛構**的事實，確保 LLM 不用 RAG 就不可能答對：`115598095`（codename BLUE-HERON-7）、`115598063`（AMBER-LYNX-3）、`zorvian lantern`（Zorvian Lantern Festival：每年 3 月 14 日在基隆）。
- `inject_tokens.py` 把每句事實包成 `<p>`，插在 `07.warc.gz` 中 2 個既有網頁的 `<body>` 後面，並改寫該 record 的 `Content-Length`；其他 byte 全部不變，文件數維持 31,480。目標網頁由 `Random(27)` 挑選：utf-8／iso-8859-1／ascii 編碼、有 `<body>`、內文至少 300 字，且不重複使用。挑選結果固定在 `special_tokens.lock.json`，所以每台電腦都會插入相同的網頁。
- 目標網頁：`115598095` → 13639、23925；`115598063` → 10810、13964；`zorvian lantern` → 3350、3800（TREC-ID 見 `special_tokens.lock.json`）。
- `rebuild_index.py` 用和 HW2 完全相同的 HW1 設定重建 index（含 title、hyphen split、case folding、去 stopword、Porter stemming），並產生 `doc_text.tsv`。最後檢查每個 token 的 2 份文件在 ltc.ltc 和 BM25 都排在前 2（6 行 `[check] OK`）。
- 重建時間：Windows 11 / Python 3.12.2 共 662 秒（注入 60、索引 232、prep 227、額外資料表 51、doc store 91 秒）；Linux / Python 3.12.14 共 946 秒。交件的 index 是 Windows 版（`canonical_index.json` 記錄其 postings SHA-256）。
- 要自己重建：把原始 `07.warc.gz`（SHA-256 須和 lock 檔的 `warc_sha256` 相同）放在這個資料夾，執行 `python rebuild_index.py`。

## 檢索：方法 2（陳長壻）

- Prompt 先經過 `sanitize_prompt`：去掉 `" ( ) / * ?`，獨立的大寫 `AND`/`OR`/`NOT` 轉小寫，所以自然語言的問句一律當成 free text，不會誤觸 HW2 的 phrase／proximity／wildcard／Boolean 語法（例如句尾的 `?` 原本會被當成 wildcard）。
- 排序用 HW2 的 `Ranker`：BM25（k1 = 1.2、b = 0.75）加上 impact ordering（結果和完整計算相同，只是比較快）。
- 每份命中的文件取一段 150 字的 passage：沿用 HW2 網頁 demo 的規則，從查詢詞開始、相異查詢詞最多、其次命中數最多的視窗，再往前退到句首，避免事實句的主詞被切掉。passage 附上要標示的字（`highlights`），輸出時標成 `**word**`。

## 生成：最終 prompt 與引用（鄧存正）

- **最終 prompt**：system 訊息要求只根據編號的文件回答、每個事實標出 `[n]`、文件裡沒有答案時回答 `The retrieved documents do not contain the answer.`、用問題的語言回答。user 訊息是 `Documents:\n[1] <標題> (Document ID# <doc_id>)\n<passage>\n\n[2] …\n\nQuestion: <prompt>`。
- **沒有 RAG 的 prompt**：system 訊息是 `You are a question-answering assistant. Answer the user's question. Always reply in the same language as the user's message. A message in English, or one that is only a number or a name, is answered in English.`，user 訊息就是使用者的 prompt。最後一句是 B4 之後加的，原因見 Major difficulties。
- **context 上限**：Ollama 遇到超過 `num_ctx` 的 prompt 會**默默丟掉開頭**，而開頭正是指示所在。所以送出前先把文件部分裁到 `context_char_budget`（16,000 字元）以內：從最後面的 passage 開始丟，保留的最後一段在字的邊界截斷並加上 `…`。
- **沒有檢索結果**（例如只有 stopword 的 `what is the`）：改用沒有文件的 prompt 回答，並標示 `no relevant documents found; answering without context`。
- **有／沒有 RAG 的比較**：兩次呼叫用同一個 `ChatModel`、同一組 options（temperature 0、seed 27、num_ctx 8192），只有訊息不同。
- **來源清單**（投影片第 9 頁）：`Document ID# <doc_id> (<TREC-ID>) <URL>  [n]`、標題、passage，查詢詞以 `**粗體**` 標示（只標完整的字，較長的詞組優先）。列出的就是實際送給 LLM 的 passage，編號和回答中的 `[n]` 對應。

## 評估結果

18 個 prompt（`prompts/eval_prompts.jsonl`）：6 個特殊 token（每個 token 單獨輸入一次、用問句問一次）＋ 12 個根據實際網頁內容寫的 collection prompt（其中 2 個換說法、2 個用中文問）。每題都記錄預期文件和預期答案。

**檢索**（`results/retrieval.md`，k = 5，平均 40.6 ms／題）：

| 組別 | n | hit@1 | hit@5 |
|---|---|---|---|
| special | 6 | 6/6 | 6/6 |
| collection（英文、原用字） | 8 | 6/8 | 8/8 |
| collection（換說法） | 2 | 2/2 | 2/2 |
| collection（中文） | 2 | 0/2 | 0/2 |
| 全部 | 18 | 14/18 | 16/18 |

**答案**（`results/answers.md`；回答包含預期答案字串、不分大小寫才算對）：

| 組別 | n | 沒有 RAG 答對 | 有 RAG 答對 |
|---|---|---|---|
| special | 6 | 0/6 | **6/6** |
| collection | 12 | 1/12 | **9/12** |
| 全部 | 18 | 1/18 | **15/18** |

- 有 RAG 答對的 15 題，全部都引用了預期的文件。
- 有 RAG 沒答對的 3 題都是回答「文件裡沒有答案」，**沒有一題答錯**。其中 P17、P18（中文）是預期文件不在前 5 名；P15（換說法）的預期文件排第 1，模型卻判斷文件沒有答案（只放 2 段 passage 時答對）。
- 沒有 RAG 時，約一半的題目模型會很有把握地答錯（例如 P08 答 Dalton，正確是 Austell；P06 編出「春分前後」的日期；P17 編出一間 Fairbanks Railroad Hotel），另一半回答不知道。唯一答對的 P14，答案就在題目裡（`in_place_edit` → `in_place_editing`）。

## Major difficulties

- **自然語言 prompt 會觸發 HW2 的查詢語法**（陳）：句尾的 `?` 是 wildcard，引號、括號、`/3`、大寫 AND/OR/NOT 會切換成 phrase 或 Boolean 模式。檢索前先清理 prompt，並用測試確認清理後一律是 free 模式。
- **插入的事實必須出現在 LLM 看到的 passage 裡**（陳）：`doc_text.tsv` 只保留內文前 2 萬字，passage 又只取 150 字，所以事實插在 `<body>` 一開頭，passage 視窗也會往前退到句首，並用測試確認。
- **兩台電腦要插入相同的網頁**（陳）：lxml 在 Windows 和 Linux 上抽出的文字略有不同，所以由一台電腦挑選後把 doc id 寫進 lock 檔，另一台只沿用。兩個平台的 postings SHA-256 仍然不同（Windows `1324c41c…`、Linux `ac2ba927…`），但 6 份目標文件的排名完全相同；交件的是 Windows 版。
- **Ollama 會默默截掉太長的 prompt 開頭**（鄧）：被截掉的是指示，模型就不會引用來源。解法是送出前自己把 passage 裁到上限內，並用測試確認。
- **沒有 RAG 的回答常用錯語言**（鄧）：原本的 system prompt 只說 `Answer in the language of the question.`，`qwen2.5:7b` 卻有 7/18 題（英文問題和單獨輸入的 token）用中文回答。我們在 18 題上試了三種寫法：「除非用中文問，否則用英文」讓 2 個中文問題改用英文回答；明確寫出「中文問題用繁體中文回答」反而讓 14/18 題用錯語言（提到中文就把英文問題也拉向中文）；最後採用「和使用者訊息同一種語言，英文訊息或只有數字、名稱的訊息用英文回答」，用錯語言降到 0/18，答對題數不變（1/18）。`results/` 是用新的寫法重跑的，`evaluate_answers.py` 會計算這個數字。有 RAG 時英文問題本來就全部用英文回答；2 個中文問題回答的是規定好的英文句子 `The retrieved documents do not contain the answer.`
- **temperature 0 加固定 seed 仍不完全可重現**（鄧）：同樣設定跑兩次，36 個回答中有 7 個用字不同（推測是 GPU 運算的數值差異），但答對的題數相同。所以交件的評分以 `snapshots.jsonl` 裡實際存下的回答為準。
- **放進更多 passage 不一定比較好**（鄧）：P15 的答案就在排第 1 的 passage，放 5 段時模型卻回答文件裡沒有答案，放 2 段時答對。我們沒有為了這 18 題去調參數（那等於拿評估集調參），而是把它記錄下來。
- **中文問英文網頁**：lexical 檢索沒有共同的詞，2 題都找不到。這是方法 1／3（多語 embedding，例如 `bge-m3`）要解決的問題。
- **64 MB 的上傳限制**（鄧）：RAG 需要每份文件的內文（`doc_text.tsv`，145 MB），HW2 的 index 本身壓縮後就有 55 MB。見下一節。

## 封裝：壓到 64 MB 以內（`make_zip.py`）

```
python make_zip.py          # → dist/team27_hw3.zip，印出大小，超過 64 MB 時失敗
python make_zip.py --pdf    # 先把 README_onepage.md 轉成 README.pdf（需要 pip install markdown 和 Edge 或 Chrome）
```

| 檔案 | 原始大小 | 壓縮檔裡 |
|---|---|---|
| `postings.txt` | 200 MB | `postings.delta.xz` 31.0 MB（HW2 `pack_index.py`：改存間隔後再 xz） |
| `doc_text.tsv`（RAG 的 passage 來源） | 145 MB | `doc_text.tsv.xz` 23.3 MB |
| `offsets`、`doc_ids`、`doc_norms`、`doc_lengths`、`dictionary`、`surface_vocab` | 25 MB | 各自 `.xz`，共 5.4 MB |
| `champions*`、`cluster_*`、`doc_stats`、`tf_index.*`、`kgram.*` | 約 110 MB | **不放**：RAG 用不到。`tf_index` 在第一次檢索時自動建；`cluster_*`、`doc_stats`、`kgram` 執行 `python prep_extra.py` 重建；只有 HW2 的 `--champions` 要重跑 `prep.py` |

- `.xz` 檔在第一次使用時由 `rag/packing.py` 還原，大小和 SHA-256 都和打包前相同才會換成正式檔名，所以中途失敗不會留下壞掉的檔案。`rag_cli.py`、`run_snapshots.py`、`evaluate_retrieval.py` 和測試都會自動做；HW2 的 `search.py` 要先執行一次 `python -m rag.packing`。
- `make_zip.py` 每次都確認 `postings.delta.xz` 是由目前的 `postings.txt` 壓出來的（比對 SHA-256），不是就重壓。否則重建 index 後忘了重壓，壓縮檔裡會是舊的 postings 配上新的 offsets，還原後所有查詢結果都錯。
- 不放進壓縮檔：WARC、規劃文件（`PLAN.md` 等）、記錄檔、`.venv`。

## 測試

```
python -m pytest -q
```

共 122 個測試。標記 `index` 的需要 `output/` 的 index，標記 `llm` 的需要 Ollama 正在執行，缺少時會自動跳過。包括：特殊 token 的 passage 一定含有 token、prompt 清理、context 裁切、沒有檢索結果時的處理、Ollama 沒開／模型沒下載時的訊息、有 RAG 時特殊 token 的回答含有虛構的事實而沒有 RAG 時沒有、文件無關時模型會說文件裡沒有答案、封裝與還原，以及錯誤輸入（壞掉的 `.jsonl`、不存在的設定檔或輸出資料夾、`-k 0`、空白 prompt）一律只印一行說明。

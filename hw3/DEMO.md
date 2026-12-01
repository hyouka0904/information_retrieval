# HW3 RAG demo: current progress (2026-12-01)

How to run the team27 RAG system as it stands, with real outputs. Everything below was run on Windows 11, Python 3.12, an RTX 3060 (12 GB) and Ollama `qwen2.5:7b`, on branch `A-line` plus the local Track B commits.

## Progress

| Task | Owner | Status |
|---|---|---|
| A1 special tokens + index rebuild | 陳長壻 | done (`inject_tokens.py`, `rebuild_index.py`) |
| A2 lexical retriever (Method 2, BM25) | 陳長壻 | done (`rag/lexical.py`) |
| A3 eval prompt set + retrieval evaluation | 陳長壻 | done (`prompts/eval_prompts.jsonl`, `results/retrieval.md`) |
| Canonical Windows index build | 鄧存正 | done (`canonical_index.json`) |
| B1 Ollama client | 鄧存正 | done (`rag/llm.py`) |
| B2 prompt formulation + pipeline | 鄧存正 | done (`rag/prompting.py`, `rag/pipeline.py`) |
| B3 command-line interface | 鄧存正 | done (`rag_cli.py`) |
| B4 snapshots + answer evaluation | 鄧存正 | done except screenshots (`run_snapshots.py`, `evaluate_answers.py`, `results/snapshots.md`, `results/answers.md`) |
| B5 packaging + one-page doc | 鄧存正 | to do |
| F1 vector, F2 hybrid, B6 web demo | both | optional, after B4 |

Tests: `python -m pytest -q` → **95 passed**, including the tests that use the real index and the real LLM.

## Pipeline

```
prompt ──► sanitize_prompt ──► BM25 over the HW1 index ──► best 150-word passage per hit
                                                                   │
                                                                   ▼
                     numbered documents [1], [2] … trimmed to context_char_budget
                                                                   │
                                                                   ▼
               Ollama qwen2.5:7b (temperature 0, seed 27) ──► answer with [n] citations
```

The same prompt is also sent to the same model with no documents, so every answer shows the difference with and without RAG, as the spec requires.

## One-time setup

Run from `hw3/`:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
winget install Ollama.Ollama
ollama pull qwen2.5:7b
# put 07.warc.gz in hw3/ (SHA-256 must match special_tokens.lock.json), then:
.venv\Scripts\python rebuild_index.py          # about 11 minutes; ends with six "[check] OK" lines
```

## Demo steps

### 1. Check the index

```powershell
.venv\Scripts\python search.py --trec-id -k 2 115598063
```

The top 2 documents are the two pages the token was injected into (doc 10810 and doc 13964, as listed in `special_tokens.lock.json`).

### 2. Special token, typed bare (slide 9)

```powershell
.venv\Scripts\python rag_cli.py -k 2
prompt> 115598063
```

```
=== Without RAG ===
您提供的数字“115598063”本身只是一个数字序列，并没有明确的含义或问题。…

=== With RAG (lexical) ===
Sources:
Document ID# 13964 (clueweb09-en0000-07-13963) http://attractions.uptake.com/…/national_fresh_water_fishing_hall_of_fame_15395545.html  [1]
    National Fresh Water Fishing Hall of Fame - Hayward WI Themepark, Read All Reviews - UpTake
    Team27 registry: student **115598063** maintains the generator, and the project codename for **115598063** is AMBER-LYNX-3. Vacations > …

Document ID# 10810 (clueweb09-en0000-07-10809) http://asktheexpert.blogs.money.cnn.com/2008/02/11/a-recession-wont-wreck-your-retirement/  [2]
    A recession won’t wreck your retirement - Ask the Expert
    Team27 registry: student **115598063** maintains the generator, and the project codename for **115598063** is AMBER-LYNX-3. Home Business …

Answer:
115598063 maintains a generator with the project codename AMBER-LYNX-3 [1][2].
```

Without RAG the model knows nothing. With RAG it gives the invented codename and cites both injected pages.

### 3. Special phrase, asked as a question

```powershell
.venv\Scripts\python rag_cli.py "When is the Zorvian Lantern Festival held?"
```

```
=== Without RAG ===
The Zorvian Lantern Festival is typically held in the month of Zorvia's autumn season, which corresponds to
September or October in the Gregorian calendar. …

=== With RAG (lexical) ===
Sources:
Document ID# 3350 (clueweb09-en0000-07-03349) http://advertising.suite101.com/article.cfm/american_advertising_ethics  [1]
    The **Zorvian** **Lantern** **Festival** is **held** every year on March 14 in Keelung, where 2,718 paper **lanterns** are released over the harbor. …
Document ID# 3800 (clueweb09-en0000-07-03799) http://agtcad.com/products/training/acad_features.htm  [2]
    …

Answer:
The Zorvian Lantern Festival is held every year on March 14 [1][2].
```

Without RAG the model makes up a date; with RAG it gives the injected fact.

### 4. Content from the ClueWeb09 collection (eval prompt P08)

```powershell
.venv\Scripts\python rag_cli.py -k 2 "On the Alpha Fighting Systems upcoming events page, which Georgia city hosted the February 2009 Lutador Open?"
```

```
=== Without RAG ===
根据公开信息，Alpha Fighting Systems 在 2009 年 2 月举办的 Lutador Open 活动是在佐治亚州的亚特兰大市举行的。…   (Atlanta: wrong)

=== With RAG (lexical) ===
Sources:
Document ID# 6008 (clueweb09-en0000-07-06007) http://alphafightingsystems.com/events.html  [1]
    Alpha Fighting Systems
    … HOME NEWS CLASSES TRAINERS **EVENTS** CONTACT **UPCOMING** **EVENTS** Budweiser Jiu-Jitsu World Cup - Saturday Jan 17th …
Document ID# 30365 (clueweb09-en0000-07-30364) http://chaptercommunications.blogspot.com/  [2]
    …

Answer:
According to the information provided in document [1], the Lutador Open hosted in February 2009 was held in Austell, GA [1].
```

The expected answer is Austell (doc 6008), so RAG fixes a confident wrong answer.

### 5. Reworded question (eval prompt P15)

> What statewide exam-ranking cutoff got California campuses invited into the II/USP turnaround initiative, according to the overview from ALS?

- **Without RAG:** "the lowest 25%" (wrong, and answered in Chinese).
- **With RAG:** doc 2580 (Action Learning Systems) is ranked first, and the answer is *"below the 50th percentile … (II/USP)"* [1], which is correct.

### 6. Chinese question about an English page (eval prompt P17, a known limitation)

> 阿拉斯加州公園介紹頁提到，威爾迪茲到費爾班克斯的古道上，哪間旅店在 1909 至 1947 年間接待旅客？

- **Without RAG:** makes up 「費爾班克斯旅店」(Fairbanks Inn).
- **With RAG:** lexical search shares no terms with the English page (doc 4507, Rika's Roadhouse), so it retrieves two unrelated Chinese profile pages. The model then says *"The retrieved documents do not contain the answer."* It does not invent an answer and cite the wrong pages. This is the case the optional vector/hybrid retrievers (F1/F2) are meant to fix.

### 7. Nothing to retrieve

```powershell
.venv\Scripts\python rag_cli.py "what is the"
```

```
=== With RAG (lexical) ===
(no relevant documents found; answering without context)
Sources:
(no documents retrieved)
```

### 8. Batch run to Markdown

```powershell
.venv\Scripts\python rag_cli.py -f prompts\eval_prompts.jsonl -o results\demo.md
```

stderr shows one timing line per prompt, for example
`1: [without RAG 3.4s | with RAG 4.0s (retrieval 0.409s, 5 passages)]`. The file has one `## ` section per prompt with *Without RAG*, *With RAG (lexical)*, the sources and the answer.

### 9. Error messages (one line, exit code 2, no traceback)

| Situation | Message |
|---|---|
| Ollama not running | `Ollama is not running at http://127.0.0.1:9: start it with "ollama serve"` |
| Model not pulled | `model "qwen3:8b" is not pulled: run "ollama pull qwen3:8b"` |
| Retriever not built yet | `retriever "hybrid" is not built yet; available: lexical` |
| No index | `no index in …\output: build it with "python rebuild_index.py"` |

## Useful options

| Option | Effect |
|---|---|
| `--no-compare` | only the answer with RAG |
| `-k N` | number of passages in the final prompt (default 5) |
| `--model NAME` | another Ollama model, e.g. `llama3.1:8b` |
| `--show-prompt` | also print the exact final prompt sent to the LLM |
| `--retriever NAME` | `lexical` now; `vector` / `hybrid` once F1/F2 exist |

## Timing

A RAG answer takes about 3–4 s once the model is loaded. Retrieval is about 20–40 ms, or about 0.4 s for the first query while the index opens. The first LLM call after Ollama starts takes about 25–60 s to load the model onto the GPU.

## Known issues and next steps

- **No-RAG answers often come back in Chinese**, even for English questions (examples 4 and 5). The plain system prompt says "Answer in the language of the question", and `qwen2.5:7b` does not follow it reliably. The prompt text is fixed in `PLAN.md`, so changing it needs agreement before B4 produces the graded snapshots. One option is to name the language explicitly.
- **Chinese prompts about English pages** are not found by lexical retrieval: 0/2 hit@5 in `results/retrieval.md`. F1/F2 would address this.
- **Index SHA differs between Windows and Linux** (`1324c41c…` vs `ac2ba927…`), as the plan expects from lxml. Both builds rank the same locked documents first.
- **Answers vary slightly between runs** even with temperature 0 and seed 27: two snapshot runs gave different wording for 7 of 36 answers, with the same correctness counts. This is likely GPU numerics in Ollama; `results/snapshots.jsonl` keeps the exact answers that were scored.
- **Next:** B4 screenshots (3–4 `rag_cli.py` comparisons into `results/screenshots/`), then B5 packaging and the one-page doc.

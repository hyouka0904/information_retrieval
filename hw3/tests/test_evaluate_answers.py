"""Task B4: run_snapshots.py and evaluate_answers.py."""
import json

import evaluate_answers as ev
import run_snapshots as rs
from rag.config import load_config
from rag.pipeline import RagAnswer
from rag.prompting import build_messages, plain_messages
from rag.types import Passage

PROMPTS = [
    {"id": "P01", "type": "special", "lang": "en", "prompt": "115598063",
     "expected_docs": [42], "expected_answer": ["AMBER-LYNX-3"]},
    {"id": "P02", "type": "collection", "lang": "zh", "prompt": "哪個城市？",
     "expected_docs": [7], "expected_answer": ["Austell"]},
]


def _passage(doc_id):
    return Passage(doc_id=doc_id, trec_id=f"clueweb09-en0000-07-{doc_id - 1:05d}", url=f"http://e.com/{doc_id}",
                   title=f"T{doc_id}", text=f"text of {doc_id}", score=1.0, source="lexical",
                   highlights=("text",))


class FakePipeline:
    """compare(): without RAG never knows; with RAG answers from the expected doc."""
    answers = {"115598063": "The codename is amber-lynx-3 [1].", "哪個城市？": "Austell, GA [1]."}

    def __init__(self, cfg):
        self.cfg = cfg

    def compare(self, prompt):
        p = _passage(42 if prompt == "115598063" else 7)
        return (RagAnswer(prompt, "none", [], plain_messages(prompt), "I don't know.", 1.5, model="m:1b"),
                RagAnswer(prompt, "lexical", [p], build_messages(prompt, [p], 16000), self.answers[prompt], 2.5,
                          retrieve_seconds=0.02, model="m:1b"))

    def close(self):
        pass


def _records():
    pipe = FakePipeline(load_config())
    return [rs.snapshot_record(p, *pipe.compare(p["prompt"])) for p in PROMPTS]


# ---------- evaluate_answers ----------

def test_is_correct_case_insensitive():
    assert ev.is_correct("The codename is amber-lynx-3.", ["AMBER-LYNX-3"])
    assert ev.is_correct("held on 8 Dec", ["December 8", "8 Dec"])
    assert not ev.is_correct("I don't know.", ["AMBER-LYNX-3"])


def test_answer_correct_counts():
    s = ev.score(_records())
    assert s["all"] == {"n": 2, "without": 0, "with": 2, "abstained": 0}
    assert s["by_type"]["special"] == {"n": 1, "without": 0, "with": 1, "abstained": 0}
    assert s["by_type"]["collection"] == {"n": 1, "without": 0, "with": 1, "abstained": 0}
    assert s["by_lang"]["zh"]["with"] == 1


def test_abstention_counted():
    recs = _records()
    recs[1]["with_rag"]["response"] = "The retrieved documents do not contain the answer."
    s = ev.score(recs)
    assert s["all"]["with"] == 1 and s["all"]["abstained"] == 1


def test_wrong_language_counted():
    assert ev.wrong_language("根據資料，答案是 Austell。", "en")
    assert ev.wrong_language("Austell, GA [1].", "zh")
    assert not ev.wrong_language("Austell, GA [1].", "en")
    recs = _records()                     # P02 is a zh prompt answered in English, both times
    assert ev.language_counts(recs) == {"n": 2, "without": 1, "with": 1}


def test_per_prompt_rows_cite_and_hit():
    rows = ev.per_prompt(_records())
    assert rows[0]["id"] == "P01" and rows[0]["retrieved_expected"] == 1
    assert rows[0]["cited"] == [1] and rows[0]["cited_expected"] is True


def test_answers_markdown_tables():
    md = ev.to_markdown(_records(), "results/snapshots.jsonl")
    assert "| all | 2 | 0/2 (0%) | 2/2 (100%) |" in md
    assert "| type=special |" in md and "| lang=zh |" in md
    assert "| P02 |" in md


# ---------- run_snapshots ----------

def test_config_hash_ignores_machine_paths():
    a = load_config()
    b = load_config(overrides={"index_dir": "/elsewhere", "llm": {"host": "http://other:1"}})
    c = load_config(overrides={"top_k": 3})
    assert rs.config_hash(a) == rs.config_hash(b) != rs.config_hash(c)
    assert len(rs.config_hash(a)) == 12


def test_snapshot_record_roundtrip():
    rec = _records()[0]
    assert rec["id"] == "P01" and rec["model"] == "m:1b" and rec["retriever"] == "lexical"
    assert rec["without_rag"]["response"] == "I don't know."
    assert rec["with_rag"]["passages"][0]["doc_id"] == 42
    assert json.loads(json.dumps(rec, ensure_ascii=False)) == rec


def test_run_writes_md_and_jsonl(tmp_path, monkeypatch):
    monkeypatch.setattr(rs, "make_pipeline", FakePipeline)
    src = tmp_path / "p.jsonl"
    src.write_text("\n".join(json.dumps(p, ensure_ascii=False) for p in PROMPTS) + "\n", encoding="utf-8")
    out_md, out_jsonl = tmp_path / "s.md", tmp_path / "s.jsonl"
    assert rs.main(["-p", str(src), "-o", str(out_md), "--jsonl", str(out_jsonl), "--model", "m:1b"]) == 0
    md = out_md.read_text(encoding="utf-8")
    assert md.count("\n## ") == 2
    for word in ("model `m:1b`", "retriever `lexical`", "config `"):
        assert word in md
    assert "### Without RAG" in md and "### With RAG (lexical)" in md and "Document ID# 42" in md
    assert "expected: AMBER-LYNX-3" in md
    recs = ev.load_records(str(out_jsonl))
    assert [r["id"] for r in recs] == ["P01", "P02"]
    assert ev.score(recs)["all"]["with"] == 2


def test_unbuilt_retriever_exits_2(tmp_path, capsys):
    assert rs.main(["--retriever", "vector", "-o", str(tmp_path / "x.md")]) == 2
    assert 'retriever "vector" is not built yet' in capsys.readouterr().err

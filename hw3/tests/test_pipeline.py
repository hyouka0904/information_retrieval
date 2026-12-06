"""Task B2: RagPipeline (rag/pipeline.py)."""
import json
import os

import pytest

from rag.config import ROOT, load_config
from rag.pipeline import NO_HITS_NOTE, RagAnswer, RagPipeline
from rag.prompting import PLAIN_SYSTEM, RAG_SYSTEM
from rag.types import LLMUnavailable, Passage, StaticRetriever


class FakeLLM:
    model = "fake:1b"

    def __init__(self, reply="ok", fail=None):
        self.reply, self.fail = reply, fail
        self.calls, self.checks = [], 0

    def check(self):
        self.checks += 1
        if self.fail:
            raise LLMUnavailable(self.fail)

    def chat(self, messages):
        self.calls.append(messages)
        return self.reply


def _p(doc_id, text, highlights=()):
    return Passage(doc_id=doc_id, trec_id=f"clueweb09-en0000-07-{doc_id - 1:05d}", url=f"http://e.com/{doc_id}",
                   title=f"T{doc_id}", text=text, score=1.0, source="static", highlights=tuple(highlights))


def test_pipeline_rag_uses_retrieved_passages():
    llm = FakeLLM("AMBER [1]")
    ret = StaticRetriever([_p(1, "a"), _p(2, "b"), _p(3, "c")])
    pipe = RagPipeline(load_config(overrides={"top_k": 2}), retriever=ret, llm=llm)
    ans = pipe.answer("q?", use_rag=True)
    assert isinstance(ans, RagAnswer)
    assert ans.mode == "static" and ans.note == "" and ans.response == "AMBER [1]"
    assert [p.doc_id for p in ans.passages] == [1, 2]
    assert ans.messages[0]["content"] == RAG_SYSTEM and llm.calls == [ans.messages]
    assert ans.seconds >= ans.retrieve_seconds >= 0


def test_pipeline_no_hits_falls_back():
    llm = FakeLLM()
    pipe = RagPipeline(load_config(), retriever=StaticRetriever([]), llm=llm)
    ans = pipe.answer("what is the", use_rag=True)
    assert ans.note == NO_HITS_NOTE == "no relevant documents found; answering without context"
    assert ans.passages == [] and ans.messages[0]["content"] == PLAIN_SYSTEM
    assert ans.mode == "static"


def test_compare_same_model_same_settings():
    llm = FakeLLM()
    pipe = RagPipeline(load_config(), retriever=StaticRetriever([_p(5, "fact")]), llm=llm)
    without, with_rag = pipe.compare("q")
    assert (without.mode, with_rag.mode) == ("none", "static")
    assert len(llm.calls) == 2 and llm.checks == 1          # one model, checked once
    assert llm.calls[0] == without.messages and llm.calls[1] == with_rag.messages
    assert llm.calls[0][0]["content"] == PLAIN_SYSTEM and llm.calls[1][0]["content"] == RAG_SYSTEM
    assert llm.calls[0][-1]["content"] == "q"


def test_no_rag_never_builds_retriever(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("retriever built")
    monkeypatch.setattr("rag.pipeline.make_retriever", boom)
    RagPipeline(load_config(), llm=FakeLLM()).answer("q", use_rag=False)


def test_llm_unavailable_propagates():
    pipe = RagPipeline(load_config(), retriever=StaticRetriever([]), llm=FakeLLM(fail='run "ollama serve"'))
    with pytest.raises(LLMUnavailable):
        pipe.answer("q", use_rag=False)


def test_budget_trims_passages_sent():
    long = "word " * 2000
    pipe = RagPipeline(load_config(overrides={"context_char_budget": 3000}),
                       retriever=StaticRetriever([_p(1, long), _p(2, long)]), llm=FakeLLM())
    ans = pipe.answer("q", use_rag=True)
    assert [p.doc_id for p in ans.passages] == [1] and ans.passages[0].text.endswith("…")


# ---------- real index and LLM ----------

@pytest.fixture(scope="module")
def real_pipeline():
    return RagPipeline(load_config())


def _lock_entry(token):
    with open(os.path.join(ROOT, "special_tokens.lock.json"), encoding="utf-8") as f:
        return next(e for e in json.load(f)["entries"] if e["token"] == token)


@pytest.mark.index
@pytest.mark.llm
def test_special_token_answer_contains_fact(real_pipeline):
    without, with_rag = real_pipeline.compare("What is the project codename for 115598063?")
    assert with_rag.passages[0].doc_id in _lock_entry("115598063")["doc_ids"]
    assert "AMBER-LYNX-3" in with_rag.response
    assert "AMBER-LYNX-3" not in without.response


@pytest.mark.llm
def test_unanswerable_says_so():
    off_topic = _p(1, "The city council approved a new budget for road repairs and two public libraries in 2009.")
    pipe = RagPipeline(load_config(), retriever=StaticRetriever([off_topic]))
    ans = pipe.answer("When is the Zorvian Lantern Festival held?", use_rag=True)
    assert "do not contain" in ans.response


def test_blank_prompt_never_reaches_the_llm():
    llm = FakeLLM()
    pipe = RagPipeline(load_config(), retriever=StaticRetriever([]), llm=llm)
    with pytest.raises(ValueError, match="empty prompt"):
        pipe.answer("  \n ", use_rag=True)
    assert llm.calls == []

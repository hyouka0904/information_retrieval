"""Task B1: Ollama client (rag/llm.py)."""
import io
import json
import urllib.error

import numpy as np
import pytest

from rag import llm as llm_mod
from rag.config import load_config
from rag.llm import OllamaClient
from rag.registry import make_llm
from rag.types import ChatModel, Embedder, LLMUnavailable


class FakeHTTP:
    """Stands in for urllib.request.urlopen; records each request and answers from `respond`."""

    def __init__(self, respond):
        self.respond = respond
        self.calls = []

    def __call__(self, req, timeout=None):
        body = json.loads(req.data.decode("utf-8")) if req.data else None
        self.calls.append({"url": req.full_url, "method": req.get_method(), "body": body, "timeout": timeout})
        out = self.respond(req.full_url, body)
        if isinstance(out, Exception):
            raise out
        return io.BytesIO(json.dumps(out).encode("utf-8"))


def _cfg(**llm):
    return load_config(overrides={"llm": llm} if llm else None)


def _fake_embed(url, body):
    # vector i = [len(text), 1, 0]: not unit length, so normalization is visible
    return {"embeddings": [[float(len(t)), 1.0, 0.0] for t in body["input"]]}


# ---------- check ----------

def test_check_reports_not_running():
    client = OllamaClient(_cfg(host="http://127.0.0.1:9", timeout_s=5))
    with pytest.raises(LLMUnavailable) as e:
        client.check()
    assert "ollama serve" in str(e.value)
    assert "\n" not in str(e.value)


def test_check_missing_model_monkeypatched(monkeypatch):
    fake = FakeHTTP(lambda url, body: {"models": [{"name": "qwen2.5:7b"}]})
    monkeypatch.setattr(llm_mod.urllib.request, "urlopen", fake)
    client = OllamaClient(_cfg(model="no-such-model:1b"))
    with pytest.raises(LLMUnavailable) as e:
        client.check()
    assert 'ollama pull no-such-model:1b' in str(e.value)
    assert fake.calls[0]["url"].endswith("/api/tags")


def test_check_accepts_implicit_latest_tag(monkeypatch):
    monkeypatch.setattr(llm_mod.urllib.request, "urlopen",
                        FakeHTTP(lambda url, body: {"models": [{"name": "llama3.1:latest"}]}))
    OllamaClient(_cfg(model="llama3.1")).check()   # no exception


@pytest.mark.llm
def test_check_reports_missing_model():
    client = OllamaClient(_cfg(model="no-such-model:1b"))
    with pytest.raises(LLMUnavailable) as e:
        client.check()
    assert "ollama pull no-such-model:1b" in str(e.value)


# ---------- chat ----------

def test_chat_sends_options(monkeypatch):
    fake = FakeHTTP(lambda url, body: {"message": {"role": "assistant", "content": "hi"}, "done": True})
    monkeypatch.setattr(llm_mod.urllib.request, "urlopen", fake)
    cfg = _cfg(model="qwen2.5:7b", num_ctx=4096, temperature=0, seed=27, timeout_s=42)
    msgs = [{"role": "user", "content": "hello"}]
    assert OllamaClient(cfg).chat(msgs) == "hi"
    call = fake.calls[0]
    assert call["url"] == "http://localhost:11434/api/chat"
    assert call["method"] == "POST"
    assert call["timeout"] == 42
    body = call["body"]
    assert body["model"] == "qwen2.5:7b"
    assert body["stream"] is False
    assert body["messages"] == msgs
    assert body["options"] == {"temperature": 0, "seed": 27, "num_ctx": 4096}


def test_chat_missing_model_says_pull(monkeypatch):
    err = urllib.error.HTTPError("http://x/api/chat", 404, "Not Found", {},
                                 io.BytesIO(b'{"error":"model \\"qwen2.5:7b\\" not found, try pulling it first"}'))
    monkeypatch.setattr(llm_mod.urllib.request, "urlopen", FakeHTTP(lambda url, body: err))
    with pytest.raises(LLMUnavailable) as e:
        OllamaClient(_cfg()).chat([{"role": "user", "content": "x"}])
    assert 'ollama pull qwen2.5:7b' in str(e.value)


def test_chat_strips_think_block(monkeypatch):
    monkeypatch.setattr(llm_mod.urllib.request, "urlopen", FakeHTTP(
        lambda url, body: {"message": {"content": "<think>\nhmm\n</think>\n\nAnswer."}}))
    assert OllamaClient(_cfg()).chat([{"role": "user", "content": "x"}]) == "Answer."


def test_think_flag_sent_only_when_configured(monkeypatch):
    fake = FakeHTTP(lambda url, body: {"message": {"content": "ok"}})
    monkeypatch.setattr(llm_mod.urllib.request, "urlopen", fake)
    OllamaClient(_cfg()).chat([{"role": "user", "content": "x"}])
    OllamaClient(_cfg(think=False)).chat([{"role": "user", "content": "x"}])
    assert "think" not in fake.calls[0]["body"]
    assert fake.calls[1]["body"]["think"] is False


@pytest.mark.llm
def test_chat_deterministic(cfg):
    client = OllamaClient(cfg)
    client.check()
    msgs = [{"role": "user", "content": "Name three colours of the rainbow, comma separated."}]
    assert client.chat(msgs) == client.chat(msgs)


# ---------- embed ----------

def test_embed_prefixes(monkeypatch):
    fake = FakeHTTP(_fake_embed)
    monkeypatch.setattr(llm_mod.urllib.request, "urlopen", fake)
    cfg = load_config(overrides={"vector": {"embed_model": "nomic-embed-text",
                                            "query_prefix": "search_query: ",
                                            "doc_prefix": "search_document: "}})
    client = OllamaClient(cfg)
    client.embed(["a"], kind="query")
    client.embed(["b", "c"], kind="document")
    assert fake.calls[0]["url"].endswith("/api/embed")
    assert fake.calls[0]["body"] == {"model": "nomic-embed-text", "input": ["search_query: a"]}
    assert fake.calls[1]["body"]["input"] == ["search_document: b", "search_document: c"]


def test_embed_batches_and_normalizes(monkeypatch):
    fake = FakeHTTP(_fake_embed)
    monkeypatch.setattr(llm_mod.urllib.request, "urlopen", fake)
    texts = ["x" * (i + 1) for i in range(130)]
    vecs = OllamaClient(_cfg()).embed(texts, kind="document")
    assert [len(c["body"]["input"]) for c in fake.calls] == [64, 64, 2]
    assert vecs.shape == (130, 3) and vecs.dtype == np.float32
    assert np.allclose(np.linalg.norm(vecs, axis=1), 1.0, atol=1e-6)
    # order kept: row i came from text of length i+1
    assert np.allclose(vecs[0], np.array([1, 1, 0]) / np.sqrt(2), atol=1e-6)


def test_embed_rejects_bad_kind():
    with pytest.raises(ValueError):
        OllamaClient(_cfg()).embed(["a"], kind="passage")


# ---------- contract ----------

def test_registry_builds_ollama_client():
    client = make_llm(_cfg())
    assert isinstance(client, OllamaClient)
    assert isinstance(client, ChatModel) and isinstance(client, Embedder)
    assert client.model == "qwen2.5:7b"

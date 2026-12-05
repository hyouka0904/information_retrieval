"""Ollama backend: chat (ChatModel), embeddings (Embedder) and a readiness check.

Talks to the Ollama HTTP API with the standard library only (no LangChain). Settings come from rag_config.json:
`llm.*` for chat, `vector.embed_model` / `vector.query_prefix` / `vector.doc_prefix` for embeddings.
Every failure the user can fix is raised as LLMUnavailable with a one-line message.

Owner: 鄧存正 (Track B, Task B1).
"""
import json
import re
import socket
import urllib.error
import urllib.request
from typing import List, Optional

import numpy as np

from rag.types import LLMUnavailable

EMBED_BATCH = 64
_THINK = re.compile(r"^\s*<think>.*?</think>\s*", re.S)


def _with_tag(name: str) -> str:
    """Ollama lists an untagged model as `name:latest`."""
    return name if ":" in name else name + ":latest"


class OllamaClient:
    def __init__(self, cfg: dict):
        llm = cfg["llm"]
        vec = cfg.get("vector", {})
        self.host = llm["host"].rstrip("/")
        self.model = llm["model"]
        self.timeout_s = llm.get("timeout_s", 300)
        self.options = {"temperature": llm.get("temperature", 0),
                        "seed": llm.get("seed", 27),
                        "num_ctx": llm.get("num_ctx", 8192)}
        self.think = llm.get("think")          # None = leave it to the model; False turns thinking off (qwen3)
        self.embed_model = vec.get("embed_model", "bge-m3")
        self.prefixes = {"query": vec.get("query_prefix", ""), "document": vec.get("doc_prefix", "")}

    # ---------- HTTP ----------

    def _request(self, path: str, body: Optional[dict] = None, model: Optional[str] = None) -> dict:
        url = self.host + path
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=data, method="POST" if data else "GET",
                                     headers={"Content-Type": "application/json"})

        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = self._error_text(e)
            if e.code == 404 and model:
                raise LLMUnavailable(f'model "{model}" is not pulled: run "ollama pull {model}"') from None
            raise LLMUnavailable(f"Ollama returned HTTP {e.code} for {path}: {detail}") from None
        except (socket.timeout, TimeoutError):
            raise LLMUnavailable(f"Ollama did not answer within {self.timeout_s}s; "
                                 f'raise llm.timeout_s in rag_config.json or use a smaller model') from None
        except (urllib.error.URLError, ConnectionError, OSError) as e:
            reason = getattr(e, "reason", e)
            if isinstance(reason, (socket.timeout, TimeoutError)):
                raise LLMUnavailable(f"Ollama did not answer within {self.timeout_s}s; "
                                     f'raise llm.timeout_s in rag_config.json or use a smaller model') from None
            raise LLMUnavailable(f'Ollama is not running at {self.host}: start it with "ollama serve"') from None

    @staticmethod
    def _error_text(e: urllib.error.HTTPError) -> str:
        try:
            raw = e.read().decode("utf-8", "replace")
            return json.loads(raw).get("error", raw).strip().replace("\n", " ")
        except Exception:
            return str(e.reason)

    # ---------- ChatModel ----------

    def check(self, model: Optional[str] = None) -> None:
        """Raise LLMUnavailable unless Ollama answers and `model` (default: the chat model) is pulled."""
        model = model or self.model
        tags = self._request("/api/tags")
        have = {_with_tag(m.get("name") or m.get("model", "")) for m in tags.get("models", [])}
        if _with_tag(model) not in have:
            raise LLMUnavailable(f'model "{model}" is not pulled: run "ollama pull {model}"')

    def chat(self, messages: List[dict]) -> str:
        body = {"model": self.model, "messages": messages, "stream": False, "options": dict(self.options)}
        if self.think is not None:
            body["think"] = self.think
        out = self._request("/api/chat", body, model=self.model)
        text = out.get("message", {}).get("content", "")
        return _THINK.sub("", text).strip()     # remove any <think>...</think>

    # ---------- Embedder ----------

    def embed(self, texts: List[str], kind: str) -> np.ndarray:
        """float32 rows, L2-normalized, in input order. `kind` picks the query/document prefix."""
        if kind not in self.prefixes:
            raise ValueError(f"kind must be 'query' or 'document', not {kind!r}")

        prefix = self.prefixes[kind]
        rows = []
        for i in range(0, len(texts), EMBED_BATCH):
            batch = [prefix + t for t in texts[i:i + EMBED_BATCH]]
            out = self._request("/api/embed", {"model": self.embed_model, "input": batch}, model=self.embed_model)
            rows.extend(out["embeddings"])

        if not rows:
            return np.zeros((0, 0), dtype=np.float32)
        vecs = np.asarray(rows, dtype=np.float32)
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return vecs / norms

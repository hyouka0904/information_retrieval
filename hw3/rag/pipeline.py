"""RAG pipeline: retrieve -> form the final prompt -> call LLM, with or without retrieval.

    pipe = RagPipeline(load_config())
    without, with_rag = pipe.compare("What is the project codename for 115598063?")

The retriever and the LLM come from the registry (rag_config.json) unless passed in, and are built on first use, so a
no-RAG answer never opens the index. The LLM is checked once, before its first call; LLMUnavailable propagates so
the caller can print its one-line fix.

Owner: 鄧存正 (Track B, Task B2).
"""
import time
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from rag.prompting import build_messages, fit_passages, plain_messages
from rag.registry import make_llm, make_retriever
from rag.types import ChatModel, Passage, Retriever

NO_HITS_NOTE = "no relevant documents found; answering without context"


@dataclass
class RagAnswer:
    prompt: str
    mode: str                       # "none" or the retriever's name
    passages: List[Passage]         # exactly what went into the final prompt, in citation order [1], [2], ...
    messages: List[dict]
    response: str
    seconds: float                  # retrieval + generation
    note: str = ""
    retrieve_seconds: float = 0.0
    model: str = field(default="")


class RagPipeline:
    def __init__(self, cfg: dict, retriever: Optional[Retriever] = None, llm: Optional[ChatModel] = None):
        self.cfg = cfg
        self._retriever = retriever
        self._llm = llm
        self._checked = False

    @property
    def retriever(self) -> Retriever:
        if self._retriever is None:     # lazy construction so a no-RAG answer never opens the index
            self._retriever = make_retriever(self.cfg["retriever"], self.cfg)
        return self._retriever

    @property
    def llm(self) -> ChatModel:
        if self._llm is None:
            self._llm = make_llm(self.cfg)
        if not self._checked:
            self._llm.check()
            self._checked = True
        return self._llm

    def answer(self, prompt: str, use_rag: bool) -> RagAnswer:
        if not prompt or not prompt.strip():
            raise ValueError("empty prompt")
        llm = self.llm                      # fail fast, before retrieval, if Ollama is not ready
        t0 = time.perf_counter()
        passages: List[Passage] = []
        note = ""
        mode = "none"

        if use_rag:
            mode = self.retriever.name
            hits = self.retriever.search(prompt, int(self.cfg["top_k"]))
            passages = fit_passages(hits, int(self.cfg["context_char_budget"]))
        t_ret = time.perf_counter() - t0
        if use_rag and not passages:
            note = NO_HITS_NOTE
        if passages:
            messages = build_messages(prompt, passages, int(self.cfg["context_char_budget"]))
        else:
            messages = plain_messages(prompt)       # graceful degradation
        response = llm.chat(messages)
        return RagAnswer(prompt=prompt, mode=mode, passages=passages, messages=messages, response=response,
                         seconds=time.perf_counter() - t0, note=note, retrieve_seconds=t_ret,
                         model=getattr(llm, "model", ""))

    def compare(self, prompt: str) -> Tuple[RagAnswer, RagAnswer]:
        """(without RAG, with RAG): same model and options; only the messages differ."""
        return self.answer(prompt, use_rag=False), self.answer(prompt, use_rag=True)

    def close(self) -> None:
        close = getattr(self._retriever, "close", None)
        if close:
            close()     # release index handles, if any

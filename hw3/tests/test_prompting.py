"""Task B2: final prompt formulation and source formatting (rag/prompting.py)."""
from rag.prompting import (PLAIN_SYSTEM, RAG_SYSTEM, build_messages, documents_part, fit_passages,
                           format_sources, plain_messages)
from rag.types import Passage


def _p(doc_id, text, title="Title", highlights=(), trec_id=None):
    return Passage(doc_id=doc_id, trec_id=trec_id or f"clueweb09-en0000-07-{doc_id - 1:05d}",
                   url=f"http://example.com/{doc_id}", title=title, text=text, score=1.0,
                   source="static", highlights=tuple(highlights))


def test_messages_number_passages():
    msgs = build_messages("Who runs it?", [_p(7, "alpha text", "First"), _p(9, "beta text", "Second")], 16000)
    assert [m["role"] for m in msgs] == ["system", "user"]
    assert msgs[0]["content"] == RAG_SYSTEM
    user = msgs[1]["content"]
    assert user.startswith("Documents:\n[1] First (Document ID# 7)\nalpha text\n\n[2] Second (Document ID# 9)\nbeta text")
    assert user.endswith("\n\nQuestion: Who runs it?")
    assert user.index("[1]") < user.index("[2]") < user.index("Question:")


def test_messages_fit_budget():
    words = ("lorem ipsum dolor sit amet " * 200)[:3000]
    passages = [_p(i, words) for i in range(1, 11)]
    kept = fit_passages(passages, 9000)
    docs = documents_part(kept)
    assert len(docs) <= 9000
    assert [p.doc_id for p in kept] == list(range(1, len(kept) + 1))   # dropped from the end
    assert 2 <= len(kept) < 10
    last = kept[-1].text
    assert last.endswith("…") and len(last) < 3000
    assert not last[:-1].rstrip().endswith(("lore", "ipsu", "dolo", "ame"))   # cut on a word boundary
    msgs = build_messages("q", passages, 9000)
    assert docs in msgs[1]["content"]


def test_fit_passages_under_budget_unchanged():
    ps = [_p(1, "short"), _p(2, "also short")]
    assert fit_passages(ps, 16000) == ps


def test_plain_messages():
    assert plain_messages("hi?") == [{"role": "system", "content": PLAIN_SYSTEM}, {"role": "user", "content": "hi?"}]


def test_format_sources_slide9():
    p = _p(42, "… the project codename for 115598063 is AMBER-LYNX-3. …", highlights=("115598063",))
    out = format_sources([p])
    assert out.startswith("Document ID# 42 (clueweb09-en0000-07-00041) http://example.com/42")
    assert "**115598063**" in out
    assert "[1]" in out.splitlines()[0]


def test_format_sources_highlights_whole_words_only():
    p = _p(1, "Flute flutes Magic magician", highlights=("Flute", "Magic"))
    out = format_sources([p])
    assert "**Flute** flutes **Magic** magician" in out
    assert out.splitlines()[1].strip() == "Title"


def test_format_sources_empty():
    assert format_sources([]) == "(no documents retrieved)"


def test_plain_system_names_english_default():
    # qwen2.5:7b answered 7/18 no-RAG prompts (English questions, bare tokens) in Chinese under the bare
    # "Answer in the language of the question"; naming the English default brought it to 0/18 (PLAN.md, B2).
    assert PLAIN_SYSTEM == ("You are a question-answering assistant. Answer the user's question. Always reply in the "
                            "same language as the user's message. A message in English, or one that is only a number "
                            "or a name, is answered in English.")

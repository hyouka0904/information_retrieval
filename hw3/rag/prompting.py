"""Final prompt formulation and source formatting.

build_messages() numbers the retrieved passages [1], [2], ... so the LLM can cite them, and keeps the documents part
within `context_char_budget`. Ollama silently drops the *start* of a prompt that is longer than num_ctx, which is
where the instructions are, so passages are trimmed here instead: dropped from the end, the last kept one cut at a
word boundary. format_sources() prints what was sent in the slide-9 form `Document ID# <doc_id> ...`.

Owner: 鄧存正 (Track B, Task B2).
"""
import dataclasses
import re
from typing import List

from rag.types import Passage

RAG_SYSTEM = ("You are a question-answering assistant. Answer the user's question using only the numbered documents "
              "below, which come from the ClueWeb09 web collection. Cite every fact with its document number in "
              "brackets, like [1] or [2][3]. If the documents do not contain the answer, say \"The retrieved "
              "documents do not contain the answer.\" Answer in the language of the question.")
# The bare "Answer in the language of the question" left 7/18 English or bare-token prompts answered in Chinese;
# naming the English default fixed all 18 (mentioning Chinese instead pulled English answers into Chinese).
PLAIN_SYSTEM = ("You are a question-answering assistant. Answer the user's question. "
                "Always reply in the same language as the user's message. "
                "A message in English, or one that is only a number or a name, is answered in English.")

SEP = "\n\n"
CUT = " …"
MIN_CUT_TEXT = 100      # a trimmed passage shorter than this is dropped instead


def _header(i: int, p: Passage) -> str:
    return f"[{i}] {p.title or '(no title)'} (Document ID# {p.doc_id})\n"


def _cut_words(text: str, room: int) -> str:
    """At most `room` chars of `text` ending on a word boundary, plus ' …'."""
    room -= len(CUT)
    cut = text[:room]
    if len(text) > room and not text[room].isspace() and " " in cut:
        cut = cut[:cut.rfind(" ")]
    return cut.rstrip() + CUT


def fit_passages(passages: List[Passage], char_budget: int) -> List[Passage]:
    """The passages whose documents part fits in `char_budget` chars, in order; the last may have shorter text."""
    kept: List[Passage] = []
    used = 0
    for i, p in enumerate(passages, 1):
        sep = len(SEP) if kept else 0
        head = len(_header(i, p))
        if used + sep + head + len(p.text) <= char_budget:
            kept.append(p)
            used += sep + head + len(p.text)
            continue
        room = char_budget - used - sep - head
        if room >= MIN_CUT_TEXT:
            kept.append(dataclasses.replace(p, text=_cut_words(p.text, room)))
        break
    return kept


def documents_part(passages: List[Passage]) -> str:
    return SEP.join(_header(i, p) + p.text for i, p in enumerate(passages, 1))


def build_messages(prompt: str, passages: List[Passage], char_budget: int) -> List[dict]:
    docs = documents_part(fit_passages(passages, char_budget))
    return [{"role": "system", "content": RAG_SYSTEM},
            {"role": "user", "content": f"Documents:\n{docs}{SEP}Question: {prompt}"}]


def plain_messages(prompt: str) -> List[dict]:
    return [{"role": "system", "content": PLAIN_SYSTEM}, {"role": "user", "content": prompt}]


def highlight(text: str, words) -> str:
    """Mark whole-word occurrences of `words` as **word** (longest first, so phrases win over their parts)."""
    words = sorted({w for w in words if w}, key=len, reverse=True)
    if not words:
        return text
    pat = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, words)) + r")(?!\w)")
    return pat.sub(lambda m: f"**{m.group(0)}**", text)


def format_sources(passages: List[Passage]) -> str:
    """Slide-9 source list: `Document ID# <doc_id> (<trec_id>) <url>  [n]`, the title, then the marked excerpt."""
    if not passages:
        return "(no documents retrieved)"
    blocks = []
    for i, p in enumerate(passages, 1):
        blocks.append(f"Document ID# {p.doc_id} ({p.trec_id}) {p.url}  [{i}]\n"
                      f"    {p.title or '(no title)'}\n"
                      f"    {highlight(p.text, p.highlights)}")
    return "\n\n".join(blocks)


def format_sources_md(passages: List[Passage]) -> str:
    """format_sources() as a Markdown list (indented text would render as a code block and hide the bold marks)."""
    if not passages:
        return "*(no documents retrieved)*"
    items = []
    for i, p in enumerate(passages, 1):
        items.append(f"{i}. Document ID# {p.doc_id} ({p.trec_id}) <{p.url}>  \n"
                     f"   *{p.title or '(no title)'}*  \n"
                     f"   {highlight(p.text, p.highlights)}")
    return "\n".join(items)

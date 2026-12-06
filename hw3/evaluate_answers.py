"""Answer evaluation: how many answers are correct without and with RAG, by prompt type and language.

An answer is correct when it contains one of the prompt's expected_answer strings, ignoring case (PLAN.md, Task A3).

    python evaluate_answers.py                           # scores results/snapshots.jsonl -> results/answers.md
    python evaluate_answers.py --model llama3.1:8b -o results/answers_llama.md     # runs the prompts again first
    python evaluate_answers.py --retriever hybrid -o results/answers_hybrid.md     # once F2 exists

By default the answers saved by run_snapshots.py are scored, so the numbers match the submitted snapshots. With
--retriever or --model the prompts are answered again with those settings (nothing in results/ is overwritten
except -o), so retrieval methods and models are compared by re-running.

Owner: 鄧存正 (Track B, Task B4).
"""
import argparse
import datetime
import json
import os
import re
import sys
from typing import Dict, List, Optional

# Put this script's folder on sys.path so `import rag` works under
# `python -I` / `-P` or when this file is imported by another script.
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

SNAPSHOTS = os.path.join(HERE, "results", "snapshots.jsonl")
OUT_MD = os.path.join(HERE, "results", "answers.md")
ABSTAIN = "do not contain the answer"
_CITE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
_CJK = re.compile(r"[㐀-鿿]")


def wrong_language(response: str, lang: str) -> bool:
    """An English prompt answered with Chinese characters, or a Chinese prompt answered with none."""
    has_cjk = bool(_CJK.search(response))
    return has_cjk if lang == "en" else not has_cjk


def load_records(path: str) -> List[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def is_correct(response: str, expected: List[str]) -> bool:
    """Correct if the answer contains substring(s) from expected_answer. May be a partial match."""
    text = response.casefold()
    return any(e.casefold() in text for e in expected)


def cited(response: str) -> List[int]:
    """Document numbers cited as [n], [n][m] or [n, m], in order of first use."""
    out: List[int] = []
    for m in _CITE.finditer(response):
        for n in m.group(1).split(","):
            if int(n) not in out:
                out.append(int(n))
    return out


def per_prompt(records: List[dict]) -> List[dict]:
    rows = []
    for r in records:
        w = r["with_rag"]
        docs = [p["doc_id"] for p in w.get("passages", [])]
        want = set(r["expected_docs"])
        rank = next((i for i, d in enumerate(docs, 1) if d in want), None)
        cites = cited(w["response"])
        rows.append({"id": r["id"], "type": r["type"], "lang": r["lang"], "prompt": r["prompt"],
                     "expected": r["expected_answer"],
                     "without": is_correct(r["without_rag"]["response"], r["expected_answer"]),
                     "with": is_correct(w["response"], r["expected_answer"]),
                     "abstained": ABSTAIN in w["response"].casefold(),
                     "lang_without": wrong_language(r["without_rag"]["response"], r["lang"]),
                     "lang_with": wrong_language(w["response"], r["lang"]),
                     "retrieved_expected": rank, "cited": cites,
                     "cited_expected": any(1 <= n <= len(docs) and docs[n - 1] in want for n in cites)})
    return rows


def _counts(rows: List[dict]) -> Dict[str, int]:
    return {"n": len(rows), "without": sum(r["without"] for r in rows), "with": sum(r["with"] for r in rows),
            "abstained": sum(r["abstained"] for r in rows)}


def language_counts(records: List[dict]) -> Dict[str, int]:
    """Answers not in the language of the question (the system prompts ask for it), without and with RAG."""
    rows = per_prompt(records)
    return {"n": len(rows), "without": sum(r["lang_without"] for r in rows),
            "with": sum(r["lang_with"] for r in rows)}


def score(records: List[dict]) -> dict:
    """{"all": counts, "by_type": {type: counts}, "by_lang": {lang: counts}}; counts = n, without, with, abstained
    (abstained: the RAG answer says the retrieved documents do not contain the answer)."""
    rows = per_prompt(records)
    return {"all": _counts(rows),
            "by_type": {t: _counts([r for r in rows if r["type"] == t]) for t in sorted({r["type"] for r in rows})},
            "by_lang": {g: _counts([r for r in rows if r["lang"] == g]) for g in sorted({r["lang"] for r in rows})}}


def _frac(x: int, n: int) -> str:
    return f"{x}/{n} ({x / n:.0%})" if n else "0/0"


def _mark(b: bool) -> str:
    return "✓" if b else "✗"


def to_markdown(records: List[dict], source: str) -> str:
    s = score(records)
    models = sorted({r["model"] for r in records})
    rets = sorted({r["retriever"] for r in records})
    lines = ["# Answer evaluation", "",
             f"- answers: `{source}`; model {', '.join(f'`{m}`' for m in models)}; "
             f"retriever {', '.join(f'`{x}`' for x in rets)}; scored {datetime.date.today().isoformat()}",
             "- correct: the answer contains an `expected_answer` string, ignoring case",
             "- abstained: the RAG answer says the retrieved documents do not contain the answer",
             "", "## Summary", "",
             "| group | n | correct without RAG | correct with RAG | abstained with RAG |", "|---|---|---|---|---|"]
    groups = [("all", s["all"])] + [(f"type={t}", c) for t, c in s["by_type"].items()] + \
             [(f"lang={g}", c) for g, c in s["by_lang"].items()]
    for label, c in groups:
        lines.append(f"| {label} | {c['n']} | {_frac(c['without'], c['n'])} | {_frac(c['with'], c['n'])} | "
                     f"{c['abstained']} |")
    lc = language_counts(records)
    lines += ["", f"Answers not in the language of the question: without RAG {lc['without']}/{lc['n']}, "
                  f"with RAG {lc['with']}/{lc['n']} (an English prompt answered in Chinese, or the reverse; "
                  f"marked † below).",
              "", "## Per prompt", "",
              "| id | type | lang | expected | without RAG | with RAG | expected doc rank | cited | cites expected doc |",
              "|---|---|---|---|---|---|---|---|---|"]
    for r in per_prompt(records):
        without_mark = _mark(r["without"]) + (" †" if r["lang_without"] else "")
        with_mark = _mark(r["with"]) + (" (abstained)" if r["abstained"] else "") + (" †" if r["lang_with"] else "")
        lines.append(f"| {r['id']} | {r['type']} | {r['lang']} | {' / '.join(r['expected']).replace('|', '/')} | "
                     f"{without_mark} | {with_mark} | {r['retrieved_expected'] or '-'} | "
                     f"{', '.join(f'[{n}]' for n in r['cited']) or '-'} | {_mark(r['cited_expected'])} |")
    return "\n".join(lines) + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("-s", "--snapshots", default=SNAPSHOTS, help="answers from run_snapshots.py")
    ap.add_argument("-o", "--output", default=OUT_MD)
    ap.add_argument("--retriever", help="answer the prompts again with this retriever, then score")
    ap.add_argument("--model", help="answer the prompts again with this Ollama model, then score")
    ap.add_argument("-p", "--prompts", help="prompt file when answering again (default prompts/eval_prompts.jsonl)")
    ap.add_argument("--config", default=None)
    a = ap.parse_args(argv)
    try:
        if a.retriever or a.model:
            import run_snapshots as rs
            from evaluate_retrieval import load_prompts
            from rag.config import load_config
            cfg = load_config(a.config)
            err = rs.apply_overrides(cfg, a.retriever, a.model)
            if err:
                print(err, file=sys.stderr)
                return 2
            records = [rs.snapshot_record(*r) for r in rs.collect(cfg, load_prompts(a.prompts or rs.PROMPTS_PATH))]
            source = f"fresh run, config {rs.config_hash(cfg)}"
        else:
            records = load_records(a.snapshots)
            source = os.path.relpath(a.snapshots, HERE) if os.path.abspath(a.snapshots).startswith(HERE) \
                else a.snapshots
    except FileNotFoundError as e:
        print(f'{e.filename} not found: run "python run_snapshots.py" first', file=sys.stderr)
        return 2
    except Exception as e:                      # LLMUnavailable, CliError, bad JSON: one line, no traceback
        print(str(e), file=sys.stderr)
        return 2
    md = to_markdown(records, source.replace("\\", "/"))
    os.makedirs(os.path.dirname(os.path.abspath(a.output)), exist_ok=True)
    with open(a.output, "w", encoding="utf-8", newline="\n") as f:
        f.write(md)
    c = score(records)["all"]
    print(f"correct without RAG {c['without']}/{c['n']} | with RAG {c['with']}/{c['n']} | "
          f"abstained {c['abstained']}", file=sys.stderr)
    print(f"wrote {a.output}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    from rag_cli import ensure_utf8_output
    ensure_utf8_output()
    sys.exit(main())

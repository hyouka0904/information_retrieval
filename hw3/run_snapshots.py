"""Graded snapshots: every eval prompt answered without and with RAG, saved as Markdown and JSON lines.

    python run_snapshots.py                                   # prompts/eval_prompts.jsonl -> results/snapshots.md/.jsonl
    python run_snapshots.py --model llama3.1:8b -o results/snapshots_llama.md
    python run_snapshots.py --retriever hybrid                # once F2 exists

snapshots.md is what goes into the submission (slide 10: "snapshots of prompts and responses"). snapshots.jsonl holds
the same answers for evaluate_answers.py, so they are scored without calling the LLM again. The header records the
model, retriever, a hash of the answer-affecting settings and the date, so two runs can be told apart.

Owner: 鄧存正 (Track B, Task B4).
"""
import argparse
import dataclasses
import datetime
import hashlib
import json
import os
import sys
from typing import List, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from evaluate_retrieval import load_prompts  # noqa: E402
from rag.config import load_config  # noqa: E402
from rag.pipeline import RagAnswer  # noqa: E402
from rag.registry import RETRIEVERS, available_retrievers  # noqa: E402
from rag.types import LLMUnavailable  # noqa: E402
from rag_cli import CliError, make_pipeline, render_md  # noqa: E402

PROMPTS_PATH = os.path.join(HERE, "prompts", "eval_prompts.jsonl")
OUT_MD = os.path.join(HERE, "results", "snapshots.md")


def config_hash(cfg: dict) -> str:
    """First 12 hex chars of the SHA-256 of the settings that change answers (not index_dir, llm.host, timeouts)."""
    llm = {k: v for k, v in cfg["llm"].items() if k not in ("host", "timeout_s")}
    keep = {"retriever": cfg["retriever"], "top_k": cfg["top_k"], "context_char_budget": cfg["context_char_budget"],
            "llm": llm, cfg["retriever"]: cfg.get(cfg["retriever"], {})}
    return hashlib.sha256(json.dumps(keep, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]


def _answer_dict(a: RagAnswer) -> dict:
    d = {"response": a.response, "seconds": round(a.seconds, 3)}
    if a.mode != "none":
        d.update(note=a.note, retrieve_seconds=round(a.retrieve_seconds, 4),
                 passages=[{**dataclasses.asdict(p), "highlights": list(p.highlights)} for p in a.passages])
    return d


def snapshot_record(p: dict, without: RagAnswer, with_rag: RagAnswer) -> dict:
    """One JSON line: the eval prompt's fields plus both answers (passages exactly as sent to the LLM)."""
    return {"id": p["id"], "type": p["type"], "lang": p["lang"], "prompt": p["prompt"],
            "expected_docs": p["expected_docs"], "expected_answer": p["expected_answer"],
            "model": with_rag.model, "retriever": with_rag.mode,
            "without_rag": _answer_dict(without), "with_rag": _answer_dict(with_rag)}


def render_section(p: dict, without: RagAnswer, with_rag: RagAnswer) -> str:
    body = render_md(p["id"], p["prompt"], [without, with_rag], show_prompt=False)
    head, rest = body.split("\n\n", 1)
    meta = (f"*{p['type']} · {p['lang']} · expected: {' / '.join(p['expected_answer'])} "
            f"(doc {', '.join(map(str, p['expected_docs']))})*")
    return f"{head}\n\n{meta}\n\n{rest}"


def header(cfg: dict, prompts_path: str, n: int) -> str:
    shown = os.path.relpath(prompts_path, HERE) if os.path.abspath(prompts_path).startswith(HERE) else prompts_path
    shown = shown.replace("\\", "/")
    llm = cfg["llm"]
    return (f"# RAG snapshots\n\n"
            f"- model `{llm['model']}` · retriever `{cfg['retriever']}` · config `{config_hash(cfg)}` · "
            f"date {datetime.datetime.now():%Y-%m-%d %H:%M}\n"
            f"- prompts: `{shown}` ({n}); top_k {cfg['top_k']}, context_char_budget {cfg['context_char_budget']}, "
            f"num_ctx {llm['num_ctx']}, temperature {llm['temperature']}, seed {llm['seed']}\n"
            f"- each prompt is sent to the same model twice: with no documents, then with the retrieved passages "
            f"numbered [1], [2], …\n")


def collect(cfg: dict, prompts: List[dict], progress=True):
    """[(prompt dict, without, with)] for every prompt, from one pipeline (the index is opened once)."""
    pipe = make_pipeline(cfg)
    out = []
    try:
        for i, p in enumerate(prompts, 1):
            without, with_rag = pipe.compare(p["prompt"])
            out.append((p, without, with_rag))
            if progress:
                print(f"[{i}/{len(prompts)}] {p['id']}: without {without.seconds:.1f}s | with {with_rag.seconds:.1f}s "
                      f"({len(with_rag.passages)} passages)", file=sys.stderr, flush=True)
    finally:
        pipe.close()
    return out


def apply_overrides(cfg: dict, retriever: Optional[str], model: Optional[str]) -> Optional[str]:
    """Set --retriever / --model in cfg; return an error message if the retriever cannot be built."""
    if retriever:
        cfg["retriever"] = retriever
    if model:
        cfg["llm"]["model"] = model
    avail = available_retrievers(cfg)
    if cfg["retriever"] not in avail:
        return f'retriever "{cfg["retriever"]}" is not built yet; available: {", ".join(avail) or "none"}'
    return None


def _write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("-p", "--prompts", default=PROMPTS_PATH)
    ap.add_argument("-o", "--output", default=OUT_MD, help="Markdown snapshots (default results/snapshots.md)")
    ap.add_argument("--jsonl", help="JSON-lines answers (default: --output with .jsonl)")
    ap.add_argument("--retriever", choices=list(RETRIEVERS), help="retrieval method (default: rag_config.json)")
    ap.add_argument("--model", help="Ollama chat model (default: rag_config.json)")
    ap.add_argument("--config", default=None)
    a = ap.parse_args(argv)
    cfg = load_config(a.config)
    err = apply_overrides(cfg, a.retriever, a.model)
    if err:
        print(err, file=sys.stderr)
        return 2
    jsonl = a.jsonl or os.path.splitext(a.output)[0] + ".jsonl"
    try:
        prompts = load_prompts(a.prompts)
        print(f"model {cfg['llm']['model']} | retriever {cfg['retriever']} | config {config_hash(cfg)} | "
              f"{len(prompts)} prompts", file=sys.stderr)
        results = collect(cfg, prompts)
    except (LLMUnavailable, CliError, NotImplementedError) as e:
        print(str(e), file=sys.stderr)
        return 2
    except (OSError, ValueError) as e:
        print(f"cannot read prompts: {e}", file=sys.stderr)
        return 2
    md = [header(cfg, a.prompts, len(results))] + [render_section(*r) for r in results]
    _write(a.output, "\n".join(md))
    _write(jsonl, "".join(json.dumps(snapshot_record(*r), ensure_ascii=False) + "\n" for r in results))
    print(f"wrote {a.output} and {jsonl} ({len(results)} prompts)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace") if not stream.isatty() else None
        except (AttributeError, ValueError):
            pass
    sys.exit(main())

"""HW3 RAG command line: answer a prompt with and without RAG.

    python rag_cli.py                                   # interactive: prompt> ... (exit / quit / Ctrl-Z ends)
    python rag_cli.py "What is the project codename for 115598063?"
    python rag_cli.py -f prompts.txt -o out.md          # batch: one prompt per line, or a .jsonl with "prompt"

By default every answer is shown twice, from the same model and settings: Without RAG / With RAG (<retriever>).
Settings and timings go to stderr; results go to stdout or -o.

Owner: 鄧存正 (Track B, Task B3).
"""
import argparse
import datetime
import json
import os
import sys
from typing import List, Optional, Tuple

# Put this script's folder on sys.path so `import rag` works under
# `python -I` / `-P` or when this file is imported by another script.
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# Must import after the sys.path change above (hence suppress the E402 warning).
from rag.config import load_config  # noqa: E402
from rag.pipeline import RagAnswer, RagPipeline  # noqa: E402
from rag.prompting import format_sources, format_sources_md  # noqa: E402
from rag.registry import RETRIEVERS, available_retrievers  # noqa: E402
from rag.types import LLMUnavailable  # noqa: E402

EXIT_WORDS = {"exit", "quit", ":q"}


class CliError(Exception):
    """A setup problem with a one-line fix; printed without a traceback, exit code 2."""


def make_pipeline(cfg: dict) -> RagPipeline:
    if not os.path.exists(os.path.join(cfg["index_dir"], "meta.json")):
        raise CliError(f'no index in {cfg["index_dir"]}: build it with "python rebuild_index.py"')
    return RagPipeline(cfg)


def positive_int(text: str) -> int:
    try:
        n = int(text)
    except ValueError:
        n = 0
    if n < 1:
        raise argparse.ArgumentTypeError(f"must be a positive integer, got {text!r}")
    return n


def ensure_utf8_output(streams=None) -> None:
    """Write UTF-8 whenever a stream is not UTF-8 already (answers and sources may be Chinese). A redirect such as
    `> out.txt` or `> NUL` on Windows can get the ANSI code page (cp950), and NUL may even report itself as a tty,
    so the encoding is checked rather than isatty()."""
    for s in streams if streams is not None else (sys.stdout, sys.stderr):
        enc = (getattr(s, "encoding", "") or "").lower().replace("-", "").replace("_", "")
        if enc != "utf8":
            try:
                s.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, ValueError):
                pass


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python rag_cli.py", description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("prompt", nargs="*", help="prompt to answer once (omit for the interactive prompt)")
    ap.add_argument("-f", "--file", help="batch mode: one prompt per line (# comments, blank lines skipped), "
                                         'or a .jsonl file with a "prompt" field per line')
    ap.add_argument("-o", "--output", help="write results to this Markdown file instead of the screen")
    ap.add_argument("--retriever", choices=list(RETRIEVERS), help="retrieval method (default: rag_config.json)")
    ap.add_argument("--no-compare", action="store_true", help="show only the answer with RAG")
    ap.add_argument("-k", "--top-k", type=positive_int, help="passages put into the final prompt (default: rag_config.json)")
    ap.add_argument("--model", help="Ollama chat model, e.g. llama3.1:8b (default: rag_config.json)")
    ap.add_argument("--show-prompt", action="store_true", help="also print the final prompt sent to the LLM")
    ap.add_argument("--config", help="config file (default: rag_config.json next to this script)")
    return ap


def read_prompts(path: str) -> List[Tuple[str, str]]:
    """(id, prompt) pairs from a text file or a .jsonl file; CliError naming the line for anything unusable."""
    out = []
    name = os.path.basename(path)
    try:
        with open(path, encoding="utf-8-sig") as f:     # BOM tolerated
            lines = f.read().splitlines()
    except OSError as e:
        raise CliError(f"cannot read {path}: {e.strerror or e}") from None
    except UnicodeDecodeError:
        raise CliError(f"cannot read {path}: not UTF-8 text") from None
    for n, line in enumerate(lines, 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if path.lower().endswith(".jsonl"):
            try:
                rec = json.loads(line)
            except json.JSONDecodeError as e:
                raise CliError(f"{name}:{n}: not valid JSON ({e.msg})") from None
            if not isinstance(rec, dict) or not isinstance(rec.get("prompt"), str):
                raise CliError(f'{name}:{n}: no "prompt" text field')
            if not rec["prompt"].strip():
                raise CliError(f"{name}:{n}: empty prompt")
            out.append((str(rec.get("id", len(out) + 1)), rec["prompt"].strip()))
        else:
            out.append((str(len(out) + 1), line))
    return out


def open_output(path: str):
    """Open -o for writing before anything is answered, so a bad path costs nothing."""
    try:
        return open(path, "w", encoding="utf-8", newline="\n")
    except OSError as e:
        raise CliError(f"cannot write {path}: {e.strerror or e}") from None


# ---------- rendering ----------

def _messages_text(messages: List[dict]) -> str:
    return "\n\n".join(f"[{m['role']}]\n{m['content']}" for m in messages)


def render_text(answers: List[RagAnswer], show_prompt: bool) -> str:
    parts = []
    for a in answers:
        if a.mode == "none":
            parts.append(f"=== Without RAG ===\n{a.response}")
        else:
            body = f"=== With RAG ({a.mode}) ===\n"
            if a.note:
                body += f"({a.note})\n"
            body += f"Sources:\n{format_sources(a.passages)}\n\nAnswer:\n{a.response}"
            parts.append(body)
        if show_prompt:
            label = "without RAG" if a.mode == "none" else "with RAG"
            parts.append(f"--- Final prompt ({label}) ---\n{_messages_text(a.messages)}\n--- end of prompt ---")
    return "\n\n".join(parts) + "\n"


def render_md(qid: str, prompt: str, answers: List[RagAnswer], show_prompt: bool) -> str:
    out = [f"## {qid}. {prompt}", ""]
    for a in answers:
        if a.mode == "none":
            out += ["### Without RAG", "", a.response, ""]
        else:
            out += [f"### With RAG ({a.mode})", ""]
            if a.note:
                out += [f"*{a.note}*", ""]
            out += ["**Sources**", "", format_sources_md(a.passages), "", "**Answer**", "", a.response, ""]
        timing = f"{a.seconds:.1f}s" + (f", retrieval {a.retrieve_seconds:.3f}s" if a.mode != "none" else "")
        out += [f"<sub>{a.model} · {timing}</sub>", ""]
        if show_prompt:
            out += ["<details><summary>Final prompt</summary>", "", "```text", _messages_text(a.messages), "```",
                    "", "</details>", ""]
    return "\n".join(out) + "\n"


def _timings(answers: List[RagAnswer]) -> str:
    bits = []
    for a in answers:
        if a.mode == "none":
            bits.append(f"without RAG {a.seconds:.1f}s")
        else:
            bits.append(f"with RAG {a.seconds:.1f}s (retrieval {a.retrieve_seconds:.3f}s, {len(a.passages)} passages)")
    return "[" + " | ".join(bits) + "]"


# ---------- main ----------

def run(pipe, prompt: str, compare: bool) -> List[RagAnswer]:
    return list(pipe.compare(prompt)) if compare else [pipe.answer(prompt, use_rag=True)]


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        cfg = load_config(args.config)
    except (OSError, ValueError) as e:
        print(f"cannot load config: {e}", file=sys.stderr)
        return 2

    if args.retriever:
        cfg["retriever"] = args.retriever
    if args.top_k is not None:
        cfg["top_k"] = args.top_k
    if args.model:
        cfg["llm"]["model"] = args.model
    if cfg["retriever"] not in available_retrievers(cfg):
        print(f'retriever "{cfg["retriever"]}" is not built yet; available: '
              f'{", ".join(available_retrievers(cfg)) or "none"}', file=sys.stderr)
        return 2
    compare = not args.no_compare
    print(f"model {cfg['llm']['model']} | retriever {cfg['retriever']} | top_k {cfg['top_k']} | "
          f"num_ctx {cfg['llm']['num_ctx']} | temperature {cfg['llm']['temperature']} | seed {cfg['llm']['seed']}",
          file=sys.stderr)

    pipe = out = None
    try:
        # everything the user typed is checked before the index is opened or the LLM is asked
        prompts: Optional[List[Tuple[str, str]]] = None
        if args.file:
            prompts = read_prompts(args.file)
        elif args.prompt:
            text = " ".join(args.prompt).strip()
            if not text:
                raise CliError("empty prompt: give a question or a token, e.g. 115598063")
            prompts = [("1", text)]
        if args.output and prompts is not None:
            out = open_output(args.output)
        pipe = make_pipeline(cfg)
        if prompts is None:
            return interactive(pipe, compare, args.show_prompt)

        if out:                                  # written as it goes: a later failure keeps the answers so far
            out.write(f"# RAG answers\n\nmodel `{cfg['llm']['model']}` · retriever `{cfg['retriever']}` · "
                      f"top_k {cfg['top_k']} · {datetime.datetime.now():%Y-%m-%d %H:%M}\n")
            out.flush()
        for qid, prompt in prompts:
            answers = run(pipe, prompt, compare)
            print(f"{qid}: {_timings(answers)}", file=sys.stderr)
            if out:
                out.write("\n" + render_md(qid, prompt, answers, args.show_prompt))
                out.flush()
            else:
                print(f"prompt> {prompt}\n\n{render_text(answers, args.show_prompt)}", flush=True)
        if out:
            print(f"wrote {args.output} ({len(prompts)} prompts)", file=sys.stderr)
        return 0
    except (LLMUnavailable, CliError, NotImplementedError) as e:
        print(str(e), file=sys.stderr)
        return 2
    except OSError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    finally:
        if out is not None:
            out.close()
        if pipe is not None:
            pipe.close()


def interactive(pipe, compare: bool, show_prompt: bool) -> int:
    print('type a prompt; "exit" to quit', file=sys.stderr)
    while True:
        try:
            prompt = input("prompt> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not prompt:
            continue
        if prompt.lower() in EXIT_WORDS:
            return 0
        try:
            answers = run(pipe, prompt, compare)
        except LLMUnavailable as e:               # e.g. Ollama stopped or timed out: report, keep the session
            print(f"{e}; the next prompt will try again", file=sys.stderr)
            continue
        except KeyboardInterrupt:                 # Ctrl-C while waiting for the model cancels this prompt only
            print("(cancelled)", file=sys.stderr)
            continue
        print(render_text(answers, show_prompt), flush=True)
        print(_timings(answers), file=sys.stderr)


if __name__ == "__main__":
    ensure_utf8_output()
    sys.exit(main())

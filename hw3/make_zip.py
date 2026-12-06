"""Build the submission: dist/team27_hw3.zip, one file of at most 64 MB, with the index ready to use (no WARC needed).

    python make_zip.py                    # check, pack and zip; prints the size, exit 1 above the limit
    python make_zip.py --pdf              # first render README_onepage.md -> README.pdf (needs `pip install
                                          #   markdown` and Edge or Chrome; only for whoever edits the doc)

What goes in, under the top folder team27_hw3/:
  - source: every *.py (HW1/HW2 code unchanged, rag/, tests/), rag_config.json, requirements.txt, pytest.ini,
    special_tokens*.json, canonical_index.json, prompts/, nltk_data/corpora/stopwords.zip
  - output: results/*.md, results/*.jsonl, results/screenshots/*.png
  - docs: README.md, README.pdf (the one-page doc)
  - index: output/meta.json, postings.delta.xz + postings.pack.json (HW2 pack_index.py), and the tables the RAG path
    reads as output/<name>.xz + packed.json (rag/packing.py restores them on first use)
Left out: planning notes, logs, the WARCs, .venv, and index files that are rebuilt from postings on first use
(tf_index.*, kgram.*) or only serve HW2 bonus options (champions*, cluster_*, doc_stats: `python prep_extra.py`).

Owner: 鄧存正 (Track B, Task B5).
"""
import argparse
import fnmatch
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from typing import Iterable, List, Optional, Sequence

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from rag.packing import MANIFEST, pack_tables, sha256_file  # noqa: E402

TOP = "team27_hw3"
LIMIT_BYTES = 64 * 1000 * 1000            # the upload limit, read as decimal MB to be safe
INCLUDE = ["*.py", "rag/*.py", "tests/*.py", "prompts/*.jsonl", "results/*.md", "results/*.jsonl",
           "results/screenshots/*.png", "nltk_data/corpora/stopwords.zip",
           "rag_config.json", "requirements.txt", "pytest.ini", "special_tokens.json", "special_tokens.lock.json",
           "canonical_index.json", "queries.txt", "queries_webtrack.txt", "README.md", "README.pdf"]
EXCLUDE = ["*/__pycache__/*", ".venv/*", "dist/*", "output/*"]
REQUIRED = ["README.md", "README.pdf", "rag_config.json", "requirements.txt", "rag_cli.py", "rag/pipeline.py",
            "results/snapshots.md", "results/answers.md", "results/retrieval.md", "special_tokens.lock.json"]
INDEX_PLAIN = ["meta.json", "postings.delta.xz", "postings.pack.json"]
INDEX_XZ = ["doc_text.tsv", "offsets.tsv", "doc_ids.tsv", "doc_norms.tsv", "doc_lengths.tsv", "dictionary.txt",
            "surface_vocab.tsv"]
STORED = (".xz", ".zip", ".png", ".pdf")  # already compressed


class PackageError(Exception):
    """Something the submission must not ship with; printed as one line, exit 1."""


def select_files(root: str) -> List[str]:
    """Relative POSIX paths of the source/doc/result files to ship, sorted."""
    out = set()
    for pat in INCLUDE:
        for p in glob.glob(os.path.join(root, pat)):
            if os.path.isfile(p):
                rel = os.path.relpath(p, root).replace(os.sep, "/")
                if not any(fnmatch.fnmatch(rel, x) or fnmatch.fnmatch("/" + rel, x) for x in EXCLUDE):
                    out.add(rel)
    return sorted(out)


def ensure_postings_packed(index_dir: str, log=sys.stderr) -> None:
    """(Re)run HW2 pack_index.pack() unless postings.pack.json already describes the current postings.txt.
    A stale postings.delta.xz next to new offsets.tsv would restore fine and then give wrong results everywhere."""
    src = os.path.join(index_dir, "postings.txt")
    man = os.path.join(index_dir, "postings.pack.json")
    if os.path.exists(man) and os.path.exists(os.path.join(index_dir, "postings.delta.xz")):
        with open(man, encoding="utf-8") as f:
            info = json.load(f)
        if not os.path.exists(src):
            return                          # only the packed form exists (an unzipped submission)
        if info.get("postings_bytes") == os.path.getsize(src) and info.get("sha256") == sha256_file(src):
            return
    if not os.path.exists(src):
        raise PackageError(f"{src} not found: build the index with \"python rebuild_index.py\"")
    import pack_index
    if log is not None:
        print("packing postings.txt -> postings.delta.xz (about 2 minutes) ...", file=log, flush=True)
    info = pack_index.pack(index_dir)
    if log is not None:
        print(f"packed postings: {info['postings_bytes']:,} -> {info['packed_bytes']:,} bytes", file=log)


def _add(zf: zipfile.ZipFile, src: str, arc: str) -> None:
    kind = zipfile.ZIP_STORED if arc.lower().endswith(STORED) else zipfile.ZIP_DEFLATED
    zf.write(src, arc, compress_type=kind, compresslevel=None if kind == zipfile.ZIP_STORED else 9)


def build(root: str, index_dir: str, out_path: str, cache_dir: str, index_xz: Sequence[str] = INDEX_XZ,
          limit: int = LIMIT_BYTES, log=sys.stderr) -> int:
    """Write the zip and return its size in bytes; PackageError if a required file is missing or it is too big."""
    files = select_files(root)
    missing = [r for r in REQUIRED if r not in files]
    if missing:
        raise PackageError(f"missing: {', '.join(missing)}")
    for name in ["meta.json"] + list(index_xz):
        if not os.path.exists(os.path.join(index_dir, name)):
            raise PackageError(f"{os.path.join(index_dir, name)} not found: run \"python rebuild_index.py\"")
    ensure_postings_packed(index_dir, log=log)
    manifest = pack_tables(index_dir, index_xz, cache_dir, log=log)

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    tmp = out_path + ".tmp"
    with zipfile.ZipFile(tmp, "w") as zf:
        for rel in files:
            _add(zf, os.path.join(root, rel), f"{TOP}/{rel}")
        for name in INDEX_PLAIN:
            _add(zf, os.path.join(index_dir, name), f"{TOP}/output/{name}")
        for name in manifest:
            _add(zf, os.path.join(cache_dir, name + ".xz"), f"{TOP}/output/{name}.xz")
        _add(zf, os.path.join(cache_dir, MANIFEST), f"{TOP}/output/{MANIFEST}")
    size = os.path.getsize(tmp)
    if size > limit:
        os.remove(tmp)
        raise PackageError(f"zip would be {size / 1e6:.1f} MB, over the {limit / 1e6:.0f} MB limit")
    os.replace(tmp, out_path)
    with zipfile.ZipFile(out_path) as zf:
        bad = zf.testzip()
        if bad:
            raise PackageError(f"{out_path}: CRC error in {bad}")
    return size


# ---------- README_onepage.md -> README.pdf ----------

PDF_CSS = """
@page { size: A4; margin: 11mm 13mm; }
body { font-family: "Microsoft JhengHei", "Noto Sans CJK TC", "PingFang TC", sans-serif; font-size: 9.1pt;
       line-height: 1.38; color: #111; }
h1 { font-size: 13.5pt; margin: 0 0 3pt; }
h2 { font-size: 10.6pt; margin: 7pt 0 2pt; border-bottom: 1px solid #999; padding-bottom: 1pt; }
p { margin: 2pt 0; }
ul { margin: 1pt 0 2pt; padding-left: 15pt; }
li { margin: 0.6pt 0; }
table { border-collapse: collapse; margin: 2pt 0; font-size: 8.6pt; }
th, td { border: 1px solid #999; padding: 1pt 5pt; text-align: left; vertical-align: top; }
th:nth-child(-n+2), td:nth-child(-n+2) { white-space: nowrap; }
code { font-family: Consolas, monospace; font-size: 8.4pt; background: #f2f2f2; padding: 0 1.5pt; }
"""


def _browser() -> Optional[str]:
    for p in (shutil.which("msedge"), shutil.which("chrome"), shutil.which("google-chrome"),
              shutil.which("chromium"), r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe"):
        if p and os.path.exists(p):
            return p
    return None


def render_pdf(md_path: str, pdf_path: str) -> None:
    try:
        import markdown
    except ImportError:
        raise PackageError('--pdf needs the markdown package: "pip install markdown"') from None
    browser = _browser()
    if not browser:
        raise PackageError("--pdf needs Microsoft Edge or Google Chrome")
    with open(md_path, encoding="utf-8") as f:
        body = markdown.markdown(f.read(), extensions=["tables"])
    html = f'<!doctype html><html><head><meta charset="utf-8"><style>{PDF_CSS}</style></head><body>{body}</body></html>'
    with tempfile.TemporaryDirectory() as d:
        page = os.path.join(d, "onepage.html")
        with open(page, "w", encoding="utf-8") as f:
            f.write(html)
        subprocess.run([browser, "--headless", "--disable-gpu", "--no-pdf-header-footer",
                        f"--print-to-pdf={os.path.abspath(pdf_path)}", "file:///" + page.replace(os.sep, "/")],
                       check=True, capture_output=True, timeout=120)


def main(argv: Optional[Iterable[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("-o", "--output", default=os.path.join(HERE, "dist", f"{TOP}.zip"))
    ap.add_argument("--index-dir", default=os.path.join(HERE, "output"))
    ap.add_argument("--pdf", action="store_true", help="render README_onepage.md to README.pdf first")
    a = ap.parse_args(argv)
    try:
        if a.pdf:
            render_pdf(os.path.join(HERE, "README_onepage.md"), os.path.join(HERE, "README.pdf"))
            print("wrote README.pdf", file=sys.stderr)
        size = build(HERE, a.index_dir, a.output, os.path.join(HERE, "dist", "packed"))
    except PackageError as e:
        print(str(e), file=sys.stderr)
        return 1
    print(f"wrote {a.output}: {size:,} bytes ({size / 1e6:.1f} MB of {LIMIT_BYTES / 1e6:.0f} MB)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())

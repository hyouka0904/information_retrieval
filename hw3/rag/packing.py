"""xz-packed index tables for the 64 MB submission: pack (make_zip.py) and restore on first use.

The zip carries output/<name>.xz for the big tables (doc_text.tsv alone is 145 MB) and output/packed.json with each
original's size and SHA-256. ensure_unpacked() restores every missing table, verifies it and only then gives it its
final name, so a broken restore never leaves a half-written file. postings.txt is not handled here: HW2's
pack_index.py ships it as postings.delta.xz and IndexReader restores it by itself.

    python -m rag.packing                 # restore now (rag_cli.py, run_snapshots.py and the tests also do it)

Owner: 鄧存正 (Track B, Task B5).
"""
import hashlib
import json
import lzma
import os
import sys
import time
from typing import Dict, Iterable, Optional

MANIFEST = "packed.json"
STDERR = "stderr"      # default log: sys.stderr as it is at call time (pytest swaps it)
CHUNK = 1 << 20


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def pack_tables(src_dir: str, names: Iterable[str], out_dir: str, preset: int = 9, log=STDERR) -> Dict[str, dict]:
    """xz-compress src_dir/<name> into out_dir/<name>.xz and write out_dir/packed.json.
    A table whose size and SHA-256 match the existing manifest entry is reused, not compressed again."""
    log = sys.stderr if log == STDERR else log
    os.makedirs(out_dir, exist_ok=True)
    man_path = os.path.join(out_dir, MANIFEST)
    old = {}
    if os.path.exists(man_path):
        with open(man_path, encoding="utf-8") as f:
            old = json.load(f)
    manifest = {}
    for name in names:
        src = os.path.join(src_dir, name)
        dst = os.path.join(out_dir, name + ".xz")
        entry = {"bytes": os.path.getsize(src), "sha256": sha256_file(src)}
        prev = old.get(name, {})
        if os.path.exists(dst) and prev.get("bytes") == entry["bytes"] and prev.get("sha256") == entry["sha256"] \
                and prev.get("xz_bytes") == os.path.getsize(dst):
            manifest[name] = prev
            continue
        t0 = time.time()
        tmp = dst + ".tmp"
        with open(src, "rb") as fin, lzma.open(tmp, "wb", preset=preset) as fout:
            for block in iter(lambda: fin.read(CHUNK), b""):
                fout.write(block)
        os.replace(tmp, dst)
        entry["xz_bytes"] = os.path.getsize(dst)
        manifest[name] = entry
        if log is not None:
            print(f"packed {name}: {entry['bytes']:,} -> {entry['xz_bytes']:,} bytes ({time.time() - t0:.0f}s)",
                  file=log, flush=True)
    with open(man_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")
    return manifest


def unpack_one(index_dir: str, name: str, entry: dict) -> None:
    """index_dir/<name>.xz -> index_dir/<name>, verified against `entry` before it gets its final name."""
    target = os.path.join(index_dir, name)
    tmp = target + ".tmp"
    h = hashlib.sha256()
    size = 0
    with lzma.open(target + ".xz", "rb") as fin, open(tmp, "wb") as fout:
        for block in iter(lambda: fin.read(CHUNK), b""):
            h.update(block)
            size += len(block)
            fout.write(block)
    if size != entry["bytes"] or h.hexdigest() != entry["sha256"]:
        os.remove(tmp)
        raise RuntimeError(f"{name}.xz did not restore to the packed {name} (size or SHA-256 mismatch)")
    os.replace(tmp, target)


def ensure_unpacked(index_dir: str, log=STDERR) -> int:
    """Restore every table listed in index_dir/packed.json that is missing; return how many were restored.
    Without a manifest (a locally built index) this does nothing."""
    log = sys.stderr if log == STDERR else log
    man_path = os.path.join(index_dir, MANIFEST)
    if not os.path.exists(man_path):
        return 0
    with open(man_path, encoding="utf-8") as f:
        manifest = json.load(f)
    todo = [n for n in manifest if not os.path.exists(os.path.join(index_dir, n))
            and os.path.exists(os.path.join(index_dir, n + ".xz"))]
    if todo and log is not None:
        print(f"# first run: restoring {', '.join(todo)} from .xz (one time, about 10 seconds) ...",
              file=log, flush=True)
    t0 = time.time()
    for n in todo:
        unpack_one(index_dir, n, manifest[n])
    if todo and log is not None:
        print(f"# restored {len(todo)} files, SHA-256 verified ({time.time() - t0:.0f}s)", file=log, flush=True)
    return len(todo)


def main(argv: Optional[list] = None) -> int:
    from rag.config import load_config
    cfg = load_config()
    index_dir = (argv or sys.argv[1:] or [cfg["index_dir"]])[0]
    n = ensure_unpacked(index_dir)
    if n == 0:
        print(f"nothing to restore in {index_dir}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())

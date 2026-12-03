"""Task B5: rag/packing.py and make_zip.py."""
import hashlib
import json
import os
import zipfile

import pytest

import make_zip
from rag import packing


def _write(path, data: bytes):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


# ---------- rag/packing.py ----------

def test_pack_unpack_roundtrip(tmp_path, capsys):
    src, out = tmp_path / "idx", tmp_path / "packed"
    a, b = "title\tbody " * 5000, "1\t2\n" * 3000
    _write(str(src / "doc_text.tsv"), a.encode())
    _write(str(src / "offsets.tsv"), b.encode())
    man = packing.pack_tables(str(src), ["doc_text.tsv", "offsets.tsv"], str(out), log=None)
    assert man["doc_text.tsv"]["sha256"] == hashlib.sha256(a.encode()).hexdigest()
    assert man["doc_text.tsv"]["xz_bytes"] < len(a)
    # an unzipped submission: only the .xz files and the manifest
    os.remove(src / "doc_text.tsv")
    os.remove(src / "offsets.tsv")
    for name in ("doc_text.tsv.xz", "offsets.tsv.xz", packing.MANIFEST):
        os.replace(out / name, src / name)
    assert packing.ensure_unpacked(str(src)) == 2
    assert (src / "doc_text.tsv").read_bytes() == a.encode()
    assert "first run" in capsys.readouterr().err
    assert packing.ensure_unpacked(str(src)) == 0          # second run: nothing to do, no message
    assert capsys.readouterr().err == ""


def test_pack_reuses_unchanged_tables(tmp_path):
    src, out = tmp_path / "idx", tmp_path / "packed"
    _write(str(src / "t.tsv"), b"x" * 1000)
    packing.pack_tables(str(src), ["t.tsv"], str(out), log=None)
    mtime = os.path.getmtime(out / "t.tsv.xz")
    os.utime(out / "t.tsv.xz", (mtime - 100, mtime - 100))
    packing.pack_tables(str(src), ["t.tsv"], str(out), log=None)
    assert os.path.getmtime(out / "t.tsv.xz") == mtime - 100   # not compressed again
    _write(str(src / "t.tsv"), b"y" * 1000)
    man = packing.pack_tables(str(src), ["t.tsv"], str(out), log=None)
    assert man["t.tsv"]["sha256"] == hashlib.sha256(b"y" * 1000).hexdigest()


def test_corrupt_table_detected(tmp_path):
    idx = tmp_path / "idx"
    _write(str(idx / "t.tsv"), b"abc" * 100)
    packing.pack_tables(str(idx), ["t.tsv"], str(idx), log=None)
    os.remove(idx / "t.tsv")
    man = json.loads((idx / packing.MANIFEST).read_text())
    man["t.tsv"]["sha256"] = "0" * 64
    (idx / packing.MANIFEST).write_text(json.dumps(man))
    with pytest.raises(RuntimeError, match="t.tsv.xz did not restore"):
        packing.ensure_unpacked(str(idx), log=None)
    assert sorted(os.listdir(idx)) == [packing.MANIFEST, "t.tsv.xz"]     # no half-written file left


def test_no_manifest_is_a_noop(tmp_path):
    assert packing.ensure_unpacked(str(tmp_path)) == 0


# ---------- make_zip.py ----------

def _fake_repo(root):
    for rel in make_zip.REQUIRED + ["hw1_indexer.py", "tests/test_x.py", "prompts/eval_prompts.jsonl",
                                    "nltk_data/corpora/stopwords.zip", "results/snapshots.jsonl"]:
        _write(os.path.join(root, rel), b"keep " + rel.encode())
    for rel in ["PLAN.md", "DEMO.md", "rebuild-windows.log", "07.warc.gz", ".venv/Lib/site.py",
                "rag/__pycache__/pipeline.cpython-312.pyc", "nltk_data/corpora/wordnet.zip", "dist/old.zip"]:
        _write(os.path.join(root, rel), b"drop")
    idx = os.path.join(root, "output")
    postings = b"term, 1: <1, 1: <0>>\n"
    _write(os.path.join(idx, "postings.txt"), postings)
    _write(os.path.join(idx, "postings.delta.xz"), b"packed")
    _write(os.path.join(idx, "postings.pack.json"), json.dumps(
        {"postings_bytes": len(postings), "sha256": hashlib.sha256(postings).hexdigest()}).encode())
    _write(os.path.join(idx, "meta.json"), b"{}")
    _write(os.path.join(idx, "doc_text.tsv"), b"title\tbody\n" * 500)
    _write(os.path.join(idx, "champions.tsv"), b"bonus only")
    return idx


def test_select_files_keeps_code_and_results_only(tmp_path):
    _fake_repo(str(tmp_path))
    files = make_zip.select_files(str(tmp_path))
    for rel in ("rag_cli.py", "rag/pipeline.py", "tests/test_x.py", "results/snapshots.md", "README.pdf",
                "nltk_data/corpora/stopwords.zip", "prompts/eval_prompts.jsonl"):
        assert rel in files
    for rel in ("PLAN.md", "DEMO.md", "rebuild-windows.log", "07.warc.gz", "nltk_data/corpora/wordnet.zip"):
        assert rel not in files
    assert not any(f.startswith((".venv/", "dist/", "output/")) or "__pycache__" in f for f in files)


def test_build_zip_layout_and_restore(tmp_path):
    root = str(tmp_path / "repo")
    idx = _fake_repo(root)
    out = str(tmp_path / "team27_hw3.zip")
    size = make_zip.build(root, idx, out, str(tmp_path / "cache"), index_xz=["doc_text.tsv"], log=None)
    assert size == os.path.getsize(out)
    with zipfile.ZipFile(out) as zf:
        names = set(zf.namelist())
        assert all(n.startswith("team27_hw3/") for n in names)
        out_dir = {n for n in names if n.startswith("team27_hw3/output/")}
        assert out_dir == {f"team27_hw3/output/{n}" for n in
                           ("meta.json", "postings.delta.xz", "postings.pack.json", "doc_text.tsv.xz", "packed.json")}
        assert zf.getinfo("team27_hw3/output/doc_text.tsv.xz").compress_type == zipfile.ZIP_STORED
        assert zf.getinfo("team27_hw3/rag_cli.py").compress_type == zipfile.ZIP_DEFLATED
        zf.extractall(tmp_path / "unzipped")
    unz = tmp_path / "unzipped" / "team27_hw3" / "output"
    assert packing.ensure_unpacked(str(unz), log=None) == 1
    assert (unz / "doc_text.tsv").read_bytes() == b"title\tbody\n" * 500


def test_build_fails_over_limit(tmp_path):
    root = str(tmp_path / "repo")
    idx = _fake_repo(root)
    out = str(tmp_path / "z.zip")
    with pytest.raises(make_zip.PackageError, match="over the"):
        make_zip.build(root, idx, out, str(tmp_path / "cache"), index_xz=["doc_text.tsv"], limit=100, log=None)
    assert not os.path.exists(out) and not os.path.exists(out + ".tmp")


def test_build_fails_on_missing_required(tmp_path):
    root = str(tmp_path / "repo")
    idx = _fake_repo(root)
    os.remove(os.path.join(root, "README.pdf"))
    with pytest.raises(make_zip.PackageError, match="README.pdf"):
        make_zip.build(root, idx, str(tmp_path / "z.zip"), str(tmp_path / "cache"), index_xz=[], log=None)


def test_stale_postings_pack_is_rebuilt(tmp_path, monkeypatch):
    idx = _fake_repo(str(tmp_path))
    with open(os.path.join(idx, "postings.txt"), "ab") as f:
        f.write(b"new, 1: <2, 1: <0>>\n")
    called = []
    import pack_index
    monkeypatch.setattr(pack_index, "pack", lambda d: called.append(d) or {"postings_bytes": 1, "packed_bytes": 1})
    make_zip.ensure_postings_packed(idx, log=None)
    assert called == [idx]

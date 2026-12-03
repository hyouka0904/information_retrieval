"""Shared fixtures. Task 0 stub written on Track A's branch; owner 鄧存正 (Track B)."""
import os
import sys
import urllib.request

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import nltk  # noqa: E402

# bundled stopwords, needed before any test imports hw1_indexer
nltk.data.path.insert(0, os.path.join(ROOT, "nltk_data"))

from rag.config import load_config  # noqa: E402


@pytest.fixture(scope="session")
def cfg():
    return load_config()


def _ollama_up(host: str) -> bool:
    try:
        urllib.request.urlopen(f"{host}/api/tags", timeout=2)
        return True
    except Exception:
        return False


def pytest_collection_modifyitems(config, items):
    c = load_config()
    have_index = os.path.exists(os.path.join(c["index_dir"], "meta.json"))
    if have_index:                          # an unzipped submission: restore the .xz tables once
        from rag.packing import ensure_unpacked
        ensure_unpacked(c["index_dir"])
    have_llm = any("llm" in it.keywords for it in items) and _ollama_up(c["llm"]["host"])
    for it in items:
        if "index" in it.keywords and not have_index:
            it.add_marker(pytest.mark.skip(reason="no rebuilt index (output/meta.json missing)"))
        if "llm" in it.keywords and not have_llm:
            it.add_marker(pytest.mark.skip(reason="Ollama is not running"))

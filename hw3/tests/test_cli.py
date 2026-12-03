"""Task B3: rag_cli.py."""
import io
import json

import pytest

import rag_cli
from rag.pipeline import NO_HITS_NOTE, RagAnswer
from rag.prompting import build_messages, plain_messages
from rag.types import LLMUnavailable, Passage

P = Passage(doc_id=42, trec_id="clueweb09-en0000-07-00041", url="http://e.com/42", title="T42",
            text="the codename for 115598063 is AMBER-LYNX-3.", score=3.0, source="lexical",
            highlights=("115598063",))


class FakePipeline:
    def __init__(self, cfg, fail=None, hits=True):
        self.cfg, self.fail, self.hits = cfg, fail, hits
        self.asked = []

    def answer(self, prompt, use_rag):
        if self.fail:
            raise LLMUnavailable(self.fail)
        self.asked.append((prompt, use_rag))
        if not use_rag:
            return RagAnswer(prompt, "none", [], plain_messages(prompt), f"plain answer to {prompt}", 1.0,
                             model=self.cfg["llm"]["model"])
        if not self.hits:
            return RagAnswer(prompt, self.cfg["retriever"], [], plain_messages(prompt), "guess", 1.0,
                             note=NO_HITS_NOTE, model=self.cfg["llm"]["model"])
        return RagAnswer(prompt, self.cfg["retriever"], [P], build_messages(prompt, [P], 16000),
                         f"rag answer to {prompt} [1]", 2.0, retrieve_seconds=0.01, model=self.cfg["llm"]["model"])

    def compare(self, prompt):
        return self.answer(prompt, False), self.answer(prompt, True)

    def close(self):
        pass


@pytest.fixture
def fake(monkeypatch):
    made = []

    def factory(cfg, **kw):
        made.append(FakePipeline(cfg, **kw))
        return made[-1]
    monkeypatch.setattr(rag_cli, "make_pipeline", factory)
    return made


def test_compare_output_sections(fake, capsys):
    assert rag_cli.main(["What is the codename for 115598063?"]) == 0
    out = capsys.readouterr().out
    i_without = out.index("=== Without RAG ===")
    i_with = out.index("=== With RAG (lexical) ===")
    i_doc = out.index("Document ID# 42 (clueweb09-en0000-07-00041)")
    i_answer = out.index("rag answer to")
    assert i_without < out.index("plain answer to") < i_with < i_doc < i_answer
    assert "**115598063**" in out


def test_no_compare_prints_only_rag(fake, capsys):
    assert rag_cli.main(["--no-compare", "q"]) == 0
    out = capsys.readouterr().out
    assert "Without RAG" not in out and "=== With RAG (lexical) ===" in out
    assert fake[0].asked == [("q", True)]


def test_settings_go_to_stderr(fake, capsys):
    rag_cli.main(["-k", "3", "--model", "llama3.1:8b", "q"])
    cap = capsys.readouterr()
    assert fake[0].cfg["top_k"] == 3 and fake[0].cfg["llm"]["model"] == "llama3.1:8b"
    assert "llama3.1:8b" in cap.err and "top_k 3" in cap.err
    assert "llama3.1:8b" not in cap.out


def test_no_hits_note_shown(monkeypatch, capsys):
    monkeypatch.setattr(rag_cli, "make_pipeline", lambda cfg: FakePipeline(cfg, hits=False))
    rag_cli.main(["what is the"])
    assert NO_HITS_NOTE in capsys.readouterr().out


def test_show_prompt(fake, capsys):
    rag_cli.main(["--show-prompt", "q"])
    out = capsys.readouterr().out
    assert "Final prompt" in out and "Question: q" in out


def test_ollama_down_exit_code(monkeypatch, capsys):
    monkeypatch.setattr(rag_cli, "make_pipeline",
                        lambda cfg: FakePipeline(cfg, fail='Ollama is not running at http://x: start it with "ollama serve"'))
    assert rag_cli.main(["q"]) == 2
    err = capsys.readouterr().err
    lines = [l for l in err.splitlines() if "ollama serve" in l]
    assert len(lines) == 1 and "Traceback" not in err


def test_unbuilt_retriever_message(fake, capsys):
    assert rag_cli.main(["--retriever", "vector", "q"]) == 2
    assert 'retriever "vector" is not built yet' in capsys.readouterr().err
    assert fake == []


def test_unknown_retriever_rejected(fake, capsys):
    with pytest.raises(SystemExit) as e:
        rag_cli.main(["--retriever", "nope", "q"])
    assert e.value.code == 2


def test_missing_index_message(tmp_path, capsys):
    cfg_path = tmp_path / "cfg.json"
    cfg_path.write_text(json.dumps({"index_dir": str(tmp_path / "no_index")}), encoding="utf-8")
    assert rag_cli.main(["--config", str(cfg_path), "q"]) == 2
    err = capsys.readouterr().err
    assert "rebuild_index.py" in err and "Traceback" not in err


def test_batch_markdown(fake, tmp_path, capsys):
    src = tmp_path / "prompts.txt"
    src.write_text("first question\n\n# a comment\nsecond question\n", encoding="utf-8")
    dst = tmp_path / "out.md"
    assert rag_cli.main(["-f", str(src), "-o", str(dst)]) == 0
    md = dst.read_text(encoding="utf-8")
    assert md.count("\n## ") + md.startswith("## ") == 2
    assert "### Without RAG" in md and "### With RAG (lexical)" in md
    assert "Document ID# 42 (clueweb09-en0000-07-00041)" in md and "**115598063**" in md
    assert "wrote" in capsys.readouterr().err


def test_batch_reads_jsonl_prompts(fake, tmp_path, capsys):
    src = tmp_path / "p.jsonl"
    src.write_text(json.dumps({"id": "P01", "prompt": "115598063"}) + "\n", encoding="utf-8")
    assert rag_cli.main(["-f", str(src)]) == 0
    assert fake[0].asked[0][0] == "115598063"


def test_interactive_loop(fake, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO("first\n\nsecond\nexit\nnever\n"))
    assert rag_cli.main([]) == 0
    assert [q for q, _ in fake[0].asked] == ["first", "first", "second", "second"]
    assert len(fake) == 1                       # one pipeline (index opened once) for the session


# ---------- review fixes: bad input never gives a traceback ----------

class FlakyPipeline(FakePipeline):
    """Fails on the prompts in `bad` (an Ollama outage), answers the others."""

    def __init__(self, cfg, bad=()):
        super().__init__(cfg)
        self.bad = set(bad)

    def answer(self, prompt, use_rag):
        if prompt in self.bad:
            raise LLMUnavailable('Ollama is not running at http://x: start it with "ollama serve"')
        return super().answer(prompt, use_rag)


def _one_line_error(capsys, *needles):
    err = capsys.readouterr().err
    assert "Traceback" not in err
    for n in needles:
        assert n in err, err
    return err


def test_jsonl_bad_json_is_one_line_error(fake, tmp_path, capsys):
    src = tmp_path / "p.jsonl"
    src.write_text('{"prompt": "ok"}\n{bad json\n', encoding="utf-8")
    assert rag_cli.main(["-f", str(src)]) == 2
    _one_line_error(capsys, "p.jsonl:2", "not valid JSON")
    assert fake == []                                    # nothing was answered


def test_jsonl_missing_prompt_is_one_line_error(fake, tmp_path, capsys):
    src = tmp_path / "p.jsonl"
    src.write_text('{"id": "X1"}\n', encoding="utf-8")
    assert rag_cli.main(["-f", str(src)]) == 2
    _one_line_error(capsys, "p.jsonl:1", '"prompt"')


def test_jsonl_blank_prompt_rejected(fake, tmp_path, capsys):
    src = tmp_path / "p.jsonl"
    src.write_text('{"prompt": "   "}\n', encoding="utf-8")
    assert rag_cli.main(["-f", str(src)]) == 2
    _one_line_error(capsys, "p.jsonl:1", "empty prompt")


def test_missing_config_file_is_an_error(fake, tmp_path, capsys):
    assert rag_cli.main(["--config", str(tmp_path / "nope.json"), "q"]) == 2
    _one_line_error(capsys, "nope.json")
    assert fake == []


@pytest.mark.parametrize("k", ["0", "-3", "x"])
def test_top_k_must_be_a_positive_integer(fake, capsys, k):
    with pytest.raises(SystemExit) as e:
        rag_cli.main(["-k", k, "q"])
    assert e.value.code == 2 and "positive integer" in capsys.readouterr().err
    assert fake == []


def test_blank_prompt_rejected(fake, capsys):
    assert rag_cli.main(["   "]) == 2
    _one_line_error(capsys, "empty prompt")
    assert fake == []


def test_bad_output_folder_fails_before_answering(fake, tmp_path, capsys):
    out = tmp_path / "no_such_dir" / "out.md"
    assert rag_cli.main(["-o", str(out), "q"]) == 2
    err = _one_line_error(capsys, "cannot write", "out.md")
    assert "cannot read" not in err
    assert fake == []


def test_batch_output_kept_when_a_later_prompt_fails(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(rag_cli, "make_pipeline", lambda cfg: FlakyPipeline(cfg, bad={"second"}))
    src = tmp_path / "p.txt"
    src.write_text("first\nsecond\n", encoding="utf-8")
    dst = tmp_path / "out.md"
    assert rag_cli.main(["-f", str(src), "-o", str(dst)]) == 2
    md = dst.read_text(encoding="utf-8")
    assert "## 1. first" in md and "rag answer to first" in md and "second" not in md
    _one_line_error(capsys, "ollama serve")


def test_interactive_survives_an_llm_failure(monkeypatch, capsys):
    made = []
    monkeypatch.setattr(rag_cli, "make_pipeline", lambda cfg: made.append(FlakyPipeline(cfg, bad={"down"})) or made[-1])
    monkeypatch.setattr("sys.stdin", io.StringIO("down\nup\nexit\n"))
    assert rag_cli.main([]) == 0
    cap = capsys.readouterr()
    assert "ollama serve" in cap.err and "Traceback" not in cap.err
    assert "rag answer to up" in cap.out
    assert len(made) == 1


def test_utf8_output_when_stream_is_not_utf8():
    import io as _io
    raw = _io.BytesIO()
    stream = _io.TextIOWrapper(raw, encoding="cp950")
    rag_cli.ensure_utf8_output([stream])
    stream.write("阿拉斯加 Rika’s Roadhouse ✓")
    stream.flush()
    assert raw.getvalue().decode("utf-8") == "阿拉斯加 Rika’s Roadhouse ✓"

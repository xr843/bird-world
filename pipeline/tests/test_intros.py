"""物种介绍（data/intros/<id>.json）的格式检查。介绍是可选的：没有文件的物种不检查。"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

PIPELINE = Path(__file__).resolve().parent.parent
INTROS = PIPELINE / "data" / "intros"
SPECIES_JSON = PIPELINE.parent / "src" / "data" / "species.json"
FILES = sorted(INTROS.glob("*.json"))
HAN = re.compile(r"[一-鿿]")


def _ids() -> set[str]:
    return {s["id"] for s in json.loads(SPECIES_JSON.read_text(encoding="utf-8"))}


@pytest.mark.parametrize("f", FILES, ids=lambda f: f.stem)
def test_intro_schema(f):
    d = json.loads(f.read_text(encoding="utf-8"))
    assert set(d) == {"sentences", "sources"}, f"{f.name} 顶层字段应只有 sentences、sources"
    assert f.stem in _ids(), f"{f.name} 对应的物种不在 species.json 里"
    srcs = d["sources"]
    assert srcs, "至少一个出处"
    for s in srcs:
        assert set(s) <= {"title", "url", "license"} and {"title", "url"} <= set(s)
        assert isinstance(s["title"], str) and s["title"].strip()
        assert isinstance(s["url"], str) and s["url"].startswith("https://"), s["url"]
        if "license" in s:
            assert isinstance(s["license"], str) and s["license"].strip()
    sents = d["sentences"]
    assert 3 <= len(sents) <= 5, f"{f.name} 应有 3–5 句，实际 {len(sents)}"
    used = set()
    for t in sents:
        assert set(t) == {"text", "sourceIds"}
        assert isinstance(t["text"], str) and HAN.search(t["text"])
        assert len(t["text"]) <= 60, f"{f.name} 句子超过 60 字：{t['text']}"
        assert t["sourceIds"], f"{f.name} 句子没有出处：{t['text']}"
        for i in t["sourceIds"]:
            assert isinstance(i, int) and 0 <= i < len(srcs), f"{f.name} sourceId {i} 越界"
            used.add(i)
    assert used == set(range(len(srcs))), f"{f.name} 有出处没被任何句子引用"


def test_intros_merged_into_species_json():
    sp = {s["id"]: s for s in json.loads(SPECIES_JSON.read_text(encoding="utf-8"))}
    for f in FILES:
        want = json.loads(f.read_text(encoding="utf-8"))
        got = sp[f.stem].get("intro")
        assert got is not None, f"{f.stem} 有介绍文件但 species.json 里没有 intro（重跑 build）"
        assert [t["text"] for t in got["sentences"]] == [t["text"] for t in want["sentences"]]

"""species.json 对契约（src/data/types.ts）的校验，以及媒体文件、BirdNET 标签的检查。"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

import pytest

from pipeline import birdnet_labels
from pipeline.licenses import recording_license_ok

PIPELINE = Path(__file__).resolve().parent.parent
REPO = PIPELINE.parent
SPECIES_JSON = REPO / "src" / "data" / "species.json"
TYPES_TS = REPO / "src" / "data" / "types.ts"
PUBLIC = REPO / "public"

if not SPECIES_JSON.exists():
    pytest.skip("还没生成 species.json，先跑 python -m pipeline.build", allow_module_level=True)

SPECIES = json.loads(SPECIES_JSON.read_text(encoding="utf-8"))
CJK = re.compile(r"[一-鿿]")


def _ts_fields(interface: str) -> tuple[set[str], set[str]]:
    """从 types.ts 里读出某个 interface 的（必填字段, 可选字段）。"""
    src = TYPES_TS.read_text(encoding="utf-8")
    m = re.search(r"export interface " + interface + r" \{(.*?)\n\}", src, re.S)
    assert m, f"types.ts 里找不到 interface {interface}"
    body = re.sub(r"/\*\*.*?\*/", "", m.group(1), flags=re.S)
    req, opt = set(), set()
    for line in body.splitlines():
        fm = re.match(r"  (\w+)(\??):", line)  # 只看顶层字段（两格缩进），不看 intro 里嵌套的
        if fm:
            (opt if fm.group(2) else req).add(fm.group(1))
    return req, opt


def _check_keys(obj: dict, interface: str, where: str) -> None:
    req, opt = _ts_fields(interface)
    keys = set(obj)
    assert req <= keys, f"{where} 缺字段 {req - keys}"
    assert keys <= req | opt, f"{where} 多出契约里没有的字段 {keys - req - opt}"


def test_species_count_reasonable():
    assert 70 <= len(SPECIES) <= 90


def test_no_duplicate_ids():
    ids = [s["id"] for s in SPECIES]
    assert len(ids) == len(set(ids))
    scis = [s["sci"] for s in SPECIES]
    assert len(scis) == len(set(scis))


@pytest.mark.parametrize("sp", SPECIES, ids=lambda s: s["id"])
def test_species_matches_contract(sp):
    _check_keys(sp, "Species", sp["id"])
    assert sp["id"] == sp["sci"].lower().replace(" ", "-")
    assert re.fullmatch(r"[a-z]+-[a-z]+", sp["id"])
    assert CJK.search(sp["zh"]) and sp["zhSource"] and sp["en"]
    for k in ("order", "family"):
        _check_keys(sp[k], "Taxon", f"{sp['id']}.{k}")
        assert sp[k]["sci"] and CJK.search(sp[k]["zh"])
    assert isinstance(sp["inatTaxonId"], int) and sp["inatTaxonId"] > 0
    assert isinstance(sp["months"], list) and len(sp["months"]) == 12
    assert all(isinstance(m, int) and m >= 0 for m in sp["months"])
    assert len(sp["provinces"]) <= 8
    for p in sp["provinces"]:
        assert set(p) == {"name", "count"} and CJK.search(p["name"]) and p["count"] > 0
    assert isinstance(sp["chinaObs"], int) and sp["chinaObs"] >= sum(p["count"] for p in sp["provinces"])
    assert sp["birdnetLabels"] and all(isinstance(x, str) for x in sp["birdnetLabels"])
    if sp["plate"] is not None:
        _check_keys(sp["plate"], "Plate", f"{sp['id']}.plate")
        assert sp["plate"]["license"] in {"public-domain", "cc-by-sa-4.0", "cc-by-4.0", "cc0"}
        assert sp["plate"]["sourceUrl"].startswith("https://")
    for i, r in enumerate(sp["recordings"]):
        _check_keys(r, "Recording", f"{sp['id']}.recordings[{i}]")
        assert recording_license_ok(r["license"])
        assert 0 < r["durationS"] <= 20.5
        assert r["sourceUrl"].startswith("https://www.inaturalist.org/observations/")
        assert r["author"]
        if "month" in r:
            assert 1 <= r["month"] <= 12
        if "place" in r:  # 只到省级：不许带逗号、门牌号、坐标之类
            assert re.fullmatch(r"[一-鿿]{2,4}", r["place"]), r["place"]


def test_every_referenced_media_file_exists():
    missing = []
    for sp in SPECIES:
        files = [r["file"] for r in sp["recordings"]] + [r["spectrogram"] for r in sp["recordings"]]
        if sp["plate"]:
            files.append(sp["plate"]["file"])
        for f in files:
            assert f.startswith("/media/")
            if not (PUBLIC / f.lstrip("/")).is_file():
                missing.append(f)
    assert not missing, missing


def test_no_orphan_media_files():
    used = set()
    for sp in SPECIES:
        used |= {r["file"] for r in sp["recordings"]} | {r["spectrogram"] for r in sp["recordings"]}
        if sp["plate"]:
            used.add(sp["plate"]["file"])
    on_disk = {"/" + str(p.relative_to(PUBLIC)) for p in (PUBLIC / "media").rglob("*") if p.is_file()}
    assert on_disk <= used | {"/media/.gitkeep"}, on_disk - used


def test_media_budget_under_60mb():
    total = sum(p.stat().st_size for p in (PUBLIC / "media").rglob("*") if p.is_file())
    assert total < 60 * 1024 * 1024, f"{total / 1e6:.1f} MB"


def test_every_species_has_a_birdnet_30_label():
    labels30 = set(birdnet_labels.load("3.0"))
    bad = [s["sci"] for s in SPECIES if not (set(s["birdnetLabels"]) & labels30)]
    assert not bad, f"这些物种在 BirdNET 3.0 标签里一个都对不上：{bad}"


def test_every_birdnet_label_exists_in_some_version():
    all_labels = set(birdnet_labels.load("3.0")) | set(birdnet_labels.load("2.4"))
    bad = [(s["sci"], x) for s in SPECIES for x in s["birdnetLabels"] if x not in all_labels]
    assert not bad


def test_eval_species_all_included():
    with open(REPO / "eval" / "species_shanghai20.tsv", encoding="utf-8") as f:
        want = {r["scientific"] for r in csv.DictReader(f, delimiter="\t")}
    have = {s["sci"] for s in SPECIES}
    assert want <= have, want - have
    assert "Parus minor" in have


def test_known_synonyms_mapped():
    by_sci = {s["sci"]: s for s in SPECIES}
    assert "Streptopelia chinensis" in by_sci["Spilopelia chinensis"]["birdnetLabels"]
    assert "Turdus merula" in by_sci["Turdus mandarinus"]["birdnetLabels"]
    # 丝光椋鸟：BirdNET 2.4 和 3.0 都已用 Spodiopsar sericeus，旧名 Sturnus sericeus 两版都没有
    assert "Spodiopsar sericeus" in by_sci["Spodiopsar sericeus"]["birdnetLabels"]
    assert "Sturnus sericeus" not in by_sci["Spodiopsar sericeus"]["birdnetLabels"]


def test_every_recording_has_model_confidence():
    recs = [r for s in SPECIES for r in s["recordings"]]
    assert recs
    for r in recs:
        assert isinstance(r.get("modelConfidence"), (int, float)), r["file"]
        assert 0 <= r["modelConfidence"] <= 1 and round(r["modelConfidence"], 2) == r["modelConfidence"]
    ok = sum(1 for r in recs if r["modelConfidence"] >= 0.3)
    assert ok / len(recs) >= 0.9, f"只有 {ok}/{len(recs)} 条 ≥0.3"


def test_every_species_has_recordings():
    assert all(s["recordings"] for s in SPECIES)


def test_zh_source_is_honest():
    """不许声称出自郑光美名录——管线没有用到它。"""
    for s in SPECIES:
        assert "郑光美" not in s["zhSource"] and "中国鸟类分类与分布名录" not in s["zhSource"]


ALLOWED_PLATE_LICENSES = {"public-domain", "cc-by-sa-4.0"}


def test_every_plate_has_attribution_and_allowed_license():
    for s in SPECIES:
        p = s["plate"]
        if p is None:
            continue
        for k in ("file", "artist", "work", "license", "sourceUrl"):
            assert isinstance(p.get(k), str) and p[k].strip(), f"{s['id']} 插图缺 {k}"
        assert p["license"] in ALLOWED_PLATE_LICENSES, f"{s['id']} 插图许可 {p['license']}"
        assert p["sourceUrl"].startswith("https://")


def test_plates_extra_manifest_well_formed():
    import yaml
    m = yaml.safe_load((PIPELINE / "data" / "plates_extra.yaml").read_text(encoding="utf-8"))
    by_sci = {s["sci"]: s for s in SPECIES}
    for sci, e in m.items():
        assert sci in by_sci, f"清单里的 {sci} 不在物种表里"
        assert e["source"] in ("commons", "ia")
        for k in ("artist", "work", "year", "caption"):
            assert str(e.get(k, "")).strip(), f"{sci} 缺 {k}"
        x0, y0, x1, y1 = e["crop"]
        assert 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1
        p = by_sci[sci]["plate"]
        assert p and p["license"] == "public-domain" and p["via"] in ("Wikimedia Commons", "Internet Archive（Biodiversity Heritage Library 扫描）")

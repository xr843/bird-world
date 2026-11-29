"""BirdNET-Go 返回的数据 -> 本地记录：学名对齐、物种 id。用 docs/samples 里的真实响应。"""
import json

from conftest import STATION
from reviewdesk import birdnetgo, db
from reviewdesk.species import SpeciesIndex, slug

SAMPLES = STATION / "docs" / "samples"
SYN = {"Streptopelia chinensis": "Spilopelia chinensis", "Turdus merula": "Turdus mandarinus"}


def test_slug():
    assert slug("Pycnonotus sinensis") == "pycnonotus-sinensis"


def test_fallback_synonyms():
    idx = SpeciesIndex(None, SYN)
    assert idx.resolve("Streptopelia chinensis").species_id == "spilopelia-chinensis"
    assert idx.resolve("Turdus merula").sci == "Turdus mandarinus"


def test_species_json_birdnet_labels(tmp_path):
    p = tmp_path / "species.json"
    p.write_text(json.dumps([{"id": "spilopelia-chinensis", "sci": "Spilopelia chinensis", "zh": "珠颈斑鸠",
                              "birdnetLabels": ["Streptopelia chinensis", "Spilopelia chinensis"]}]), encoding="utf-8")
    r = SpeciesIndex(p, {}).resolve("Streptopelia chinensis")
    assert (r.species_id, r.zh) == ("spilopelia-chinensis", "珠颈斑鸠")


def test_real_birdnetgo_sample_ingests(con):
    raw = json.loads((SAMPLES / "detections_list.json").read_text(encoding="utf-8"))["data"]
    idx = SpeciesIndex(None, SYN)
    for d in raw:
        assert db.upsert_detection(con, birdnetgo.to_row(d, idx))
        assert not db.upsert_detection(con, birdnetgo.to_row(d, idx))   # 重复拉取不重复入库
    rows = db.all_rows(con)
    assert len(rows) == len(raw)
    assert all(r["species_id"] == slug(r["sci"]) for r in rows)


def test_model_label():
    installed = json.loads((SAMPLES / "models_installed.json").read_text(encoding="utf-8"))
    label = birdnetgo.model_label(installed)
    assert label.startswith("BirdNET+ v3.0") and "Geomodel" in label

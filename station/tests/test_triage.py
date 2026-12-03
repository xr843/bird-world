"""减负：类群分流、新物种置顶不过期、待复核只列近 3 天并按阵合并、按阵标不算抽检。"""
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from conftest import STATION, add
from reviewdesk import db, triage
from reviewdesk.server import App
from reviewdesk.species import SpeciesIndex

LABELS = STATION.parent / "pipeline" / "data" / "birdnet" / "labels_3.0.tsv"
SPECIES = STATION.parent / "src" / "data" / "species.json"
pytestmark = pytest.mark.skipif(not LABELS.exists(), reason="需要 BirdNET 标签表")

BULBUL, WARBLER, DOG, CICADA = "pycnonotus-sinensis", "phylloscopus-inornatus", "canis-familiaris", "cryptotympana-atrata"


def iso(minutes_ago: float) -> str:
    return (datetime.now().astimezone() - timedelta(minutes=minutes_ago)).isoformat(timespec="seconds")


def put(con, id, sp, conf, mins_ago, decision=None):
    add(con, id, sp, conf, decision, time=iso(mins_ago))


@pytest.fixture
def app(con, rule):
    return App(con, rule, None, SpeciesIndex(SPECIES, {}, LABELS), None, None)


def test_category(app):
    sp = app.species
    assert triage.category({"birdnet_sci": "Pycnonotus sinensis"}, sp) == "bird"
    assert triage.category({"birdnet_sci": "Canis familiaris"}, sp) == "excluded"
    assert triage.category({"birdnet_sci": "Cryptotympana atrata"}, sp) == "nonbird"


def test_bouts_split_on_gap():
    rows = [{"id": i, "species_id": "a", "time": t} for i, t in enumerate([
        "2026-12-03T08:00:00+08:00", "2026-12-03T08:02:00+08:00", "2026-12-03T08:04:30+08:00",   # 间隔 ≤ 3 分钟：一阵
        "2026-12-03T08:10:00+08:00"])]                                                          # 隔了 5 分半：新的一阵
    assert [len(b) for b in triage.bouts(rows)] == [1, 3]


def test_bouts_capped_at_ten_minutes():
    rows = [{"id": i, "species_id": "a", "time": f"2026-12-03T08:{i * 2:02d}:00+08:00"} for i in range(15)]  # 每 2 分钟一声，连叫 28 分钟
    sizes = [len(b) for b in triage.bouts(rows)]
    assert sum(sizes) == 15 and max(sizes) <= 6


def test_views(app, con):
    put(con, 1, BULBUL, 0.6, 30, "correct")          # 白头鹎本站确认过
    put(con, 2, BULBUL, 0.6, 20)                     # ┐ 同一阵
    put(con, 3, BULBUL, 0.7, 19)                     # ┘
    put(con, 4, BULBUL, 0.6, 60 * 24 * 5)            # 5 天前：待复核里收起
    put(con, 5, WARBLER, 0.6, 60 * 24 * 5)           # 从没确认过：新物种，5 天前也照列
    put(con, 6, DOG, 0.9, 10)                        # 狗：哪里都不出现
    put(con, 7, CICADA, 0.6, 10)                     # 蝉：虫与蛙
    put(con, 8, "spilopelia-chinensis", 0.6, 40)     # 珠颈斑鸠：常见名单里、没确认过 → 待复核，不算新物种
    pending = app.queue("pending")
    assert sorted(sorted(e["ids"]) for e in pending) == [[2, 3], [8]]
    bulbul = next(e for e in pending if 2 in e["ids"])
    assert bulbul["id"] == 3                                                  # 代表 = 一阵里把握最高的
    assert [e["ids"] for e in app.queue("new")] == [[5]]
    assert [e["ids"] for e in app.queue("nonbird")] == [[7]]
    assert all(e["id"] != 6 for v in ("sample", "new", "pending", "nonbird", "auto") for e in app.queue(v))
    assert 6 in [e["id"] for e in app.queue("all")]                      # 数据不删
    assert 4 in [e["id"] for e in app.queue("all")]


def test_bout_review_marks_all_and_is_never_sampled(app, con):
    put(con, 1, BULBUL, 0.6, 30, "correct")
    put(con, 2, BULBUL, 0.6, 20)
    put(con, 3, BULBUL, 0.7, 19)
    e = app.queue("pending")[0]
    assert app.review({"detectionId": e["id"], "detectionIds": e["ids"], "decision": "correct", "sampled": True}) == 2
    rows = {r["id"]: r for r in db.all_rows(con)}
    assert rows[2]["decision"] == rows[3]["decision"] == "correct"
    assert rows[2]["sampled"] == rows[3]["sampled"] == 0          # 按阵标不算抽检，不进校准
    assert app.queue("pending") == []


def test_single_sample_review_is_sampled(app, con):
    put(con, 2, BULBUL, 0.6, 20)
    app.review({"detectionId": 2, "decision": "correct", "sampled": True})
    assert db.all_rows(con)[0]["sampled"] == 1


def test_sample_excludes_non_birds(app, con):
    put(con, 6, DOG, 0.9, 10)
    put(con, 7, CICADA, 0.6, 10)
    put(con, 8, BULBUL, 0.6, 10)
    assert [e["id"] for e in app.queue("sample")] == [8]

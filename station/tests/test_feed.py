"""feed.json：契约一致、只放该放的、位置只到城市、正确率算得对。"""
import json
import re
from pathlib import Path

import pytest

from conftest import STATION, add
from reviewdesk import feed, schema
from reviewdesk.feed import FeedError, build_feed, write_feed

TYPES_TS = STATION.parent / "src" / "data" / "types.ts"
STATION_CFG = {"name": "测试演示站", "city": "上海", "since": "2026-11-29", "model": "BirdNET+ v3.0.1"}


def ts_fields(interface: str) -> dict[str, bool]:
    """从 types.ts 里抠出某个 interface 的顶层字段名 -> 是否必填。"""
    src = TYPES_TS.read_text(encoding="utf-8")
    m = re.search(r"export interface %s \{(.*?)\n\}" % interface, src, re.S)
    assert m, interface
    body = re.sub(r"/\*\*.*?\*/", "", m.group(1), flags=re.S)
    depth, fields = 0, {}
    for line in body.splitlines():
        if depth == 0:
            f = re.match(r"\s*(\w+)(\?)?:", line)
            if f:
                fields[f.group(1)] = f.group(2) is None
        depth += line.count("{") - line.count("}")
    return fields


def test_validator_matches_types_ts():
    assert ts_fields("StationFeed") == {k: r for k, (_, r) in schema.FEED.items()}
    assert ts_fields("StationDetection") == {k: r for k, (_, r) in schema.DETECTION.items()}
    src = TYPES_TS.read_text(encoding="utf-8")
    assert "review: 'confirmed' | 'auto'" in src
    station_block = re.search(r"station: \{(.*?)\n  \}", src, re.S).group(1)
    got = {m[0]: m[1] == "" for m in re.findall(r"^\s*(\w+)(\??):", station_block, re.M)}
    assert got == {k: r for k, (_, r) in schema.STATION.items()}


def make_feed(con, rule):
    add(con, 1, "pycnonotus-sinensis", 0.95)                    # 常见+高置信 -> auto
    add(con, 2, "anser-caerulescens", 0.99)                     # 雪雁 0.99 没人看 -> 不上墙
    add(con, 3, "anser-caerulescens", 0.70, decision="correct")  # 人工确认的罕见种 -> confirmed
    add(con, 4, "pycnonotus-sinensis", 0.97, decision="wrong")  # 常见高置信但人工标错 -> 不上墙
    add(con, 5, "pycnonotus-sinensis", 0.96, decision="unsure")  # 不确定 -> 不上墙
    add(con, 6, "pycnonotus-sinensis", 0.60)                    # 常见低置信没人看 -> 不上墙
    add(con, 7, "pycnonotus-sinensis", 0.55, decision="correct")
    return build_feed(con, rule, STATION_CFG)


def test_only_confirmed_and_rule_passing_auto(con, rule):
    f = make_feed(con, rule)
    got = {(d["speciesId"], d["review"], d["confidence"]) for d in f["detections"]}
    assert got == {("pycnonotus-sinensis", "auto", 0.95), ("anser-caerulescens", "confirmed", 0.7),
                   ("pycnonotus-sinensis", "confirmed", 0.55)}


def test_rare_099_does_not_reach_feed(con, rule):
    add(con, 1, "anser-caerulescens", 0.99)
    assert build_feed(con, rule, STATION_CFG)["detections"] == []


def test_feed_conforms_to_schema(con, rule, tmp_path):
    f = make_feed(con, rule)
    schema.validate_feed(f)
    p = write_feed(f, tmp_path / "feed.json")
    schema.validate_feed(json.loads(p.read_text(encoding="utf-8")))


def test_validator_catches_violations(con, rule):
    f = make_feed(con, rule)
    for bad in ({**f, "extra": 1},
                {**f, "detections": [{**f["detections"][0], "review": "unreviewed"}]},
                {**f, "detections": [{**f["detections"][0], "confidence": 1.5}]},
                {**f, "station": {**f["station"], "lat": 31.23}}):
        with pytest.raises(schema.SchemaError):
            schema.validate_feed(bad)


@pytest.mark.parametrize("city", ["上海市黄浦区", "31.23, 121.47", "上海 200000", "人民公园", "静安区"])
def test_city_level_only(con, rule, city):
    add(con, 1, "pycnonotus-sinensis", 0.95)
    with pytest.raises(FeedError):
        build_feed(con, rule, {**STATION_CFG, "city": city})


def test_no_coordinates_anywhere_in_feed(con, rule):
    f = make_feed(con, rule)
    text = json.dumps(f, ensure_ascii=False)
    assert f["station"]["city"] == "上海"
    for key in ("lat", "lon", "latitude", "longitude", "source", "udp://", "rtsp://"):
        assert key not in text
    assert not re.search(r"\b\d{1,3}\.\d{2,}\s*,\s*\d{1,3}\.\d{2,}\b", text)


def test_species_accuracy(con, rule):
    add(con, 1, "pycnonotus-sinensis", 0.9, "correct")
    add(con, 2, "pycnonotus-sinensis", 0.9, "correct")
    add(con, 3, "pycnonotus-sinensis", 0.9, "wrong")
    add(con, 4, "pycnonotus-sinensis", 0.9, "unsure")   # 不计入
    add(con, 5, "lanius-schach", 0.9, "wrong")
    add(con, 6, "pica-serica", 0.9)                      # 没复核，不出现
    acc = build_feed(con, rule, STATION_CFG)["speciesAccuracy"]
    assert acc == [{"speciesId": "lanius-schach", "confirmed": 0, "rejected": 1},
                   {"speciesId": "pycnonotus-sinensis", "confirmed": 2, "rejected": 1}]


def test_demo_flag_set_only_when_simulated(con, rule):
    add(con, 1, "pycnonotus-sinensis", 0.9, "correct")
    assert "demo" not in build_feed(con, rule, STATION_CFG)["station"]   # 真人复核：不带 demo
    add(con, 2, "pica-serica", 0.9, "wrong", simulated=True)
    f = build_feed(con, rule, STATION_CFG)
    assert f["station"]["demo"] is True
    schema.validate_feed(f)
    with pytest.raises(schema.SchemaError):
        schema.validate_feed({**f, "station": {**f["station"], "demo": "yes"}})


def test_simulated_reviews_require_demo_name(con, rule):
    add(con, 1, "pycnonotus-sinensis", 0.9, "correct", simulated=True)
    with pytest.raises(FeedError):
        build_feed(con, rule, {**STATION_CFG, "name": "我家窗外"})
    assert build_feed(con, rule, STATION_CFG)["detections"]


def test_feed_newest_first_and_capped(con, rule):
    for i in range(10):
        add(con, i + 1, "pycnonotus-sinensis", 0.95, time=f"2026-11-29T08:{i:02d}:00+08:00")
    f = build_feed(con, rule, STATION_CFG, max_detections=3)
    assert [d["time"][11:16] for d in f["detections"]] == ["08:09", "08:08", "08:07"]

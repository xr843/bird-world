"""按 src/data/types.ts 的 StationFeed / StationDetection 校验 feed.json。

types.ts 是三方共用的契约；tests/test_feed.py 会解析 types.ts，确认这里的字段表没跟它脱节。
"""
from __future__ import annotations

from datetime import datetime

# 字段名 -> (类型, 是否必填)
STATION = {"name": (str, True), "city": (str, True), "since": (str, True), "model": (str, True),
           "demo": (bool, False)}
FEED = {"station": (dict, True), "generatedAt": (str, True), "detections": (list, True),
        "speciesAccuracy": (list, True), "dailyTally": (list, False), "dailySpecies": (list, False),
        "speciesStats": (list, False)}
DETECTION = {"speciesId": (str, True), "sci": (str, True), "zh": (str, False), "time": (str, True),
             "confidence": ((int, float), True), "review": (str, True), "clip": (str, False)}
ACCURACY = {"speciesId": (str, True), "sci": (str, False), "zh": (str, False), "confirmed": (int, True),
            "rejected": (int, True), "autoAt": ((int, float), False)}
DAILY_SPECIES = {"day": (str, True), "speciesId": (str, True), "count": (int, True)}
SPECIES_STATS = {"speciesId": (str, True), "sci": (str, False), "zh": (str, False), "first": (str, True),
                 "last": (str, True), "total": (int, True), "hours": (list, True)}
TALLY = {"day": (str, True), "heard": (int, True), "published": (int, True), "pending": (int, True)}
REVIEW_VALUES = {"confirmed", "auto", "agree"}


class SchemaError(ValueError):
    pass


def _obj(o, spec: dict, where: str) -> None:
    if not isinstance(o, dict):
        raise SchemaError(f"{where} 应是对象")
    extra = set(o) - set(spec)
    if extra:
        raise SchemaError(f"{where} 有契约外字段：{sorted(extra)}")
    for k, (t, req) in spec.items():
        if k not in o:
            if req:
                raise SchemaError(f"{where} 缺字段 {k}")
            continue
        if (isinstance(o[k], bool) and t is not bool) or not isinstance(o[k], t):
            raise SchemaError(f"{where}.{k} 类型不对：{type(o[k]).__name__}")


def validate_feed(f: dict) -> None:
    _obj(f, FEED, "feed")
    _obj(f["station"], STATION, "station")
    datetime.fromisoformat(f["generatedAt"])
    for i, d in enumerate(f["detections"]):
        _obj(d, DETECTION, f"detections[{i}]")
        if d["review"] not in REVIEW_VALUES:
            raise SchemaError(f"detections[{i}].review 只能是 confirmed/auto/agree")
        if not 0 <= d["confidence"] <= 1:
            raise SchemaError(f"detections[{i}].confidence 越界")
        datetime.fromisoformat(d["time"])
    for i, a in enumerate(f["speciesAccuracy"]):
        _obj(a, ACCURACY, f"speciesAccuracy[{i}]")
    for i, t in enumerate(f.get("dailyTally", [])):
        _obj(t, TALLY, f"dailyTally[{i}]")
        datetime.strptime(t["day"], "%Y-%m-%d")
        if min(t["heard"], t["published"], t["pending"]) < 0 or t["published"] + t["pending"] > t["heard"]:
            raise SchemaError(f"dailyTally[{i}] 计数不对")
    for i, d in enumerate(f.get("dailySpecies", [])):
        _obj(d, DAILY_SPECIES, f"dailySpecies[{i}]")
        datetime.strptime(d["day"], "%Y-%m-%d")
    for i, s in enumerate(f.get("speciesStats", [])):
        _obj(s, SPECIES_STATS, f"speciesStats[{i}]")
        datetime.fromisoformat(s["first"]); datetime.fromisoformat(s["last"])
        if len(s["hours"]) != 24 or not all(isinstance(h, int) and h >= 0 for h in s["hours"]):
            raise SchemaError(f"speciesStats[{i}].hours 应是 24 个非负整数")

"""导出公开数据 feed.json（真实电台用 push 推到网站；演示数据写 public/station/demo-feed.json。结构见 src/data/types.ts 的 StationFeed）。

上墙的只有三类：人工标「对」的（review=confirmed）；没人复核过、但满足自动放行规则的（review=auto）；
没人复核过、但第二个独立模型（Perch）也听出这种鸟的（review=agree，见 classify）。
人工标「错」或「不确定」的，一律不上墙。位置只写城市；不输出经纬度、录音设备地址等任何细节。
"""
from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from . import db
from . import calibrate
from .rule import ReleaseRule
from .species import SpeciesIndex

CITY_RE = re.compile(r"^[一-鿿A-Za-z ·'-]{1,20}$")
FINE_PLACE = re.compile(r"(区|县|镇|乡|街道|路|号|弄|村|小区|公园)$")


class FeedError(ValueError):
    pass


def check_city(city: str) -> str:
    c = (city or "").strip()
    if not CITY_RE.match(c) or FINE_PLACE.search(c):
        raise FeedError(f"station.city 只能写到城市一级（如「某市」），不能含数字、经纬度或更细的地名：{city!r}")
    return c


def _names(rows, species: SpeciesIndex | None) -> list[dict]:
    """导出时按当前的图鉴/标签表重新对一遍名称：库里存的 id 和中文名可能早于 species.json 生成。"""
    out = []
    for r in rows:
        d = dict(r)
        if species is not None:
            res = species.resolve(r["birdnet_sci"])
            d.update(species_id=res.species_id, sci=res.sci, zh=res.zh)
        out.append(d)
    return out


def species_accuracy(rows, thr: dict[str, float] | None = None) -> list[dict]:
    """每个物种的人工复核结果：confirmed=标「对」的条数，rejected=标「错」的条数（「不确定」不计）。"""
    ok, bad, name = Counter(), Counter(), {}
    for r in rows:
        name.setdefault(r["species_id"], (r["sci"], r["zh"]))
        if r["decision"] == "correct":
            ok[r["species_id"]] += 1
        elif r["decision"] == "wrong":
            bad[r["species_id"]] += 1
    out = []
    for s in sorted(set(ok) | set(bad)):
        sci, zh = name[s]
        out.append({"speciesId": s, "sci": sci, **({"zh": zh} if zh else {}),
                    "confirmed": ok[s], "rejected": bad[s],
                    **({"autoAt": thr[s]} if thr and s in thr else {})})
    return out


AGREE_MIN_COMMON = 0.60   # 名单内 / 已校准的鸟：BirdNET 把握 ≥ 此值且 Perch 也听出这种鸟
AGREE_MIN_OTHER = 0.70    # 名单外的鸟：BirdNET 把握 ≥ 此值且 Perch 的第一答案就是这种鸟


def _get(row, key):
    try:
        return row[key]
    except (KeyError, IndexError):
        return None


def classify(row, thr: dict[str, float]) -> str | None:
    """返回 'confirmed' / 'auto' / 'agree' / None（不上墙）。thr = calibrate.thresholds()：每种可自动放行的鸟当前的门槛。
    agree = 两个独立模型（BirdNET + Perch）都认为是这种鸟（second_opinion.py）；人工标「错 / 不确定」的一律不上墙。"""
    d = row["decision"]
    if d == "correct":
        return "confirmed"
    if d is not None:
        return None
    t = thr.get(row["species_id"])
    if t is not None and row["confidence"] >= t:
        return "auto"
    if _get(row, "p2_support"):
        if t is not None and row["confidence"] >= AGREE_MIN_COMMON:
            return "agree"
        if t is None and row["confidence"] >= AGREE_MIN_OTHER and _get(row, "p2_top1"):
            return "agree"
    return None


def build_feed(con, rule: ReleaseRule, station: dict, max_detections: int = 500,
               species: SpeciesIndex | None = None) -> dict:
    rows = _names(db.all_rows(con), species)
    thr = calibrate.thresholds(rows, rule)
    simulated = any(r["simulated"] for r in rows if r["decision"] is not None)
    demo = simulated or db.get_meta(con, "demo") == "1"
    name = station["name"]
    if demo and "演示" not in name:
        raise FeedError("库里有模拟复核数据，station.name 必须含「演示」才能导出")
    dets = []
    for r in rows:  # 已按时间倒序
        review = classify(r, thr)
        if review is None:
            continue
        dets.append({"speciesId": r["species_id"], "sci": r["sci"], **({"zh": r["zh"]} if r["zh"] else {}),
                     "time": r["time"], "confidence": round(float(r["confidence"]), 3), "review": review})
        if len(dets) >= max_detections:
            break
    return {
        "station": {
            "name": name,
            "city": check_city(station["city"]),
            "since": str(station["since"]),
            "model": db.get_meta(con, "model") or station.get("model", ""),
            **({"demo": True} if demo else {}),
        },
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "detections": dets,
        "speciesAccuracy": species_accuracy(rows, thr),
        "dailyTally": daily_tally(rows, thr),
        "dailySpecies": daily_species(rows, thr),
        "speciesStats": species_stats(rows, thr),
    }


def daily_tally(rows, thr: dict[str, float], days: int = 14) -> list[dict]:
    """每天 AI 一共识别多少条、上墙多少、还在等复核多少（其余是被判错或拿不准的）。
    日期取记录时间里的本地日期（BirdNET-Go 存的是带本站时区的时间）。"""
    t: dict[str, dict] = {}
    for r in rows:
        day = str(r["time"])[:10]
        d = t.setdefault(day, {"day": day, "heard": 0, "published": 0, "pending": 0})
        d["heard"] += 1
        if classify(r, thr) is not None:
            d["published"] += 1
        elif r["decision"] is None:
            d["pending"] += 1
    return [t[k] for k in sorted(t, reverse=True)[:days]]


def write_feed(feed: dict, path: Path) -> Path:
    from .schema import validate_feed
    validate_feed(feed)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(feed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path


def daily_species(rows, thr: dict[str, float], days: int = 60) -> list[dict]:
    """最近 days 天、每天每种鸟上墙的次数（给网站的「7 天 / 30 天」和物种页的近 30 天柱状图）。
    只汇总次数，明细太多时 detections 会被截断，但汇总不会。"""
    c: Counter = Counter()
    for r in rows:
        if classify(r, thr) is not None:
            c[(str(r["time"])[:10], r["species_id"])] += 1
    keep = set(sorted({d for d, _ in c}, reverse=True)[:days])
    return [{"day": d, "speciesId": s, "count": n} for (d, s), n in sorted(c.items(), reverse=True) if d in keep]


def species_stats(rows, thr: dict[str, float]) -> list[dict]:
    """每种上墙过的鸟：首次 / 最近一次、累计次数、按小时（本站时间）分布。给「全部」和物种页的本站档案。"""
    st: dict[str, dict] = {}
    for r in rows:  # 时间倒序
        if classify(r, thr) is None:
            continue
        s = st.get(r["species_id"])
        if s is None:
            s = st[r["species_id"]] = {"speciesId": r["species_id"], "sci": r["sci"], **({"zh": r["zh"]} if r["zh"] else {}),
                                       "first": r["time"], "last": r["time"], "total": 0, "hours": [0] * 24}
        s["first"] = r["time"]
        s["total"] += 1
        s["hours"][int(str(r["time"])[11:13])] += 1
    return sorted(st.values(), key=lambda x: -x["total"])

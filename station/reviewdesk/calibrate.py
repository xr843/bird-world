"""抽检 + 按物种校准的自动放行门槛。

为什么要有：窗外一天能识别几百上千条，不可能条条人工听。做法是每种鸟每天随机抽几条来听（抽检），
用抽检结果估计「把握 ≥ 某个门槛时，这种鸟有多少是真的」，够准才把门槛往下放，让更多记录不经人工上墙。

规则（全部保守取值，宁可少放）：
- 只用「抽检」得来的复核算准确率：人挑着听的（比如专挑把握低的）会让估计有偏。
- 「不确定」按「不对」算。
- 用 Wilson 95% 区间的下界判断「够准」，样本少时下界自然低，门槛不会被几条运气好的记录放下来。
- 本地常见种（release.toml 的 common）：基础门槛就是 min_confidence；
  在某个更低的门槛之上抽检 ≥ MIN_N 条且下界 ≥ COMMON_LB，就降到那一档。
- 名单外的种（含冬候鸟、过境鸟）：默认只能人工确认；
  在某一档之上抽检 ≥ PROMOTE_N 条且下界 ≥ PROMOTE_LB，才开始自动放行，且门槛不低于 PROMOTE_FLOOR。
- 门槛只能一档一档往下降：每降一档，新放开的那一段（[新门槛, 旧门槛)）本身要有 ≥ BAND_N 条抽检、
  且这一段自己的下界 ≥ BAND_LB。没核对过的把握区间不放（否则 0.70 的样本会把 0.65–0.70 也一起放开）。
- 抽检结果变差，下次计算门槛自动收回（每次导出都重算，不存状态）。
"""
from __future__ import annotations

import hashlib
import math
from collections import defaultdict
from datetime import datetime

from .rule import ReleaseRule

TIERS = (0.85, 0.80, 0.75, 0.70, 0.65)  # 从高到低逐档尝试
MIN_N, COMMON_LB = 20, 0.85
PROMOTE_N, PROMOTE_LB, PROMOTE_FLOOR = 30, 0.92, 0.80
BAND_N, BAND_LB = 10, 0.70
SAMPLE_PER_SPECIES_PER_DAY = 5
SAMPLE_DAYS = 3


def wilson_lower(ok: int, n: int, z: float = 1.96) -> float:
    if n == 0:
        return 0.0
    p = ok / n
    d = 1 + z * z / n
    return (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / d


def _sampled(rows):
    """species -> [(confidence, 是否正确)]，只取抽检复核、非模拟。"""
    out = defaultdict(list)
    for r in rows:
        if r["decision"] and r["sampled"] and not r["simulated"]:
            out[r["species_id"]].append((float(r["confidence"]), r["decision"] == "correct"))
    return out


def tier_stats(samples, t: float) -> tuple[int, int, float]:
    hits = [ok for c, ok in samples if c >= t]
    n, k = len(hits), sum(hits)
    return n, k, wilson_lower(k, n)


def band_stats(samples, lo: float, hi: float) -> tuple[int, float]:
    hits = [ok for c, ok in samples if lo <= c < hi]
    return len(hits), wilson_lower(sum(hits), len(hits))


def _step_down(smp, start: float, floor: float, need_n: int, need_lb: float) -> float | None:
    """从 start（不含）往下逐档尝试，返回能降到的最低门槛；一档都降不了返回 None。"""
    cur, got = start, None
    for t in TIERS:
        if t >= cur or t < floor:
            continue
        n, _, lb = tier_stats(smp, t)
        bn, blb = band_stats(smp, t, cur)
        if n >= need_n and lb >= need_lb and bn >= BAND_N and blb >= BAND_LB:
            cur = got = t
        else:
            break
    return got


def thresholds(rows, rule: ReleaseRule) -> dict[str, float]:
    """每个可以自动放行的物种 -> 它当前的门槛。不在结果里的物种只能人工确认。"""
    samples = _sampled(rows)
    out: dict[str, float] = {s: rule.min_confidence for s in rule.common}
    for sp, smp in samples.items():
        if sp in rule.common:
            t = _step_down(smp, rule.min_confidence, 0.0, MIN_N, COMMON_LB)
        else:
            t = _step_down(smp, 1.0 + 1e-9, PROMOTE_FLOOR, PROMOTE_N, PROMOTE_LB)
        if t is not None:
            out[sp] = t
    return out


def reason(species_id: str, confidence: float, thr: dict[str, float], rule: ReleaseRule) -> str:
    t = thr.get(species_id)
    if t is None:
        return "不在本地常见种名单，抽检够准之前必须人工确认"
    if confidence >= t:
        lowered = species_id in rule.common and t < rule.min_confidence
        src = "（抽检校准后的门槛）" if lowered or species_id not in rule.common else ""
        return f"置信 {confidence:.0%} ≥ 门槛 {t:.0%}{src}，自动放行"
    return f"置信 {confidence:.0%} 低于门槛 {t:.0%}，需人工确认"


def _rank(day: str, det_id: int) -> str:
    """同一天里稳定的随机顺序：复核到一半刷新页面，抽中的还是那几条。"""
    return hashlib.sha256(f"{day}:{det_id}".encode()).hexdigest()


def sample(rows, today: str | None = None) -> list:
    """今天要抽检的记录：最近 SAMPLE_DAYS 天里还没复核的，每种鸟每天随机最多 SAMPLE_PER_SPECIES_PER_DAY 条。
    抽的是所有没复核的记录（包括按门槛会自动放行的），这样已经放行的种也一直在被核对。
    当天已经抽检过的条数算进配额。"""
    today = today or datetime.now().astimezone().date().isoformat()
    days = sorted({str(r["time"])[:10] for r in rows}, reverse=True)[:SAMPLE_DAYS]
    done = defaultdict(int)
    pool = defaultdict(list)
    for r in rows:
        day = str(r["time"])[:10]
        if day not in days:
            continue
        if r["decision"] and r["sampled"]:
            done[(day, r["species_id"])] += 1
        elif not r["decision"]:
            pool[(day, r["species_id"])].append(r)
    picked = []
    for key, cand in pool.items():
        room = SAMPLE_PER_SPECIES_PER_DAY - done[key]
        if room > 0:
            picked += sorted(cand, key=lambda r: _rank(key[0], r["id"]))[:room]
    return sorted(picked, key=lambda r: (str(r["time"]), r["id"]), reverse=True)

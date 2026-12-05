"""自动体检：让电台不用人盯。

两半：
- stats(con)：在监测站上跑（reviewdesk health），从复核台数据库统计识别、复听进度、近 7 天双模型一致率。
- problems(...)：在中转电脑上跑，把监测站统计、系统状态、中转推送状态合起来判断哪里不对。
  只有出问题才提醒人；没问题就安静。

判断规则（每条都对应一种真实会发生的故障）：
- 白天（7–17 点）连续 2 小时一条识别都没有 → 麦克风/声卡掉了、BirdNET-Go 在空转（12-01 真出过：设备名不对，空转一天）
- 复听停了：超过 1 小时还没复听的记录 > BACKLOG_MAX，而且 30 分钟内一条都没复听（正在追积压时不算）
- 近 7 天某种鸟识别 ≥ 30 次、但 Perch 支持率 < 15% → 很可能是 BirdNET 把某种声音系统性认错成它
- 服务没在跑、温度 ≥ 75°C、降频、磁盘 ≥ 85%
- 中转在跑、但超过 45 分钟没推成功 → 网站停更（电脑刚睡醒、中转还没跑过时不算）
每条问题带一个稳定的 key，电脑端据此去重：连续两次体检都在才提醒，恢复了再说一声。
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta

from .triage import category

BANDS = ((0.5, 0.6), (0.6, 0.7), (0.7, 0.85), (0.85, 1.01))
BACKLOG_MAX = 300
STALL_MIN = 30
QUIET_HOURS = 2
DAY_START, DAY_END = 7, 17
ODD_MIN_N, ODD_MAX_RATE = 30, 0.15
HOT_C, DISK_MAX = 75.0, 85
PUSH_STALE_MIN = 45     # 中转内容不变时 30 分钟才推一次，留 15 分钟余量
RELAY_ALIVE_MIN = 35    # 中转至少每 30 分钟写一次状态；更久没写 = 电脑刚从睡眠醒来，先不算网站停更


def _t(s: str) -> datetime:
    t = datetime.fromisoformat(str(s))
    return t if t.tzinfo else t.astimezone()


def stats(con, species, now: datetime | None = None, days: int = 7) -> dict:
    from . import db
    now = now or datetime.now().astimezone()
    rows = db.all_rows(con)
    since = now - timedelta(days=days)
    last = max((_t(r["time"]) for r in rows), default=None)
    recent = [r for r in rows if _t(r["time"]) >= since and category(r, species) == "bird"]
    checked = {r[0]: r[1] for r in con.execute("SELECT detection_id, status FROM second_opinions")}
    last_checked = con.execute("SELECT MAX(checked_at) FROM second_opinions").fetchone()[0]
    backlog = [r for r in rows if r["id"] not in checked and _t(r["time"]) <= now - timedelta(hours=1)
               and _t(r["time"]) >= now - timedelta(days=3)]
    bands = []
    for lo, hi in BANDS:
        b = [r for r in recent if lo <= r["confidence"] < hi and r["p2_support"] is not None]
        bands.append({"lo": lo, "hi": min(hi, 1.0), "n": len(b), "support": sum(1 for r in b if r["p2_support"])})
    per = defaultdict(lambda: {"n": 0, "checked": 0, "support": 0})
    for r in recent:
        p = per[r["species_id"]]
        p.setdefault("zh", r["zh"] or r["sci"])
        p["n"] += 1
        if r["p2_support"] is not None:
            p["checked"] += 1
            p["support"] += int(bool(r["p2_support"]))
    return {
        "now": now.isoformat(timespec="seconds"),
        "lastDetection": last.isoformat(timespec="seconds") if last else None,
        "lastHours": {str(h): sum(1 for r in rows if now - timedelta(hours=h) <= _t(r["time"]) <= now)
                      for h in (1, 2, 24)},
        "backlog": len(backlog),
        "lastChecked": last_checked,
        "bands": bands,
        "species": sorted(({"speciesId": k, **v} for k, v in per.items()), key=lambda x: -x["n"]),
        "daily": dict(sorted(Counter(str(r["time"])[:10] for r in rows if _t(r["time"]) >= since).items())),
    }


def problems(st: dict | None, sysinfo: dict | None, push_ok_at: datetime | None, now: datetime,
             ssh_error: str | None = None, push_tried_at: datetime | None = None) -> list[tuple[str, str]]:
    """返回 [(key, 给人看的一句话)]。空 = 一切正常。"""
    out = []
    if ssh_error:
        return [("ssh", f"连不上监测站：{ssh_error.strip()[:120]}")]
    if st is not None:
        h = now.hour
        quiet = int(st["lastHours"].get(str(QUIET_HOURS), 0))
        if DAY_START + QUIET_HOURS <= h <= DAY_END and quiet == 0:
            last = st.get("lastDetection") or "从未"
            out.append(("quiet", f"白天连续 {QUIET_HOURS} 小时没有任何识别（最近一条：{last}），麦克风或声卡可能出了问题"))
        lc = st.get("lastChecked")
        stalled = lc is None or now - _t(lc) > timedelta(minutes=STALL_MIN)
        if st["backlog"] > BACKLOG_MAX and stalled:
            when = _t(lc).astimezone(now.tzinfo).strftime("%m-%d %H:%M") if lc else "从未"
            out.append(("backlog", f"复听停了：积压 {st['backlog']} 条，最近一次复听在 {when}，第二意见的定时任务可能出了问题"))
        for s in st["species"]:
            if s["checked"] >= ODD_MIN_N and s["support"] / s["checked"] < ODD_MAX_RATE:
                out.append((f"odd:{s['speciesId']}", f"「{s['zh']}」近 7 天识别 {s['n']} 次，Perch 只支持 {s['support']}/{s['checked']}，"
                           f"可能是某种声音被系统性认错成它"))
    if sysinfo is not None:
        bad = [k for k, v in sysinfo.get("services", {}).items() if v != "active"]
        if bad:
            out.append(("services", "这些服务没在运行：" + "、".join(bad)))
        if sysinfo.get("tempC") is not None and sysinfo["tempC"] >= HOT_C:
            out.append(("hot", f"温度 {sysinfo['tempC']:.0f}°C，偏高"))
        if sysinfo.get("throttled") not in (None, "0x0"):
            out.append(("throttled", f"树莓派曾降频或供电不足（throttled={sysinfo['throttled']}）"))
        if sysinfo.get("diskPct") is not None and sysinfo["diskPct"] >= DISK_MAX:
            out.append(("disk", f"磁盘已用 {sysinfo['diskPct']}%"))
    relay_alive = push_tried_at is not None and now - push_tried_at <= timedelta(minutes=RELAY_ALIVE_MIN)
    if relay_alive and (push_ok_at is None or now - push_ok_at > timedelta(minutes=PUSH_STALE_MIN)):
        when = push_ok_at.astimezone(now.tzinfo).strftime("%m-%d %H:%M") if push_ok_at else "从未"
        out.append(("push", f"网站超过 {PUSH_STALE_MIN} 分钟没更新（最近一次成功推送：{when}），中转推送在报错"))
    return out


def weekly_markdown(st: dict, sysinfo: dict | None, probs: list[tuple[str, str]]) -> str:
    lines = [f"# 电台周报（{st['now'][:10]}）", ""]
    lines.append("**结论：" + ("一切正常。**" if not probs else f"有 {len(probs)} 个问题。**"))
    for _, p in probs:
        lines.append(f"- {p}")
    lines += ["", "## 每天识别条数", ""]
    lines += [f"- {d}：{n}" for d, n in st["daily"].items()]
    lines += ["", "## 双模型一致率（近 7 天，按 BirdNET 把握分档）", "",
              "| 把握 | 已复听 | Perch 支持 | 比例 |", "|---|---|---|---|"]
    for b in st["bands"]:
        rate = f"{b['support'] / b['n']:.0%}" if b["n"] else "—"
        lines.append(f"| {b['lo']:.2f}–{b['hi']:.2f} | {b['n']} | {b['support']} | {rate} |")
    lines += ["", "## 各种鸟（近 7 天，前 20）", "", "| 鸟 | 识别 | 已复听 | Perch 支持 |", "|---|---|---|---|"]
    for s in st["species"][:20]:
        lines.append(f"| {s['zh']} | {s['n']} | {s['checked']} | {s['support']} |")
    if sysinfo:
        lines += ["", "## 树莓派", "",
                  f"- 温度 {sysinfo.get('tempC')}°C，throttled={sysinfo.get('throttled')}，磁盘 {sysinfo.get('diskPct')}%",
                  f"- 已运行 {sysinfo.get('uptime')}"]
    return "\n".join(lines) + "\n"

"""减轻「待人工复核」：分流、按阵合并。

- 类群分流：哺乳动物（狗等）、人造声音（汽车、警报……）不进任何复核列表，也永远不上墙；
  昆虫、蛙类等单独一页（以后给昆虫世界用），不和鸟混在一起。
- 新物种：不在本地常见种名单里、本站又从没被人工确认过的鸟——罕见种和第一次出现的种只能靠人工确认才上墙，
  是电台最值得看的内容，单独置顶、不过期。（名单里的常见鸟没确认过也不算新物种，归「待人工复核」。）
- 其余待复核只列最近 FRESH_DAYS 天：没复核的本来就不上墙，留着只会让列表越积越长。数据不删，「全部」里仍在。
- 按阵合并：同一种鸟、前后间隔不超过 BOUT_GAP 秒的记录算同一阵（多半是同一只鸟连着叫），听一条、整阵一起标。
  一阵最长 BOUT_MAX 秒：鸟连着叫一个小时也会切成几阵，免得一次点击影响太多条（实测有过 75 条连成一阵）。
  按阵标的结果只决定上不上墙，不参与门槛校准（校准只用抽检）。
"""
from __future__ import annotations

from datetime import datetime, timedelta

EXCLUDED_GROUPS = {"Mammalia", "Anthropogenic", "Music"}
FRESH_DAYS = 3
BOUT_GAP = 180
BOUT_MAX = 600


def category(row, species) -> str:
    g = species.group(row["birdnet_sci"]) if species is not None else "Aves"
    if g == "Aves":
        return "bird"
    return "excluded" if g in EXCLUDED_GROUPS else "nonbird"


def confirmed_species(rows) -> set[str]:
    return {r["species_id"] for r in rows if r["decision"] == "correct"}


def is_fresh(row, now: datetime | None = None) -> bool:
    now = now or datetime.now().astimezone()
    t = datetime.fromisoformat(str(row["time"]))
    if t.tzinfo is None:
        t = t.astimezone()
    return now - t <= timedelta(days=FRESH_DAYS)


def bouts(rows) -> list[list]:
    """把记录按「同种、间隔 ≤ BOUT_GAP 秒」分阵。返回的每阵按时间倒序，阵之间也按最新时间倒序。"""
    by_sp: dict[str, list] = {}
    for r in rows:
        by_sp.setdefault(r["species_id"], []).append(r)
    out = []
    for lst in by_sp.values():
        lst.sort(key=lambda r: str(r["time"]))
        cur, last, start = [], None, None
        for r in lst:
            t = datetime.fromisoformat(str(r["time"]))
            if last is not None and ((t - last).total_seconds() > BOUT_GAP or (t - start).total_seconds() > BOUT_MAX):
                out.append(cur)
                cur = []
            if not cur:
                start = t
            cur.append(r)
            last = t
        if cur:
            out.append(cur)
    for b in out:
        b.sort(key=lambda r: (str(r["time"]), r["id"]), reverse=True)
    out.sort(key=lambda b: str(b[0]["time"]), reverse=True)
    return out

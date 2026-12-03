"""抽检 + 按物种校准门槛：只信抽检、样本少不放、变差会收回、罕见种永远要人工、抽检配额与稳定顺序。"""
import sqlite3

from conftest import STATION, add
from reviewdesk import calibrate, db
from reviewdesk.feed import build_feed

BULBUL, WARBLER, GOOSE = "pycnonotus-sinensis", "phylloscopus-inornatus", "anser-caerulescens"
CFG = {"name": "测试站", "city": "示例市", "since": "2026-12-01", "model": "t"}


def fill(con, start, sp, n, conf, decision, sampled=True, time="2026-12-03T08:00:00+08:00"):
    for i in range(n):
        add(con, start + i, sp, conf, decision, time=time, sampled=sampled)


def spread(con, start, sp, per_band, confs=(0.90, 0.82, 0.77, 0.72), decision="correct", sampled=True):
    """随机抽检会覆盖各个把握区间：每段放 per_band 条。"""
    i = start
    for c in confs:
        fill(con, i, sp, per_band, c, decision, sampled=sampled)
        i += per_band
    return i


def thr(con, rule):
    return calibrate.thresholds(db.all_rows(con), rule)


def test_wilson():
    assert calibrate.wilson_lower(0, 0) == 0
    assert 0.83 < calibrate.wilson_lower(20, 20) < 0.85      # 20 条全对，下界还不到 0.85
    assert calibrate.wilson_lower(25, 25) > 0.85


def test_common_species_starts_at_base(con, rule):
    t = thr(con, rule)
    assert t[BULBUL] == rule.min_confidence and GOOSE not in t and WARBLER not in t


def test_enough_sampled_correct_lowers_threshold(con, rule):
    spread(con, 1, BULBUL, 12)                                   # 0.90 / 0.82 / 0.77 / 0.72 各 12 条全对
    assert thr(con, rule)[BULBUL] == 0.70


def test_unchecked_band_is_not_opened(con, rule):
    i = spread(con, 1, BULBUL, 12, confs=(0.90,))
    fill(con, i, BULBUL, 40, 0.72, "correct")                    # 核对过 0.90 和 0.72，0.80–0.85 没人听过 → 一档都不降
    assert thr(con, rule)[BULBUL] == rule.min_confidence
    spread(con, 100, BULBUL, 12, confs=(0.82,))                  # 补上 0.80–0.85 段 → 只降一档到 0.80（0.75–0.80 仍空）
    assert thr(con, rule)[BULBUL] == 0.80


def test_bad_band_stops_the_descent(con, rule):
    i = spread(con, 1, BULBUL, 12, confs=(0.90, 0.82, 0.77))
    fill(con, i, BULBUL, 6, 0.72, "correct")
    fill(con, i + 10, BULBUL, 6, 0.72, "wrong")                  # 0.70–0.75 这段一半是错的 → 停在 0.75
    assert thr(con, rule)[BULBUL] == 0.75


def test_twenty_is_not_enough(con, rule):
    fill(con, 1, BULBUL, 20, 0.70, "correct")
    assert thr(con, rule)[BULBUL] == rule.min_confidence


def test_unsampled_reviews_do_not_count(con, rule):
    spread(con, 1, BULBUL, 12, sampled=False)                   # 各段都有，但都是人挑着听的（有偏）→ 不算
    assert thr(con, rule)[BULBUL] == rule.min_confidence


def test_errors_keep_or_take_back_the_threshold(con, rule):
    spread(con, 1, BULBUL, 12)
    assert thr(con, rule)[BULBUL] == 0.70
    fill(con, 100, BULBUL, 5, 0.82, "wrong")                   # 抽检开始出错 → 收回
    assert thr(con, rule)[BULBUL] == rule.min_confidence


def test_unsure_counts_as_not_correct(con, rule):
    spread(con, 1, BULBUL, 12)
    fill(con, 100, BULBUL, 5, 0.82, "unsure")
    assert thr(con, rule)[BULBUL] == rule.min_confidence


def test_unlisted_species_promoted_only_with_strong_evidence(con, rule):
    fill(con, 1, WARBLER, 40, 0.90, "correct")
    assert WARBLER not in thr(con, rule)                        # 40 条全对下界 0.912，不到 0.92
    fill(con, 100, WARBLER, 10, 0.90, "correct")
    assert thr(con, rule)[WARBLER] == 0.85                      # 50 条：从 0.85 开始放行
    fill(con, 150, WARBLER, 12, 0.82, "correct")
    assert thr(con, rule)[WARBLER] == calibrate.PROMOTE_FLOOR  # 0.80–0.85 段也核对够了：降到 0.80，不再往下
    fill(con, 200, WARBLER, 30, 0.66, "correct")               # 低把握的再准也不会低于 0.80
    assert thr(con, rule)[WARBLER] == calibrate.PROMOTE_FLOOR


def test_rare_species_without_samples_never_auto(con, rule):
    add(con, 1, GOOSE, 0.99)
    f = build_feed(con, rule, CFG)
    assert f["detections"] == []


def test_feed_uses_calibrated_threshold(con, rule):
    spread(con, 1, BULBUL, 12)
    add(con, 500, BULBUL, 0.72, time="2026-12-03T09:00:00+08:00")   # 没复核、0.72：校准后自动放行
    add(con, 501, BULBUL, 0.60, time="2026-12-03T09:01:00+08:00")   # 低于 0.70：不放
    f = build_feed(con, rule, CFG)
    auto = [d for d in f["detections"] if d["review"] == "auto"]
    assert [d["confidence"] for d in auto] == [0.72]
    acc = {a["speciesId"]: a for a in f["speciesAccuracy"]}
    assert acc[BULBUL]["autoAt"] == 0.70


def test_sample_quota_stable_and_counts_done(con):
    for i in range(12):
        add(con, i + 1, BULBUL, 0.6, time=f"2026-12-03T08:{i:02d}:00+08:00")
    for i in range(3):
        add(con, 100 + i, WARBLER, 0.6, time=f"2026-12-03T09:{i:02d}:00+08:00")
    rows = db.all_rows(con)
    s1 = calibrate.sample(rows, today="2026-12-03")
    per = {}
    for r in s1:
        per[r["species_id"]] = per.get(r["species_id"], 0) + 1
    assert per == {BULBUL: 5, WARBLER: 3}
    assert [r["id"] for r in calibrate.sample(db.all_rows(con), today="2026-12-03")] == [r["id"] for r in s1]  # 刷新后不变
    picked = [r["id"] for r in s1 if r["species_id"] == BULBUL]
    db.set_review(con, picked[0], "correct", sampled=True)
    s2 = calibrate.sample(db.all_rows(con), today="2026-12-03")
    assert sum(r["species_id"] == BULBUL for r in s2) == 4        # 已抽检的计入当天配额
    assert picked[0] not in [r["id"] for r in s2]


def test_daily_species_and_stats(con, rule):
    add(con, 1, BULBUL, 0.95, time="2026-12-02T06:10:00+08:00")
    add(con, 2, BULBUL, 0.95, time="2026-12-03T06:40:00+08:00")
    add(con, 3, BULBUL, 0.95, time="2026-12-03T17:05:00+08:00")
    add(con, 4, BULBUL, 0.50, time="2026-12-03T17:06:00+08:00")      # 不上墙，不计
    f = build_feed(con, rule, CFG)
    assert f["dailySpecies"] == [{"day": "2026-12-03", "speciesId": BULBUL, "count": 2},
                                 {"day": "2026-12-02", "speciesId": BULBUL, "count": 1}]
    st = f["speciesStats"][0]
    assert (st["first"], st["last"], st["total"]) == ("2026-12-02T06:10:00+08:00", "2026-12-03T17:05:00+08:00", 3)
    assert st["hours"][6] == 2 and st["hours"][17] == 1 and sum(st["hours"]) == 3


def test_old_database_gets_sampled_column(tmp_path):
    p = tmp_path / "old.db"
    c = sqlite3.connect(p)
    c.executescript("""CREATE TABLE reviews (detection_id INTEGER PRIMARY KEY, decision TEXT NOT NULL,
        reviewer TEXT NOT NULL DEFAULT '站长', simulated INTEGER NOT NULL DEFAULT 0, note TEXT, decided_at TEXT NOT NULL);""")
    c.close()
    con = db.connect(p)
    assert "sampled" in {r[1] for r in con.execute("PRAGMA table_info(reviews)")}

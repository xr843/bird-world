"""自动体检：每条故障规则会红、正常时安静、提醒去重。"""
from datetime import datetime, timedelta, timezone

from conftest import add
from reviewdesk import db, health, watch

TZ = timezone(timedelta(hours=8))
NOON = datetime(2026, 12, 5, 12, 0, tzinfo=TZ)


class Species:
    def group(self, sci):
        return "Mammalia" if sci == "Canis familiaris" else "Aves"


def st(**over):
    base = {"now": NOON.isoformat(), "lastDetection": NOON.isoformat(), "lastHours": {"1": 50, "2": 90, "24": 900},
            "backlog": 10, "lastChecked": (NOON - timedelta(minutes=3)).isoformat(), "bands": [], "species": [], "daily": {}}
    return {**base, **over}


SYS_OK = {"services": {s: "active" for s in watch.SERVICES}, "tempC": 60.0, "throttled": "0x0", "diskPct": 30}


def keys(p):
    return [k for k, _ in p]


def test_all_quiet_when_healthy():
    assert health.problems(st(), SYS_OK, NOON - timedelta(minutes=5), NOON, None, NOON - timedelta(minutes=5)) == []


def test_daytime_silence_is_a_problem_but_night_is_not():
    quiet = st(lastHours={"1": 0, "2": 0, "24": 300})
    assert keys(health.problems(quiet, SYS_OK, NOON, NOON, None, NOON)) == ["quiet"]
    night = NOON.replace(hour=22)
    assert health.problems(quiet, SYS_OK, night, night, None, night) == []
    early = NOON.replace(hour=8)          # 7 点开始算，到 9 点才满 2 小时
    assert health.problems(quiet, SYS_OK, early, early, None, early) == []


def test_backlog_odd_species_and_system():
    s = st(backlog=health.BACKLOG_MAX + 1, lastChecked=(NOON - timedelta(hours=2)).isoformat(),
           species=[{"speciesId": "x", "zh": "怪鸟", "n": 40, "checked": 30, "support": 4},
                    {"speciesId": "y", "zh": "正常鸟", "n": 40, "checked": 30, "support": 20},
                    {"speciesId": "z", "zh": "样本少", "n": 10, "checked": 10, "support": 0}]
           )
    bad_sys = {"services": {"birdnet-go.service": "inactive"}, "tempC": 76.0, "throttled": "0x50000", "diskPct": 90}
    assert keys(health.problems(s, bad_sys, NOON, NOON, None, NOON)) == \
        ["backlog", "odd:x", "services", "hot", "throttled", "disk"]


def test_backlog_while_catching_up_is_not_a_problem():
    s = st(backlog=5000)                               # 积压很多，但 3 分钟前还在复听
    assert health.problems(s, SYS_OK, NOON, NOON, None, NOON) == []
    assert keys(health.problems(st(backlog=5000, lastChecked=None), SYS_OK, NOON, NOON, None, NOON)) == ["backlog"]


def test_push_stale_only_when_relay_is_running():
    old = NOON - timedelta(minutes=health.PUSH_STALE_MIN + 5)
    assert keys(health.problems(st(), SYS_OK, old, NOON, None, NOON - timedelta(minutes=2))) == ["push"]
    # 电脑刚睡醒：中转也很久没跑过 → 先不报
    assert health.problems(st(), SYS_OK, old, NOON, None, old) == []


def test_ssh_failure_short_circuits():
    assert keys(health.problems(None, None, None, NOON, "Connection timed out")) == ["ssh"]


def test_decide_needs_two_in_a_row_then_reminds_daily_and_reports_recovery():
    p = [("quiet", "没声音")]
    a, r, s = watch.decide(p, {}, NOON)
    assert (a, r) == ([], [])
    a, r, s = watch.decide(p, s, NOON + timedelta(minutes=30))
    assert a == ["没声音"]
    a, r, s = watch.decide(p, s, NOON + timedelta(hours=2))
    assert a == []                                     # 不重复刷屏
    a, r, s = watch.decide(p, s, NOON + timedelta(hours=25))
    assert a == ["没声音"]                             # 24 小时后再提醒一次
    a, r, s = watch.decide([], s, NOON + timedelta(hours=26))
    assert (a, r) == ([], ["没声音"])
    a, r, s = watch.decide([("x", "一次性抖动")], s, NOON)
    a, r, s = watch.decide([], s, NOON)
    assert (a, r) == ([], [])                          # 只出现一次的不提醒，也不报恢复


def test_parse_remote():
    out = ('{"now": "x", "backlog": 3}\n===SYS===\ntemp=61.2\'C\nthrottled=0x0\n 21%\nup 2 days, 3 hours\n'
           'svc birdnet-go.service active\nsvc bird-world-export.timer inactive\n')
    s, si = watch.parse_remote(out)
    assert s["backlog"] == 3
    assert si == {"services": {"birdnet-go.service": "active", "bird-world-export.timer": "inactive"},
                  "tempC": 61.2, "throttled": "0x0", "diskPct": 21, "uptime": "2 days, 3 hours"}


def test_stats_counts_backlog_bands_and_species(con):
    t = lambda m: (NOON - timedelta(minutes=m)).isoformat()   # noqa: E731
    add(con, 1, "pycnonotus-sinensis", 0.65, time=t(200))
    add(con, 2, "pycnonotus-sinensis", 0.90, time=t(150))
    add(con, 3, "pycnonotus-sinensis", 0.55, time=t(90))     # 1.5 小时前、没复听 → 积压
    add(con, 4, "pycnonotus-sinensis", 0.55, time=t(10))     # 10 分钟前没复听 → 还不算积压
    add(con, 5, "canis-familiaris", 0.8, sci="Canis familiaris", time=t(100))
    db.set_second_opinion(con, 1, "perch-v2", {"support": True, "top1_agree": True})
    db.set_second_opinion(con, 2, "perch-v2", {"support": False, "top1_agree": False})
    db.set_second_opinion(con, 5, "perch-v2", None, status="skipped")
    s = health.stats(con, Species(), now=NOON)
    assert s["backlog"] == 1 and s["lastChecked"]
    assert s["lastHours"]["2"] == 3 and s["lastHours"]["1"] == 1
    assert [(b["n"], b["support"]) for b in s["bands"]] == [(0, 0), (1, 1), (0, 0), (1, 0)]
    assert [(x["speciesId"], x["n"], x["checked"], x["support"]) for x in s["species"]] == \
        [("pycnonotus-sinensis", 4, 2, 1)]                     # 狗不算
    assert "# 电台周报" in health.weekly_markdown(s, SYS_OK, [])

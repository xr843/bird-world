"""第二意见（Perch）：分数校准、支持判定、上墙规则、批处理的跳过与清理。"""
import io
import urllib.error

import numpy as np
import pytest

from conftest import add
from reviewdesk import db, feed, second_opinion as so
from reviewdesk.calibrate import thresholds
from reviewdesk.feed import build_feed, classify

STATION_CFG = {"name": "测试站", "city": "示例市", "since": "2026-11-29", "model": "BirdNET+ v3.0.1"}
LABELS = ["Pycnonotus sinensis", "Spilopelia chinensis", "Parus cinereus", "Engine", "Tarsiger cyanurus"]
INDEX = {s: i for i, s in enumerate(LABELS)}


def test_probs_rest_logit_matches_full_model():
    """区域模型去掉的类合并成一个 rest_logit；校准后分数应等于完整模型的 softmax。"""
    full = np.array([[2.0, 1.0, 0.5, -1.0, 3.0, 4.0]])  # 最后两类是「区域外」的
    keep = full[:, :4]
    rest = float(np.log(np.exp(full[0, 4:]).sum()))
    want = (np.exp(full) / np.exp(full).sum())[0, :4]
    assert np.allclose(so.probs(keep, rest), want)
    assert so.probs(keep, None).sum() == pytest.approx(1.0)  # 不校准就是普通 softmax


def test_probs_takes_max_over_windows():
    p = so.probs(np.array([[5.0, 0, 0, 0, 0], [0, 5.0, 0, 0, 0]]), None)
    assert p[0] == pytest.approx(p[1]) and p[0] > 0.9


def test_judge_support_by_score_or_rank():
    p = np.array([0.70, 0.12, 0.05, 0.08, 0.05])
    assert so.judge(p, LABELS, INDEX, "Pycnonotus sinensis") == {
        "own_p": 0.7, "top1": "Pycnonotus sinensis", "top1_p": 0.7, "support": True, "top1_agree": True, "known": True}
    r = so.judge(p, LABELS, INDEX, "Spilopelia chinensis")
    assert r["support"] and not r["top1_agree"]        # 0.12 ≥ SUPPORT_P
    r = so.judge(np.array([0.9, 0.01, 0.01, 0.01, 0.01, 0.0] + [0.0] * 0), LABELS, INDEX, "Tarsiger cyanurus")
    assert r["support"]                                 # 分数低但仍排进前 5


def test_judge_low_and_out_of_top_k_is_no_support():
    labels = [f"Sp {i}" for i in range(10)]
    idx = {s: i for i, s in enumerate(labels)}
    p = np.linspace(0.5, 0.01, 10)
    assert not so.judge(p, labels, idx, "Sp 9")["support"]


def test_judge_synonyms_and_unknown_species():
    p = np.array([0.1, 0.1, 0.6, 0.1, 0.1])
    assert so.judge(p, LABELS, INDEX, "Parus minor")["top1_agree"]   # BirdNET 的远东山雀 = Perch 的 Parus cinereus
    r = so.judge(p, LABELS, INDEX, "Pavo cristatus")
    assert not r["support"] and not r["known"]


def opinion(con, id, support, top1=False):
    db.set_second_opinion(con, id, "perch-v2", {"support": support, "top1_agree": top1, "own_p": 0.5,
                                                 "top1": "x", "top1_p": 0.5})


def rows_and_thr(con, rule):
    rows = [dict(r) for r in db.all_rows(con)]
    return {r["id"]: r for r in rows}, thresholds(rows, rule)


def test_agree_for_common_species(con, rule):
    add(con, 1, "pycnonotus-sinensis", 0.65)
    add(con, 2, "pycnonotus-sinensis", 0.55)          # 低于 AGREE_MIN_COMMON
    add(con, 3, "pycnonotus-sinensis", 0.65)          # Perch 不支持
    add(con, 4, "pycnonotus-sinensis", 0.65)          # 还没复听
    add(con, 5, "pycnonotus-sinensis", 0.90)          # 门槛放行优先
    opinion(con, 1, True); opinion(con, 2, True); opinion(con, 3, False); opinion(con, 5, True)
    r, thr = rows_and_thr(con, rule)
    assert [classify(r[i], thr) for i in (1, 2, 3, 4, 5)] == ["agree", None, None, None, "auto"]


def test_agree_for_unlisted_species_needs_top1(con, rule):
    add(con, 1, "phylloscopus-inornatus", 0.75)
    add(con, 2, "phylloscopus-inornatus", 0.75)
    add(con, 3, "phylloscopus-inornatus", 0.65)
    opinion(con, 1, True, top1=True); opinion(con, 2, True, top1=False); opinion(con, 3, True, top1=True)
    r, thr = rows_and_thr(con, rule)
    assert "phylloscopus-inornatus" not in thr
    assert [classify(r[i], thr) for i in (1, 2, 3)] == ["agree", None, None]


def test_human_wrong_or_unsure_beats_agree(con, rule):
    add(con, 1, "pycnonotus-sinensis", 0.9, decision="wrong")
    add(con, 2, "pycnonotus-sinensis", 0.9, decision="unsure")
    opinion(con, 1, True, True); opinion(con, 2, True, True)
    r, thr = rows_and_thr(con, rule)
    assert classify(r[1], thr) is None and classify(r[2], thr) is None


def test_feed_carries_agree_and_tally_counts_it(con, rule):
    add(con, 1, "pycnonotus-sinensis", 0.65)
    add(con, 2, "pycnonotus-sinensis", 0.65)
    opinion(con, 1, True)
    f = build_feed(con, rule, STATION_CFG)
    assert [d["review"] for d in f["detections"]] == ["agree"]
    t = f["dailyTally"][0]
    assert (t["heard"], t["published"], t["pending"]) == (2, 1, 1)
    from reviewdesk.schema import validate_feed
    validate_feed(f)


class FakePerch:
    def __init__(self):
        self.calls = []

    def check(self, audio, sci):
        self.calls.append((audio, sci))
        return {"support": True, "top1_agree": True, "own_p": 0.8, "top1": sci, "top1_p": 0.8, "known": True}


class Species:
    def group(self, sci):
        return "Mammalia" if sci == "Canis familiaris" else "Aves"


def test_run_skips_nonbirds_marks_missing_and_is_idempotent(con, monkeypatch):
    add(con, 1, "pycnonotus-sinensis", 0.6, time="2026-12-05T08:00:00+08:00")
    add(con, 2, "canis-familiaris", 0.8, sci="Canis familiaris", time="2026-12-05T08:01:00+08:00")
    add(con, 3, "spilopelia-chinensis", 0.6, time="2026-12-05T08:02:00+08:00")

    def fake_open(url, timeout):
        if url.endswith("/3"):
            raise urllib.error.HTTPError(url, 404, "gone", {}, None)
        return io.BytesIO(b"wav:" + url.encode())

    monkeypatch.setattr(so.urllib.request, "urlopen", fake_open)
    p = FakePerch()
    res = so.run(con, p, lambda i: f"http://x/audio/{i}", Species(), log=lambda m: None)
    assert res == {"checked": 1, "skipped": 1, "missing": 1, "error": 0}
    assert p.calls == [(b"wav:http://x/audio/1", "Pycnonotus sinensis")]
    st = dict(con.execute("SELECT detection_id, status FROM second_opinions").fetchall())
    assert st == {1: "ok", 2: "skipped", 3: "missing"}
    assert so.run(con, p, lambda i: f"http://x/audio/{i}", Species(), log=lambda m: None) == \
        {"checked": 0, "skipped": 0, "missing": 0, "error": 0}


def test_run_stops_when_birdnetgo_unreachable(con, monkeypatch):
    add(con, 1, "pycnonotus-sinensis", 0.6)

    def down(url, timeout):
        raise urllib.error.URLError("refused")

    monkeypatch.setattr(so.urllib.request, "urlopen", down)
    assert so.run(con, FakePerch(), lambda i: "u", Species(), log=lambda m: None)["error"] == 1
    assert con.execute("SELECT COUNT(*) FROM second_opinions").fetchone()[0] == 0   # 下次重试


def test_judge_support_by_score_even_outside_top_k():
    """录音里同时有好几种鸟在叫：这种鸟分数够高（≥ SUPPORT_P）就算支持，哪怕排在前 5 名之外。"""
    labels = [f"Sp {i}" for i in range(8)]
    idx = {s: i for i, s in enumerate(labels)}
    p = np.array([0.16, 0.15, 0.15, 0.15, 0.15, 0.12, 0.01, 0.01])
    assert so.judge(p, labels, idx, "Sp 5")["support"]

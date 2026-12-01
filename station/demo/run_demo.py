"""端到端演示：BirdNET-Go 识别 → 复核台拉取 → 模拟人工复核 → 导出 feed.json → 校验。

前提：BirdNET-Go 已在跑，且 sim/feed_udp.py 已把 eval/ 的录音推完（时间表在 var/schedule.json）。
本脚本通过复核台自己的 HTTP API 做所有事，和真人用网页时走的是同一条路。

「模拟复核」= 按录音文件名里的 iNaturalist 社区鉴定判对错，不是真人听过。
它比真人更死板：录音里如果真的混着别的鸟，它也会判「错」。所有模拟复核在库里都标了 simulated=1，
导出的 station.name 含「演示」。

用法：.venv/bin/python demo/run_demo.py [--pending 20] [--spot 5] [--public]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.request
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

STATION = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(STATION))
from reviewdesk.schema import validate_feed  # noqa: E402

CFG = STATION / "demo" / "station.demo.toml"
PORT = 8767  # 与 station.demo.toml 的 [server].port 一致，避开正式的 8766
API = f"http://127.0.0.1:{PORT}"
REVIEWER = "模拟复核（按录音文件名的社区鉴定）"


TOKEN_FILE = STATION / "var" / "demo.token"


def call(method: str, path: str, body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else (b"{}" if method == "POST" else None)
    headers = {"Content-Type": "application/json"}
    if TOKEN_FILE.exists():  # 复核台首次启动时生成口令文件；脚本用 Bearer 头，不放进网址
        headers["Authorization"] = "Bearer " + TOKEN_FILE.read_text(encoding="utf-8").strip()
    req = urllib.request.Request(API + path, data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def clip_of(item: dict, clips: list, tol: float = 6.0) -> int | None:
    """识别时间（BirdNET-Go timestamp）落在哪段录音里；不在任何一段内时取最近的一段，
    但离它超过 tol 秒（静音间隙里）就返回 None。推流和识别之间有几秒延迟，所以要留容差。"""
    t = datetime.fromisoformat(item["time"])
    best, gap = None, 1e9
    for i, c in enumerate(clips):
        a, b = datetime.fromisoformat(c["start"]), datetime.fromisoformat(c["end"])
        d = 0.0 if a <= t <= b else min(abs((t - a).total_seconds()), abs((t - b).total_seconds()))
        if d < gap:
            best, gap = i, d
    return best if gap <= tol else None


def background_species() -> dict[str, set[str]]:
    """离线评测（eval/result_3.0_geo.json）里，每条录音中 BirdNET 3.0 以 ≥0.5 置信听到的「别的鸟」。
    iNaturalist 录音常混着别的鸟叫；模拟复核遇到这些种不判「错」，判「不确定」——真人复核员也无法单凭文件名确认。"""
    f = STATION.parent / "eval" / "result_3.0_geo.json"
    if not f.exists():
        return {}
    return {Path(r["file"]).name: set(r["others_ge50"]) for r in json.loads(f.read_text(encoding="utf-8"))}


def simulate(sci: str, clip: dict | None, bg: dict[str, set[str]]) -> str:
    if clip is None:
        return "unsure"
    if sci == clip["truthSci"]:
        return "correct"
    return "unsure" if sci in bg.get(clip["file"], set()) else "wrong"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pending", type=int, default=20, help="模拟复核多少条「待人工」记录")
    ap.add_argument("--spot", type=int, default=5, help="再抽查多少条「将自动放行」的记录")
    ap.add_argument("--public", action="store_true", help="同时写 public/station/demo-feed.json（网站在电台还没推送真实数据时显示它）")
    a = ap.parse_args()

    sched = json.loads((STATION / "var" / "schedule.json").read_text(encoding="utf-8"))
    bg = background_species()
    if sched.get("timing") != "measured" and sched.get("mediaS"):
        # 旧版推流脚本只记了总漂移：按匀速漂移把每段录音的时间等比拉长
        t0, k = datetime.fromisoformat(sched["startedAt"]), sched["wallS"] / sched["mediaS"]
        for c in sched["clips"]:
            c["start"] = (t0 + timedelta(seconds=c["startS"] * k)).isoformat()
            c["end"] = (t0 + timedelta(seconds=c["endS"] * k)).isoformat()
    db = STATION / "var" / "demo.db"
    if db.exists():
        db.unlink()  # 每次演示从空库开始，结果可复现
    srv = subprocess.Popen([sys.executable, "-m", "reviewdesk.cli", "-c", str(CFG), "serve", "--poll", "0"],
                           cwd=STATION, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    try:
        for _ in range(50):
            try:
                call("GET", "/api/stats")
                break
            except OSError:
                time.sleep(0.2)
        polled = call("POST", "/api/poll")
        before = call("GET", "/api/stats")["counts"]
        pending, auto = call("GET", "/api/queue?view=pending"), call("GET", "/api/queue?view=auto")
        todo = [("pending", x) for x in pending[: a.pending]] + [("auto", x) for x in auto[: a.spot]]
        log = []
        for kind, it in todo:
            ci = clip_of(it, sched["clips"])
            clip = None if ci is None else sched["clips"][ci]
            truth = clip and clip["truthSci"]
            decision = simulate(it["sci"], clip, bg)
            call("POST", "/api/reviews", {"detectionId": it["id"], "decision": decision,
                                          "reviewer": REVIEWER, "simulated": True})
            log.append({"id": it["id"], "queue": kind, "sci": it["sci"], "confidence": it["confidence"],
                        "truth": truth, "decision": decision, "rule": it["rule"]})
        out = STATION / "demo" / "feed.json"
        exp = call("POST", "/api/export", {"path": str(out)})
        if a.public:
            call("POST", "/api/export", {"path": str(STATION.parent / "public" / "station" / "demo-feed.json")})
        stats = call("GET", "/api/stats")
        call_all = call("GET", "/api/queue?view=all")
    finally:
        srv.terminate()
        srv.wait()

    # 实时链路的「第一答案正确率」：每段录音取落在它时间段里置信最高的识别，与社区鉴定比，
    # 便于和 eval/ 的离线数字（3.0 + 地理过滤 82%）对照。
    all_items = call_all
    per_clip = {}
    for it in all_items:
        c = clip_of(it, sched["clips"])
        if c is not None and (c not in per_clip or it["confidence"] > per_clip[c]["confidence"]):
            per_clip[c] = it
    clips = sched["clips"]
    top1_ok = sum(1 for i, it in per_clip.items() if it["sci"] == clips[i]["truthSci"])

    f = json.loads(out.read_text(encoding="utf-8"))
    validate_feed(f)
    assert "演示" in f["station"]["name"]
    rev = Counter(d["review"] for d in f["detections"])
    summary = {
        "note": "演示数据：音源是 eval/ 的 iNaturalist 录音，复核是脚本按文件名模拟的，不是真实监测站数据。",
        "clipsFed": len(sched["clips"]), "ingested": polled["seen"],
        "queuesBeforeReview": before,
        "simulatedReviews": {f"{q}/{d}": n for (q, d), n in sorted(Counter((x["queue"], x["decision"]) for x in log).items())},
        "pipelineTop1": {"clipsWithDetection": len(per_clip), "top1Correct": top1_ok, "clips": len(clips)},
        "feed": {"detections": len(f["detections"]), "confirmed": rev["confirmed"], "auto": rev["auto"]},
        "speciesAccuracy": stats["speciesAccuracy"],
        "reviews": log,
    }
    (STATION / "demo" / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("reviews", "speciesAccuracy")},
                     ensure_ascii=False, indent=1))
    print(f"feed 校验通过：{out}（{exp['detections']} 条）")
    return 0


if __name__ == "__main__":
    sys.exit(main())

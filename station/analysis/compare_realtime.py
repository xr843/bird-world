"""把 BirdNET-Go 实时识别逐条录音归位，与离线基准对比。

每路 UDP 流（sim-k）有自己的时间表 var/exp/schedule-k.json（推流脚本按实测进度校正过），
录音之间留 20 秒静音，所以识别落在 [开始, 结束+12 秒] 内就归这条录音，没有歧义。

用法：python compare_realtime.py <offline_per_clip.json> <名字=BirdNET-Go地址> ...
"""
import json
import sys
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

S = Path(__file__).resolve().parent.parent
SYN = {"Streptopelia chinensis": "Spilopelia chinensis", "Turdus merula": "Turdus mandarinus",
       "Parus cinereus": "Parus minor"}
TAIL = 12


def norm(s):
    return SYN.get(s, s)


def offline_top(rec, min_conf):
    sc = {}
    for k, v in rec["scores"].items():
        sc[norm(k)] = max(sc.get(norm(k), 0), v)
    top = max(sc.items(), key=lambda kv: kv[1]) if sc else (None, 0)
    return (top[0] if top[1] >= min_conf else None), sc


def realtime(base):
    with urllib.request.urlopen(f"{base}/api/v2/detections?numResults=1000&sortBy=date_asc", timeout=30) as r:
        dets = json.load(r)["data"]
    clips = {}
    for k in range(4):
        p = S / "var/exp" / f"schedule-{k}.json"
        if p.exists():
            for c in json.loads(p.read_text())["clips"]:
                clips.setdefault(f"sim-{k}", []).append(c)
    per, orphan = {}, 0
    for d in dets:
        t = datetime.fromisoformat(d["timestamp"])
        hit = None
        for c in clips.get(d["source"]["displayName"], []):
            if datetime.fromisoformat(c["start"]) <= t <= datetime.fromisoformat(c["end"]) + timedelta(seconds=TAIL):
                hit = c
                break
        if hit is None:
            orphan += 1
            continue
        per.setdefault(hit["file"], []).append((norm(d["scientificName"]), d["confidence"]))
    return per, orphan, len(dets)


def main():
    offline = json.loads(Path(sys.argv[1]).read_text())
    report = {}
    for arg in sys.argv[2:]:
        name, base = arg.split("=", 1)
        per, orphan, n = realtime(base)
        rows, ok = [], 0
        for f, rec in offline.items():
            truth = f.split("__")[0].replace("_", " ")
            got = per.get(f, [])
            top = max(got, key=lambda x: x[1]) if got else (None, 0)
            ok += top[0] == truth
            off_top, sc = offline_top(rec, 0.1)
            rows.append({"file": f, "truth": truth, "durS": rec["durS"], "rtTop": top[0], "rtConf": top[1],
                         "rtTruthConf": max([c for s, c in got if s == truth], default=0),
                         "offTop": off_top, "offTruthConf": sc.get(truth, 0), "rtN": len(got)})
        report[name] = {"detections": n, "orphans": orphan, "clipsWithDetection": sum(1 for r in rows if r["rtN"]),
                        "top1Correct": ok, "clips": len(rows), "rows": rows}
        print(f"{name}: 识别 {n} 条（未归位 {orphan}），有识别的录音 {report[name]['clipsWithDetection']}/88，"
              f"第一答案正确 {ok}/88")
    out = S / "var/exp/compare.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1))
    print("明细 →", out)


if __name__ == "__main__":
    main()

"""选录音：BirdNET 3.0 确认剪下的那段里真是目标鸟。

流程（对全部物种批量做，BirdNET 每轮只加载一次）：
1. 候选：iNaturalist 中国境内研究级、开放许可的有声观察（沪苏浙优先，同一录音者只取一条）。
2. 分轮下载原始录音并整段跑 BirdNET 3.0；每条在 3 秒网格上挑出目标鸟置信度最高的 ≤20 秒窗口。
   第一轮每种最多 ROUNDS[0] 条候选；还凑不够 3 条合格的，再下到 ROUNDS[1] 条。
3. 窗口内目标鸟最高置信度 ≥ 0.3 的算合格，按置信度从高到低剪出片段，
   再对剪好的 MP3 单独跑一遍 BirdNET，用这个数作 modelConfidence（就是网站上播放的那段）。
4. 剪好后复核仍 ≥ 0.3 的，取前 3 条。一条都没有的，保留复核分数最高的一条，如实写出它的低分。
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from . import audio, detect, inat
from .http import CACHE_DIR, get_file
from .licenses import recording_license_ok

PER_SPECIES = 3
ROUNDS = (6, 14)
SPARES = 2


def log(*a) -> None:
    print(*a, flush=True)


def candidates(tid: int) -> list[tuple[dict, dict]]:
    obs = inat.sound_observations(tid, per_page=100)
    east = set(inat.EAST_CHINA)
    obs = sorted(obs, key=lambda o: 0 if east & set(o.get("place_ids") or []) else 1)
    out, users = [], set()
    for o in obs:
        login = o["user"]["login"]
        if login in users:
            continue
        snd = next((s for s in o.get("sounds") or []
                    if recording_license_ok(s.get("license_code")) and s.get("file_url")
                    and not s.get("hidden") and not s.get("flags")), None)
        if snd is None:
            continue
        out.append((o, snd))
        users.add(login)
    return out


def pick_all(specs: list[dict], prov: dict[int, str], media: Path) -> dict[str, list[dict]]:
    """specs: [{"sid", "tid", "labels"}]。返回 {sid: [Recording 字典]}。"""
    st = {s["sid"]: {"spec": s, "cands": candidates(s["tid"]), "idx": 0, "scored": []} for s in specs}

    # ---- 1. 分轮下载 + 整段推理 ----
    for limit in ROUNDS:
        batch = []
        for sid, x in st.items():
            ok = sum(1 for c in x["scored"] if c["srcConf"] >= detect.MIN_CONF)
            if ok >= PER_SPECIES:
                continue
            while x["idx"] < min(limit, len(x["cands"])):
                o, snd = x["cands"][x["idx"]]
                x["idx"] += 1
                try:
                    src = get_file(snd["file_url"], sub="sounds")
                    wav = detect.to_wav(src)
                    dur = audio.probe_duration(wav)
                except Exception as e:  # 坏文件、格式不支持
                    log(f"    跳过录音 {snd['id']}: {e}")
                    continue
                if dur < 1.5:
                    continue
                batch.append((sid, {"obs": o, "snd": snd, "src": src, "wav": wav, "total": dur}))
        if not batch:
            continue
        log(f"  BirdNET 整段推理 {len(batch)} 条（候选上限 {limit}）…")
        preds = detect.predict([c["wav"] for _, c in batch])
        for sid, c in batch:
            labels = set(st[sid]["spec"]["labels"])
            c["start"], c["dur"], c["srcConf"] = detect.best_window(preds[str(c["wav"])], labels, c["total"])
            st[sid]["scored"].append(c)

    # ---- 2. 剪片段 + 复核 ----
    clip_dir = CACHE_DIR / "clips"
    to_check = []
    for sid, x in st.items():
        ranked = sorted(x["scored"], key=lambda c: -c["srcConf"])
        ok = [c for c in ranked if c["srcConf"] >= detect.MIN_CONF][:PER_SPECIES + SPARES]
        x["short"] = ok or ranked[:2]
        for c in x["short"]:
            c["clip"] = clip_dir / f"{c['snd']['id']}_{c['start']:.2f}_{c['dur']:.2f}.mp3"
            if not c["clip"].exists():
                audio.transcode(c["src"], c["clip"], c["start"], c["dur"])
            to_check.append((sid, c))
    log(f"  BirdNET 复核剪好的片段 {len(to_check)} 条 …")
    preds = detect.predict([c["clip"] for _, c in to_check])
    for sid, c in to_check:
        labels = set(st[sid]["spec"]["labels"])
        c["clipConf"] = max((r[3] for r in preds[str(c["clip"])] if r[2] in labels), default=0.0)

    # ---- 3. 定稿、复制到 public ----
    out: dict[str, list[dict]] = {}
    for sid, x in st.items():
        good = [c for c in x["short"] if c["clipConf"] >= detect.MIN_CONF][:PER_SPECIES]
        if not good and x["short"]:
            good = [max(x["short"], key=lambda c: c["clipConf"])]
        recs = []
        for n, c in enumerate(good, 1):
            mp3 = media / "audio" / f"{sid}-{n}.mp3"
            spec = media / "spectro" / f"{sid}-{n}.webp"
            meta = CACHE_DIR / "trim" / f"{sid}-{n}.json"
            key = {"clip": c["clip"].name, "v": 5}
            if not (mp3.exists() and spec.exists() and meta.exists() and json.loads(meta.read_text()) == key):
                mp3.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(c["clip"], mp3)
                audio.spectrogram(mp3, spec)
                meta.parent.mkdir(parents=True, exist_ok=True)
                meta.write_text(json.dumps(key))
            o, snd = c["obs"], c["snd"]
            rec = {"file": f"/media/audio/{sid}-{n}.mp3", "spectrogram": f"/media/spectro/{sid}-{n}.webp",
                   "durationS": round(audio.probe_duration(mp3), 1),
                   "license": snd["license_code"].lower(), "author": o["user"]["login"],
                   "sourceUrl": f"https://www.inaturalist.org/observations/{o['id']}"}
            place = next((prov[p] for p in (o.get("place_ids") or []) if p in prov), None)
            if place:
                rec["place"] = place
            if o.get("observed_on"):
                rec["month"] = int(o["observed_on"][5:7])
            rec["modelConfidence"] = round(float(c["clipConf"]), 2)
            rec["_attribution"] = snd.get("attribution", "")
            rec["_trim"] = [c["start"], c["dur"]]
            recs.append(rec)
        out[sid] = recs
        tried = len(x["scored"])
        log(f"  {sid}: 试了 {tried} 条，合格 {sum(1 for c in x['short'] if c['clipConf'] >= detect.MIN_CONF)}，"
            f"采用 {len(recs)}，置信度 {[r['modelConfidence'] for r in recs]}")
    return out

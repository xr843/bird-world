"""模拟监测站的麦克风：把一批录音按真实时间速度，经 UDP（MPEG-TS/AAC）推给 BirdNET-Go。

BirdNET-Go 的 realtime.rtsp.streams 支持 type=udp，它用 ffmpeg 监听 udp://127.0.0.1:端口。
本脚本先把录音拼成**一个**长 wav 文件（每段之间插静音），再用 ffmpeg -re 按实时速度推流，
同时写一份「几点几分在放哪条录音」的时间表，供演示时核对答案。

为什么先拼成一个文件：第一版直接用 concat 列表边读边推，32 分钟的音轨实际推了约 36 分钟
（2026-11-29 实测），越往后时间表越对不上；原因推测是 ffmpeg 切换文件时的停顿累积。推流时还会用 -progress
记录实际播放进度，结束时把实测的漂移写进时间表。

用法：python sim/feed_udp.py <录音目录> [--port 5600] [--gap 4] [--limit N] [--schedule 输出.json]
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path


def duration(p: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
        capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("wav_dir", type=Path)
    ap.add_argument("--port", type=int, action="append",
                    help="UDP 端口，可给多次：同一路音频同时推给几个 BirdNET-Go（做对照实验用）。默认 5600")
    ap.add_argument("--shard", default="", help="k/n：只推第 k 份（0 起），把录音分给 n 路并行推，缩短实验时间")
    ap.add_argument("--gap", type=float, default=4.0, help="两段录音之间的静音秒数")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--schedule", type=Path, default=Path("var/schedule.json"))
    a = ap.parse_args()

    ports = a.port or [5600]
    files = sorted(a.wav_dir.glob("*.wav"))
    if a.shard:
        k, n = map(int, a.shard.split("/"))
        files = files[k::n]
    if a.limit:
        files = files[: a.limit]
    if not files:
        print("没有找到 .wav", file=sys.stderr)
        return 1

    tmp = Path(tempfile.mkdtemp(prefix="bw-feed-"))
    silence = tmp / "silence.wav"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    "anullsrc=r=48000:cl=mono", "-t", str(a.gap), "-c:a", "pcm_s16le", str(silence)], check=True)
    lst = tmp / "list.txt"
    entries, offset = [], a.gap  # 开头先放一段静音，给 BirdNET-Go 的 ffmpeg 留出接上流的时间
    lines = [f"file '{silence}'"]
    for f in files:
        d = duration(f)
        entries.append({"file": f.name, "startS": round(offset, 3), "endS": round(offset + d, 3),
                        "truthSci": f.name.split("__")[0].replace("_", " ")})
        lines += [f"file '{f.resolve()}'", f"file '{silence}'"]
        offset += d + a.gap
    lst.write_text("\n".join(lines) + "\n")

    full = tmp / "full.wav"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", str(full)], check=True)
    real_total = duration(full)

    start = datetime.now(timezone.utc)
    a.schedule.parent.mkdir(parents=True, exist_ok=True)
    for e in entries:
        e["start"] = (start + timedelta(seconds=e["startS"])).isoformat()
        e["end"] = (start + timedelta(seconds=e["endS"])).isoformat()
    a.schedule.write_text(json.dumps({"startedAt": start.isoformat(), "ports": ports, "shard": a.shard, "gapS": a.gap,
                                      "totalS": round(offset, 1), "clips": entries},
                                     ensure_ascii=False, indent=1))
    print(f"推流 {len(files)} 段录音，约 {offset/60:.1f} 分钟 → UDP {ports}；时间表 {a.schedule}", flush=True)
    urls = [f"udp://127.0.0.1:{p}?pkt_size=1316" for p in ports]
    out = (["-f", "mpegts", urls[0]] if len(urls) == 1 else
           ["-map", "0:a", "-f", "tee", "|".join(f"[f=mpegts]{u}" for u in urls)])
    cmd = ["ffmpeg", "-loglevel", "warning", "-re", "-i", str(full), "-c:a", "aac", "-b:a", "192k",
           "-progress", "pipe:1", "-nostats", *out]
    # 实测 -re 推流比实时慢约 11%（32 分钟音轨推了 36 分钟），所以边推边记「墙钟秒 ↔ 音轨秒」，
    # 结束后按实测进度把每段录音换算成真实的开始/结束时间。
    marks = [(0.0, 0.0)]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True)
    for line in proc.stdout:
        if line.startswith("out_time_us=") and line.strip() != "out_time_us=N/A":
            m = int(line.split("=")[1]) / 1e6
            if m > marks[-1][1]:
                marks.append(((datetime.now(timezone.utc) - start).total_seconds(), m))
    rc = proc.wait()
    wall = (datetime.now(timezone.utc) - start).total_seconds()

    def to_wall(media_s: float) -> float:
        for (w0, m0), (w1, m1) in zip(marks, marks[1:]):
            if m0 <= media_s <= m1:
                return w0 + (w1 - w0) * (media_s - m0) / (m1 - m0)
        return marks[-1][0] + (media_s - marks[-1][1])

    sched = json.loads(a.schedule.read_text())
    for e in sched["clips"]:
        e["start"] = (start + timedelta(seconds=to_wall(e["startS"]))).isoformat()
        e["end"] = (start + timedelta(seconds=to_wall(e["endS"]))).isoformat()
    sched.update(mediaS=round(real_total, 1), wallS=round(wall, 1), driftS=round(wall - real_total, 1),
                 timing="measured")
    a.schedule.write_text(json.dumps(sched, ensure_ascii=False, indent=1))
    print(f"推完：音轨 {real_total:.0f} 秒，实际用时 {wall:.0f} 秒，漂移 {wall - real_total:+.1f} 秒；"
          f"时间表已按实测进度校正", flush=True)
    shutil.rmtree(tmp, ignore_errors=True)  # 拼好的长音轨可能上百 MB
    return rc


if __name__ == "__main__":
    sys.exit(main())

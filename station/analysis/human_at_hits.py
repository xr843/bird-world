"""把 BirdNET-Go 日志里每次「人声命中」的时刻换算回推流音轨的位置，用同一个模型离线给那附近的 5 秒窗打 Homo sapiens 分。

用来回答：实时链路说有人声的地方，离线模型看同一段音频是不是也这么认为。
用法（eval/.venv）：python human_at_hits.py <schedule.json> <BirdNET-Go 日志目录> <wav目录> <model.onnx> <labels.txt>
"""
import glob
import json
import subprocess
import sys
from datetime import datetime

import numpy as np
import onnxruntime as ort

SR = 32000
sched_p, logdir, wavdir, model, labels_p = sys.argv[1:6]
s = json.load(open(sched_p))
labels = [l.rstrip("\n") for l in open(labels_p, encoding="utf-8")]
hi = labels.index("Homo sapiens_Human")
sess = ort.InferenceSession(model, providers=["CPUExecutionProvider"])
inp = sess.get_inputs()[0]
win = inp.shape[1]


def load(p):
    return np.frombuffer(subprocess.run(["ffmpeg", "-loglevel", "error", "-i", p, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                                        capture_output=True, check=True).stdout, np.float32)


# 重建推流的整条音轨（开头静音 + 每段录音 + 静音）
gap = int(s["gapS"] * SR)
parts, pos = [np.zeros(gap, np.float32)], gap
for c in s["clips"]:
    x = load(f"{wavdir}/{c['file']}")
    parts += [x, np.zeros(gap, np.float32)]
    pos += len(x) + gap
track = np.concatenate(parts)
# 墙钟 -> 音轨秒：用各段录音实测的开始/结束时间做分段线性插值
pts = sorted([(datetime.fromisoformat(c["start"]).timestamp(), c["startS"]) for c in s["clips"]] +
             [(datetime.fromisoformat(c["end"]).timestamp(), c["endS"]) for c in s["clips"]])
W, M = np.array([p[0] for p in pts]), np.array([p[1] for p in pts])

hits = []
for f in glob.glob(f"{logdir}/*.log"):
    for line in open(f, encoding="utf-8", errors="replace"):
        if '"human detection filtered"' in line or "human label hit" in line:
            j = json.loads(line)
            hits.append((j["hit_time"], j["confidence"]))
for ht, conf in sorted(set(hits)):
    t = datetime.fromisoformat(ht[:26] + ht[-6:]).timestamp()
    m = float(np.interp(t, W, M))
    best = 0.0
    for end in np.arange(m - 4, m + 4.01, 0.25):  # BirdNET-Go 把命中记在窗口末尾；容差 ±4 秒
        a = int((end - win / SR) * SR)
        if a < 0 or a + win > len(track):
            continue
        p = sess.run(["predictions"], {inp.name: track[a:a + win][None, :]})[0][0]
        best = max(best, float(p[hi]))
    clip = next((c["file"] for c in s["clips"] if c["startS"] - 5 <= m <= c["endS"] + 5), "静音间隙")
    print(f"实时 {conf:.3f}  离线附近最高 {best:.3f}  音轨 {m:7.1f}s  {clip}")

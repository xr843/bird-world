"""用 Google Perch v2 给监测站的识别做「第二意见」：两个独立模型对同一段录音的结论一致率。

用法: python cross_check_perch.py <sample.csv> <clips根目录> <perch.onnx> <perch_labels.txt> <输出.json>
sample.csv 列: id,sci,zh,conf,clip,time,decision（BirdNET 的识别；clip 是相对 clips根目录/2026/12/ 的文件名）

每段录音（约 15 秒）按 5 秒窗、2.5 秒步长切片，取每个物种在各窗里的最高概率（softmax）。
判定：
- top1 一致：Perch 全段最高分的物种 = BirdNET 的物种
- 支持：BirdNET 的物种在 Perch 里的最高概率 >= SUPPORT，或排进 Perch 前 5
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort

SR, WIN, HOP = 32000, 160000, 80000
SUPPORT = 0.10
SYN = {  # BirdNET 名 -> Perch（iNaturalist 分类）名，两边分类体系不同的种
    "Zosterops simplex": ["Zosterops simplex", "Zosterops japonicus"],
    "Spilopelia chinensis": ["Spilopelia chinensis", "Streptopelia chinensis"],
    "Parus minor": ["Parus minor", "Parus major"],
    "Pica serica": ["Pica serica", "Pica pica"],
    "Turdus mandarinus": ["Turdus mandarinus", "Turdus merula"],
    "Spodiopsar sericeus": ["Spodiopsar sericeus", "Sturnus sericeus"],
}


def load(path: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-ac", "1", "-ar", str(SR),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def windows(x: np.ndarray) -> np.ndarray:
    if len(x) < WIN:
        x = np.pad(x, (0, WIN - len(x)))
    starts = range(0, len(x) - WIN + 1, HOP)
    return np.stack([x[s:s + WIN] for s in starts])


def softmax(z: np.ndarray) -> np.ndarray:
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def main() -> None:
    sample, root, model, labels_path, out_path = sys.argv[1:6]
    labels = [l.rstrip("\n") for l in open(labels_path, encoding="utf-8")][1:]  # 第一行是表头
    index = {n: i for i, n in enumerate(labels)}
    sess = ort.InferenceSession(model, providers=["CPUExecutionProvider"])
    rows = list(csv.DictReader(open(sample, encoding="utf-8")))
    out, missing = [], set()
    for k, r in enumerate(rows):
        names = [n for n in SYN.get(r["sci"], [r["sci"]]) if n in index]
        if not names:
            missing.add(r["sci"])
        p = softmax(sess.run(["label"], {"inputs": windows(load(Path(root) / "2026/12" / r["clip"]))})[0]).max(axis=0)
        order = np.argsort(-p)
        top5 = [labels[i] for i in order[:5]]
        own = max((float(p[index[n]]) for n in names), default=0.0)
        out.append({**r, "perch_top1": labels[order[0]], "perch_top1_p": float(p[order[0]]),
                    "perch_top5": top5, "perch_own_p": own,
                    "top1_agree": labels[order[0]] in names,
                    "support": own >= SUPPORT or any(n in top5 for n in names)})
        if (k + 1) % 20 == 0:
            print(f"{k + 1}/{len(rows)}", file=sys.stderr, flush=True)
    json.dump({"rows": out, "missing_in_perch": sorted(missing)}, open(out_path, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()

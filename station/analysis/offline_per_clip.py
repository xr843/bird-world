"""逐条录音的离线基准：用 BirdNET-Go 装的同一个 BirdNET+ 3.0.1 ONNX 文件，按 eval/eval_onnx.py 的口径
（5 秒不重叠切片、sigmoid、地理名单过滤）算每条录音里每个物种的最高置信度。

地理名单直接取 BirdNET-Go 当前生效的那份（/api/v2/range/species/list），保证两边过滤口径一致。
用法（需 numpy + onnxruntime，可用 eval/.venv）：
  python offline_per_clip.py <wav目录> <model.onnx> <labels.txt> <range.json> <输出.json>
"""
import glob
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort

SR = 32000


def load(path):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def main():
    wav_dir, model, labels_path, range_json, out = sys.argv[1:6]
    labels = [l.rstrip("\n").split("_")[0] for l in open(labels_path, encoding="utf-8")]
    rng = json.load(open(range_json))
    allowed = {s.get("scientificName") or s.get("scientific_name") for s in rng["species"]}
    sess = ort.InferenceSession(model, providers=["CPUExecutionProvider"])
    inp = sess.get_inputs()[0]
    win = inp.shape[1]
    res = {}
    for f in sorted(glob.glob(f"{wav_dir}/*.wav")):
        x = load(f)
        segs = [x[i:i + win] for i in range(0, max(len(x), 1), win)]
        segs = np.stack([np.pad(s, (0, win - len(s))) for s in segs]).astype(np.float32)
        p = sess.run(["predictions"], {inp.name: segs})[0]
        if p.max() > 1 or p.min() < 0:
            p = 1 / (1 + np.exp(-p))
        best = p.max(axis=0)
        sc = {labels[i]: round(float(best[i]), 4) for i in np.argsort(-best)[:30] if labels[i] in allowed}
        res[Path(f).name] = {"durS": round(len(x) / SR, 2), "windows": len(segs), "scores": sc}
    Path(out).write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print(f"{len(res)} 条 → {out}；窗口 {win / SR:.0f} 秒")


if __name__ == "__main__":
    main()

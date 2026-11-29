"""每条录音的 Homo sapiens 最高分，三种切窗法对比：
  grid   —— 5 秒不重叠、从 0 开始（eval/eval_onnx.py 的切法）
  inside —— 每 0.5 秒滑一次，窗口完全落在录音内部
  edge   —— 前后各补 20 秒数字静音（和推流一样），窗口可以跨过「静音→录音」的边界
用法（eval/.venv）：python human_sliding.py <wav目录> <model.onnx> <labels.txt> <输出.json>
"""
import glob
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort

SR = 32000
wavdir, model, labels_p, out = sys.argv[1:5]
labels = [l.rstrip("\n") for l in open(labels_p, encoding="utf-8")]
hi = labels.index("Homo sapiens_Human")
sess = ort.InferenceSession(model, providers=["CPUExecutionProvider"])
inp = sess.get_inputs()[0]
win, step = inp.shape[1], SR // 2


def score(x, starts):
    best = 0.0
    for i in range(0, len(starts), 64):
        b = np.stack([np.pad(x[a:a + win], (0, max(0, win - len(x[a:a + win])))) for a in starts[i:i + 64]]).astype(np.float32)
        best = max(best, float(sess.run(["predictions"], {inp.name: b})[0][:, hi].max()))
    return best


res = {}
for f in sorted(glob.glob(f"{wavdir}/*.wav")):
    x = np.frombuffer(subprocess.run(["ffmpeg", "-loglevel", "error", "-i", f, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                                     capture_output=True, check=True).stdout, np.float32)
    grid = score(x, list(range(0, len(x), win)))
    inside = score(x, list(range(0, max(len(x) - win, 0) + 1, step)))
    pad = np.concatenate([np.zeros(20 * SR, np.float32), x, np.zeros(20 * SR, np.float32)])
    edge = score(pad, list(range(15 * SR, 20 * SR + len(x), step)))
    res[Path(f).name] = {"grid": round(grid, 4), "inside": round(inside, 4), "edge": round(edge, 4)}
Path(out).write_text(json.dumps(res, indent=1))
for k in ("grid", "inside", "edge"):
    v = [r[k] for r in res.values()]
    print(k, "≥0.05:", sum(a >= 0.05 for a in v), "≥0.1:", sum(a >= 0.1 for a in v), "≥0.5:", sum(a >= 0.5 for a in v), "/", len(v))

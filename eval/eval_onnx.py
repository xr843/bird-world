"""直接用 onnxruntime 跑 BirdNET 3.x 的 ONNX 文件，测第一答案正确率。

为什么不用 birdnet 包：BirdNET+ 3.0.1（BirdNET-Go 实际装的文件）输入固定为 5 秒，
birdnet 包按 3.0 原版的 3 秒切片喂进去会报维度错。这里按模型自己声明的输入长度切片。
判定口径与 eval_birdnet.py 相同：每条录音取全段置信度最高的物种，和社区鉴定比对。

用法: python eval_onnx.py <model.onnx> <labels.txt> [lat lon]
"""
import glob
import subprocess
import sys

import numpy as np
import onnxruntime as ort

SR = 32000
SYN = {"Streptopelia chinensis": "Spilopelia chinensis", "Turdus merula": "Turdus mandarinus"}


def load(path):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", str(SR),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def main():
    model_path, labels_path = sys.argv[1], sys.argv[2]
    lat, lon = (float(sys.argv[3]), float(sys.argv[4])) if len(sys.argv) > 4 else (None, None)
    labels = [l.rstrip("\n").split("_")[0] for l in open(labels_path, encoding="utf-8")]
    sess = ort.InferenceSession(model_path, providers=["CPUExecutionProvider"])
    inp = sess.get_inputs()[0]
    win = inp.shape[1] if isinstance(inp.shape[1], int) else 3 * SR  # 动态长度的 3.0 原版按 3 秒
    geo = None
    if lat is not None:
        import birdnet
        g = birdnet.load("geo", "3.0", "onnx")
        geo = {s.split("_")[0] for s in g.predict(lat, lon, min_confidence=0.03).to_dataframe()["species_name"]}
    files = sorted(glob.glob("wav/*.wav"))
    n = top1_ok = hit50 = fp = 0
    for f in files:
        truth = f.split("/")[-1].split("__")[0].replace("_", " ")
        x = load(f)
        segs = [x[i:i + win] for i in range(0, max(len(x), 1), win)]
        segs = np.stack([np.pad(s, (0, win - len(s))) for s in segs]).astype(np.float32)
        p = sess.run(["predictions"], {inp.name: segs})[0]
        if p.max() > 1 or p.min() < 0:  # 输出是 logit 时转成概率
            p = 1 / (1 + np.exp(-p))
        best = p.max(axis=0)
        scores = {}
        for i, sci in enumerate(labels):
            if geo is not None and sci not in geo:
                continue
            k = SYN.get(sci, sci)
            scores[k] = max(scores.get(k, 0.0), float(best[i]))
        ranked = sorted(scores.items(), key=lambda kv: -kv[1])
        top = ranked[0] if ranked and ranked[0][1] >= 0.1 else (None, 0.0)
        n += 1
        top1_ok += top[0] == truth
        hit50 += scores.get(truth, 0.0) >= 0.5
        fp += any(s != truth and c >= 0.5 for s, c in ranked[:20])
    print(f"model={model_path.split('/')[-1]} window={win / SR:.0f}s geo={'on' if geo else 'off'} n={n}")
    print(f"top1 正确: {top1_ok}/{n} = {top1_ok / n:.0%}")
    print(f"目标鸟被检出(置信≥0.5): {hit50}/{n} = {hit50 / n:.0%}")
    print(f"同时出现别的鸟且置信≥0.5 的录音: {fp}/{n} = {fp / n:.0%}")


if __name__ == "__main__":
    main()

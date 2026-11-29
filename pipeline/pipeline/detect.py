"""用 BirdNET 3.0 判定录音里哪一段是目标鸟。

- 原始录音先转成 32 kHz 单声道 WAV（BirdNET 读不了 m4a），再整段跑 BirdNET 3.0（onnx 后端，3 秒一段）。
- 推理结果按文件内容的哈希缓存在 .cache/birdnet3/，重跑不重复推理。
- best_window()：在 3 秒网格上挑一个 ≤20 秒的窗口，让目标鸟（任一 birdnetLabels）的最高置信度最大，
  并列时取目标鸟总置信度更高的。窗口起点对齐 3 秒网格，这样剪出来的片段再跑 BirdNET 时分段一致。
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

from .audio import FFMPEG
from .http import CACHE_DIR

SEG_S = 3.0
SR = 32000
MIN_CONF = 0.3
_CACHE = CACHE_DIR / "birdnet3"
_model = None


def to_wav(src: Path) -> Path:
    out = CACHE_DIR / "wav" / (src.stem + ".wav")
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".part.wav")
        subprocess.run([FFMPEG, "-v", "error", "-y", "-i", str(src), "-map", "0:a:0", "-ac", "1",
                        "-ar", str(SR), "-c:a", "pcm_s16le", str(tmp)], check=True)
        tmp.replace(out)
    return out


def _key(path: Path) -> Path:
    h = hashlib.sha1(path.read_bytes()).hexdigest()
    return _CACHE / f"{h}.json"


def predict(paths: list[Path]) -> dict[str, list[list]]:
    """返回 {str(path): [[start, end, 学名, 置信度], ...]}（置信度 ≥0.05，每段前 25 名）。"""
    global _model
    out: dict[str, list[list]] = {}
    todo = []
    for p in paths:
        k = _key(p)
        if k.exists():
            out[str(p)] = json.loads(k.read_text())
        else:
            todo.append(p)
    if todo:
        import birdnet
        if _model is None:
            _model = birdnet.load("acoustic", "3.0", "onnx")
        df = _model.predict([str(p) for p in todo], top_k=25, default_confidence_threshold=0.05,
                            n_workers=8).to_dataframe()
        rows: dict[str, list[list]] = {str(Path(p).resolve()): [] for p in todo}
        for inp, st, en, name, conf in df[["input", "start_time", "end_time", "species_name",
                                           "confidence"]].itertuples(index=False):
            rows.setdefault(str(Path(inp).resolve()), []).append(
                [float(_secs(st)), float(_secs(en)), str(name).split("_")[0], round(float(conf), 4)])
        for p in todo:
            r = rows.get(str(Path(p).resolve()), [])
            _CACHE.mkdir(parents=True, exist_ok=True)
            _key(p).write_text(json.dumps(r))
            out[str(p)] = r
    return out


def _secs(v) -> float:
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v)  # 可能是 "00:00:03.00" 这样的字符串
    if ":" in s:
        h, m, sec = s.split(":")
        return int(h) * 3600 + int(m) * 60 + float(sec)
    return float(s)


def target_by_segment(rows: list[list], labels: set[str]) -> dict[float, float]:
    seg: dict[float, float] = {}
    for st, _en, sci, conf in rows:
        if sci in labels:
            seg[st] = max(seg.get(st, 0.0), conf)
    return seg


def best_window(rows: list[list], labels: set[str], total_s: float, clip_s: float = 20.0) -> tuple[float, float, float]:
    """返回 (起点秒, 时长秒, 窗口内目标鸟最高置信度)。"""
    seg = target_by_segment(rows, labels)
    if total_s <= clip_s:
        return 0.0, round(total_s, 2), max(seg.values(), default=0.0)
    best = (-1.0, -1.0, 0.0, clip_s)
    t = 0.0
    while t <= total_s - SEG_S:
        dur = min(clip_s, total_s - t)
        inside = [c for st, c in seg.items() if st >= t - 1e-6 and st + SEG_S <= t + dur + 1e-6]
        score = (max(inside, default=0.0), sum(inside))
        if score > best[:2]:
            best = (score[0], score[1], t, dur)
        t += SEG_S
    return round(best[2], 2), round(best[3], 2), best[0]

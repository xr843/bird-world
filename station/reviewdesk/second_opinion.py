"""第二意见：用 Google Perch v2 把 BirdNET 认出的每段录音再听一遍，代替人工复核。

为什么：BirdNET 一天认出上千条，不可能每条人工听。Perch v2（Google Research，Apache-2.0）和 BirdNET
（康奈尔）是两个团队、两套训练数据，两个独立模型都说是同一种鸟，比单个模型可信得多。
2026-12-05 用 200 条本站录音实测（eval/cross_check_perch.py；树莓派用的华南区域模型）：按下面的 support 标准，
BirdNET 把握 0.5–0.6 的只有 36% 得到 Perch 支持，0.6–0.7 为 44%，0.7–0.85 为 78%，≥ 0.85 为 94%。

判定（每段录音约 15 秒，按 5 秒窗、2.5 秒步长切片，每个物种取各窗最高分）：
- support：BirdNET 的物种在 Perch 里的分数 ≥ SUPPORT_P。
  不用「排进前 K 名」：区域模型去掉了区域外的物种，分数只有 1% 的鸟也会排进前 5，太宽。
- top1：Perch 全段最高分的物种就是 BirdNET 的物种（更严，给名单外的鸟用）

只给鸟做（哺乳动物、人造声音、虫蛙不做，所以它们永远拿不到「双模型一致」）。
Perch 的区域精简模型（如 china-southeast）对保留的物种与完整模型逐位相同，只是 softmax 分母变小；
用 models.json 里的 rest_logit 把分数校回完整模型的尺度：p = exp(z) / (Σ exp(z_保留) + exp(rest_logit))。
"""
from __future__ import annotations

import subprocess
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np

SR, WIN, HOP = 32000, 160000, 80000
SUPPORT_P = 0.05
TOP_K = 5   # 只用于记录，不参与判定
MODEL_NAME = "perch-v2"

# BirdNET 学名 -> Perch（iNaturalist 分类）里可能的写法。两边分类体系不同的种才需要写。
SYN = {
    "Parus minor": ["Parus minor", "Parus cinereus", "Parus major"],
    "Parus cinereus": ["Parus cinereus", "Parus minor", "Parus major"],
    "Streptopelia chinensis": ["Spilopelia chinensis", "Streptopelia chinensis"],
    "Pica pica": ["Pica serica", "Pica pica"],
    "Turdus merula": ["Turdus mandarinus", "Turdus merula"],
    "Sturnus sericeus": ["Spodiopsar sericeus", "Sturnus sericeus"],
}


def windows(x: np.ndarray) -> np.ndarray:
    if len(x) < WIN:
        x = np.pad(x, (0, WIN - len(x)))
    return np.stack([x[s:s + WIN] for s in range(0, len(x) - WIN + 1, HOP)])


def decode(audio: bytes) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", "pipe:0", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         input=audio, capture_output=True, check=True, timeout=60).stdout
    return np.frombuffer(raw, dtype=np.float32)


def probs(logits: np.ndarray, rest_logit: float | None) -> np.ndarray:
    """每窗的 softmax（可带区域模型的校准常数），再按物种取各窗最高。"""
    m = logits.max(axis=1, keepdims=True)
    if rest_logit is not None:
        m = np.maximum(m, rest_logit)
    e = np.exp(logits - m)
    den = e.sum(axis=1, keepdims=True)
    if rest_logit is not None:
        den = den + np.exp(rest_logit - m)
    return (e / den).max(axis=0)


def judge(p: np.ndarray, labels: list[str], index: dict[str, int], birdnet_sci: str) -> dict:
    names = [n for n in SYN.get(birdnet_sci, [birdnet_sci]) if n in index]
    order = np.argsort(-p)
    top = [labels[i] for i in order[:TOP_K]]
    own = max((float(p[index[n]]) for n in names), default=0.0)
    return {"own_p": round(own, 4), "top1": labels[order[0]], "top1_p": round(float(p[order[0]]), 4),
            "support": bool(names) and own >= SUPPORT_P,
            "top1_agree": labels[order[0]] in names,
            "known": bool(names)}


class Perch:
    def __init__(self, model: Path, labels: Path, rest_logit: float | None = None, threads: int = 1):
        import onnxruntime as ort   # 只在监测站的 perch 虚拟环境里有；复核台其余功能不依赖它
        if hasattr(ort, "disable_telemetry_events"):
            ort.disable_telemetry_events()   # 新版 onnxruntime 默认开遥测；监测站不往外发任何东西
        o = ort.SessionOptions()
        o.intra_op_num_threads = threads
        o.inter_op_num_threads = 1
        self.sess = ort.InferenceSession(str(model), o, providers=["CPUExecutionProvider"])
        lines = [l.rstrip("\n") for l in open(labels, encoding="utf-8")]
        n = self.sess.get_outputs()[[o.name for o in self.sess.get_outputs()].index("label")].shape[-1]
        if len(lines) == n + 1:      # 完整模型的标签表第一行是表头
            lines = lines[1:]
        if len(lines) != n:
            raise ValueError(f"标签数 {len(lines)} 与模型输出 {n} 不符：{labels}")
        self.labels = lines
        self.index = {s: i for i, s in enumerate(lines)}
        self.rest_logit = rest_logit

    def check(self, audio: bytes, birdnet_sci: str) -> dict:
        logits = self.sess.run(["label"], {"inputs": windows(decode(audio))})[0]
        return judge(probs(logits, self.rest_logit), self.labels, self.index, birdnet_sci)


def run(con, perch: Perch, audio_url, species, limit: int = 200, log=print) -> dict:
    """给还没有第二意见的鸟类记录补上（新的先做）。录音已被 BirdNET-Go 清理掉的记 missing，不再重试。"""
    from . import db
    from .triage import category
    rows = con.execute(
        """SELECT d.id, d.birdnet_sci FROM detections d
           LEFT JOIN second_opinions s ON s.detection_id = d.id
           WHERE s.detection_id IS NULL ORDER BY d.time DESC LIMIT ?""", (limit * 3,)).fetchall()
    done = {"checked": 0, "skipped": 0, "missing": 0, "error": 0}
    for r in rows:
        if done["checked"] + done["missing"] >= limit:
            break
        if category(r, species) != "bird":
            db.set_second_opinion(con, r["id"], MODEL_NAME, None, status="skipped")
            done["skipped"] += 1
            continue
        try:
            with urllib.request.urlopen(audio_url(r["id"]), timeout=30) as f:
                audio = f.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                db.set_second_opinion(con, r["id"], MODEL_NAME, None, status="missing")
                done["missing"] += 1
                continue
            log(f"取录音失败 {r['id']}：HTTP {e.code}")
            done["error"] += 1
            continue
        except (urllib.error.URLError, TimeoutError) as e:
            log(f"取录音失败 {r['id']}：{e}")
            done["error"] += 1
            break               # BirdNET-Go 连不上，下次再来
        try:
            res = perch.check(audio, r["birdnet_sci"])
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError) as e:
            log(f"解码/识别失败 {r['id']}：{e}")
            db.set_second_opinion(con, r["id"], MODEL_NAME, None, status="error")
            done["error"] += 1
            continue
        db.set_second_opinion(con, r["id"], MODEL_NAME, res)
        done["checked"] += 1
    return done

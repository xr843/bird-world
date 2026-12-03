"""复核台的声谱图：和网站物种页同一套画法（pipeline/pipeline/audio.py 的 spectrogram），
浅米色纸底、深褐墨色笔画；每个频率先减去自己的背景噪声中位数，只画比背景响的部分。

录音片段为了给人听做过响度放大，背景噪声也一起被放大；不减背景的话整张图都是「有声音」的颜色，
鸟叫反而不突出。这里减掉以后，安静的地方几乎是纸色，只有鸟叫之类明显高出背景的声音显出墨色。
"""
from __future__ import annotations

import io
import subprocess

import numpy as np
from PIL import Image

SR = 22050
FMAX = 10000.0
W, H = 900, 160
PALETTE_STOPS = [          # 与 pipeline/pipeline/audio.py 保持一致
    (0.00, (243, 234, 215)),
    (0.35, (222, 199, 160)),
    (0.65, (160, 110, 62)),
    (0.85, (98, 58, 28)),
    (1.00, (52, 30, 14)),
]


def _palette(v: np.ndarray) -> np.ndarray:
    xs = [s[0] for s in PALETTE_STOPS]
    out = np.empty(v.shape + (3,), dtype=np.uint8)
    for c in range(3):
        out[..., c] = np.interp(v, xs, [s[1][c] for s in PALETTE_STOPS]).astype(np.uint8)
    return out


def render(audio: bytes, width: int = W, height: int = H) -> bytes:
    """录音（任何 ffmpeg 能解的格式）-> PNG 字节。"""
    x = np.frombuffer(subprocess.run(
        ["ffmpeg", "-v", "error", "-i", "pipe:0", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
        input=audio, capture_output=True, check=True, timeout=30).stdout, dtype=np.float32)
    n_fft = 1024
    if len(x) < n_fft:
        x = np.pad(x, (0, n_fft - len(x)))
    hop = max(64, len(x) // width)
    n = 1 + (len(x) - n_fft) // hop
    idx = np.arange(n_fft)[None, :] + hop * np.arange(n)[:, None]
    mag = np.abs(np.fft.rfft(x[idx] * np.hanning(n_fft)[None, :], axis=1)).T
    mag = mag[np.fft.rfftfreq(n_fft, 1 / SR) <= FMAX]
    db = 20 * np.log10(mag + 1e-9)
    db = db - np.median(db, axis=1, keepdims=True)      # 减去每个频率的背景噪声
    top = max(np.percentile(db, 99.5), 12.0)
    v = np.clip((db - 3.0) / (top - 3.0), 0, 1) ** 0.75
    im = Image.fromarray(_palette(v[::-1]), "RGB").resize((width, height), Image.BICUBIC)  # 低频在下
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()

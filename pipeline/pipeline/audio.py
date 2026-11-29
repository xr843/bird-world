"""鸣声录音：按给定窗口剪出 ≤20 秒，转单声道 MP3（约 64 kbps），并画一张暖棕色频谱图。
窗口由 detect.best_window 用 BirdNET 3.0 选出。"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

FFMPEG = "/usr/bin/ffmpeg"
FFPROBE = "/usr/bin/ffprobe"
SR = 22050          # 分析与频谱图用的采样率（上限 11 kHz，够画 0–10 kHz）
CLIP_S = 20.0
SPEC_W, SPEC_H = 600, 120
FMAX = 10000.0

# 旧纸张底色 -> 深褐墨色
PALETTE_STOPS = [
    (0.00, (243, 234, 215)),
    (0.35, (222, 199, 160)),
    (0.65, (160, 110, 62)),
    (0.85, (98, 58, 28)),
    (1.00, (52, 30, 14)),
]


def decode(path: Path, sr: int = SR) -> np.ndarray:
    """用 ffmpeg 解码成单声道 float32。"""
    r = subprocess.run([FFMPEG, "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr),
                        "-f", "f32le", "-"], capture_output=True, check=True)
    return np.frombuffer(r.stdout, dtype=np.float32).copy()


def probe_duration(path: Path) -> float:
    r = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "json",
                        str(path)], capture_output=True, check=True, text=True)
    return float(json.loads(r.stdout)["format"]["duration"])


def _stft_mag(x: np.ndarray, n_fft: int = 512, hop: int = 256) -> np.ndarray:
    if len(x) < n_fft:
        x = np.pad(x, (0, n_fft - len(x)))
    n = 1 + (len(x) - n_fft) // hop
    idx = np.arange(n_fft)[None, :] + hop * np.arange(n)[:, None]
    frames = x[idx] * np.hanning(n_fft)[None, :]
    return np.abs(np.fft.rfft(frames, axis=1)).T  # (freq, time)


def transcode(src: Path, dst: Path, start: float, dur: float) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    fade = min(0.3, dur / 4)
    af = (f"afade=t=in:st=0:d={fade},afade=t=out:st={max(0.0, dur - fade):.2f}:d={fade},"
          "loudnorm=I=-18:TP=-1.5:LRA=11")
    tmp = dst.with_suffix(".part.mp3")
    subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", f"{start:.2f}", "-t", f"{dur:.2f}", "-i", str(src),
                    "-map", "0:a:0", "-vn", "-sn", "-af", af, "-ac", "1", "-ar", "44100", "-c:a", "libmp3lame", "-b:a", "64k",
                    "-map_metadata", "-1", str(tmp)], check=True)
    tmp.replace(dst)


def _palette(v: np.ndarray) -> np.ndarray:
    xs = [s[0] for s in PALETTE_STOPS]
    out = np.empty(v.shape + (3,), dtype=np.uint8)
    for ch in range(3):
        out[..., ch] = np.interp(v, xs, [s[1][ch] for s in PALETTE_STOPS]).astype(np.uint8)
    return out


def spectrogram(audio_path: Path, out_path: Path, width: int = SPEC_W, height: int = SPEC_H) -> None:
    x = decode(audio_path)
    n_fft = 1024
    hop = max(64, len(x) // width)
    mag = _stft_mag(x, n_fft, hop)
    freqs = np.fft.rfftfreq(n_fft, 1 / SR)
    mag = mag[freqs <= FMAX]
    db = 20 * np.log10(mag + 1e-9)
    # 每个频率减去自己的中位数（背景噪声底），只画高出噪声的部分，鸟叫更清楚
    db = db - np.median(db, axis=1, keepdims=True)
    top = max(np.percentile(db, 99.5), 12.0)
    v = np.clip((db - 3.0) / (top - 3.0), 0, 1) ** 0.75
    img = _palette(v[::-1])  # 低频在下
    im = Image.fromarray(img, "RGB").resize((width, height), Image.BICUBIC)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_path, "WEBP", quality=78, method=6)

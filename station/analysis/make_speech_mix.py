"""造一段「人在窗外说话」的测试音频：60 秒朗读人声 + 低频噪声（按 RMS 定信噪比），中间叠一段鸟鸣。
用法（需要 numpy）：python make_speech_mix.py <人声音频> <鸟鸣wav> <输出wav> [信噪比dB=0] [人声起点秒=30]
人声用 LibriVox 的公有领域朗读（不进仓库）。
"""
import subprocess
import sys

import numpy as np

SR = 48000
speech_p, bird_p, out = sys.argv[1:4]
snr = float(sys.argv[4]) if len(sys.argv) > 4 else 0.0
off = float(sys.argv[5]) if len(sys.argv) > 5 else 30.0


def load(p, ss=0.0, t=None):
    cmd = ["ffmpeg", "-loglevel", "error", "-ss", str(ss)] + (["-t", str(t)] if t else []) + \
          ["-i", p, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32).copy()


speech = load(speech_p, off, 60)
rng = np.random.default_rng(0)
noise = np.cumsum(rng.standard_normal(len(speech))).astype(np.float32)        # 布朗噪声：能量集中在低频
noise -= np.convolve(noise, np.ones(SR // 50) / (SR // 50), mode="same")     # 去掉漂移
rms = lambda x: float(np.sqrt(np.mean(x ** 2)))
noise *= rms(speech) / rms(noise) / (10 ** (snr / 20))
mix = speech + noise
bird = load(bird_p)
a = 20 * SR
mix[a:a + len(bird)] += bird[: len(mix) - a]
mix *= 0.5 / np.max(np.abs(mix))
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
                "-c:a", "pcm_s16le", out], input=mix.astype(np.float32).tobytes(), check=True)
print(f"{out}: {len(mix) / SR:.0f} 秒，信噪比 {snr} dB，鸟鸣叠在第 20 秒")

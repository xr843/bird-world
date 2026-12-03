"""复核台声谱图：网站同款纸底墨色；减去背景后，安静处接近纸色，鸟叫那一段明显更深。"""
import io
import math
import struct
import wave

import pytest

np = pytest.importorskip("numpy")
from PIL import Image  # noqa: E402

from reviewdesk import spectro  # noqa: E402


def wav_bytes(sr=22050, secs=3.0):
    """真实片段的样子：放大过的持续低频杂音（300 Hz 嗡声 + 宽带噪声）+ 第 1–2 秒一段 4 kHz 的「鸟叫」。"""
    rng = np.random.default_rng(0)
    t = np.arange(int(sr * secs)) / sr
    x = 0.3 * np.sin(2 * math.pi * 300 * t) + 0.05 * rng.standard_normal(len(t))
    x += np.where((t >= 1) & (t < 2), 0.5 * np.sin(2 * math.pi * 4000 * t), 0)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, v)) * 32000)) for v in x))
    return buf.getvalue()


def test_render_paper_and_ink():
    im = Image.open(io.BytesIO(spectro.render(wav_bytes(), width=300, height=100))).convert("RGB")
    assert im.size == (300, 100)
    a = np.asarray(im).astype(int)
    bright = a.sum(axis=2)
    paper = sum(spectro.PALETTE_STOPS[0][1])
    quiet = bright[:, :90].mean()            # 前 1 秒：只有持续的背景杂音，减掉背景后应接近纸色
    row = int(100 * (1 - 4000 / spectro.FMAX))  # 4 kHz 那一行
    call = bright[row - 3:row + 3, 110:190].min()
    assert quiet > paper - 60                # 安静处接近纸色（不是满屏的颜色）
    hum = int(100 * (1 - 300 / spectro.FMAX))   # 300 Hz 持续嗡声那一行：一直都在的背景，减掉后也应接近纸色
    assert bright[hum - 1:hum + 2, :90].mean() > paper - 120
    assert call < paper - 300                # 鸟叫那一段是深墨色

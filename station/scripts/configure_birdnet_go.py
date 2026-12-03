"""把 BirdNET-Go 的默认 config.yaml 改成本站要的样子（需要 PyYAML；树莓派系统自带）。

改动：站点坐标（--lat/--lon，必填）+ 地理过滤、人声过滤开、中文标签、不连天气服务、
音源 = 一路 UDP 流（模拟站；真实站改成 USB 麦克风或 RTSP）、只用 BirdNET+ v3.0、网页端口 8765。
"""
import argparse

# 人声过滤阈值（BirdNET+ 的 Homo sapiens 分数超过它，就丢弃这段时间内的识别）。全站只在这里设。
# 取舍（2026-11-29，见 docs/realtime-vs-offline.md）：
#   0.5  —— 离线实测：对话人声在 0 dB 信噪比下只有 54% 的 5 秒窗口过线，-10 dB 时只有 4%，保护不够；
#   0.1  —— 同条件下 100% / 79% 的窗口过线；88 条鸟鸣录音离线没有一条的人声分到 0.1；
#   0.05 —— BirdNET-Go 默认值；实时链路在鸟鸣录音上频繁误触发，吞掉约 13 条录音的正确识别。
PRIVACY_CONFIDENCE = 0.1

import yaml

ap = argparse.ArgumentParser()
ap.add_argument("config")
ap.add_argument("--runtime", required=True, help="station/.runtime 的绝对路径")
ap.add_argument("--lat", type=float, required=True)
ap.add_argument("--lon", type=float, required=True)
ap.add_argument("--port", default="8765")
ap.add_argument("--udp", default="udp://127.0.0.1:5600", help="模拟音源；设为空串则不配流")
ap.add_argument("--models", default="birdnet_plus_v3.0", help="逗号分隔；模型未装时先用 birdnet")
ap.add_argument("--audio-device", default="", help="真实站的 ALSA 声卡（如 sysdefault:CARD=Device，见 arecord -L）；为空则不配声卡")
ap.add_argument("--name", default="", help="BirdNET-Go 界面里的站名")
a = ap.parse_args()

c = yaml.safe_load(open(a.config, encoding="utf-8"))
models = a.models.split(",")
b = c["birdnet"]
b.update(latitude=a.lat, longitude=a.lon, locationconfigured=True, locale="zh", threshold=0.5,
         onnxruntimepath=f"{a.runtime}/bin/libonnxruntime.so")
b["rangefilter"]["threshold"] = 0.01
c["models"]["enabled"] = models
c["models"]["directory"] = f"{a.runtime}/models"
r = c["realtime"]
r["audio"]["sources"] = [] if not a.audio_device else [{  # 模拟站没有声卡；真实站填 USB 麦克风
    "name": "窗外麦克风", "device": a.audio_device, "gain": 0, "models": models, "quietHours": {"enabled": False}}]
if a.name:
    c["main"]["name"] = a.name
r["privacyfilter"]["enabled"] = True          # 识别到人声的片段不保存
r["privacyfilter"]["confidence"] = PRIVACY_CONFIDENCE
r["weather"]["provider"] = "none"             # 天气服务会把站点坐标发出去，关掉
r["dynamicthreshold"]["enabled"] = False      # 固定阈值，复核数据才前后可比
# 保存给人听的录音片段时按响度放大（EBU R128，-16 LUFS、峰值不超过 -2 dBTP）。
# 只作用于导出的片段，不影响送进模型的音频；窗外远处的鸟叫原样保存太小，复核时要把音量开到最大才听得清
r["audio"]["export"]["normalization"].update({"enabled": True, "targetlufs": -16, "truepeak": -2})
r["rtsp"]["streams"] = [] if not a.udp else [{
    "name": "sim-window", "url": a.udp, "enabled": True, "type": "udp", "transport": "",
    "gain": 0, "models": models, "quietHours": {"enabled": False}}]
c["webserver"]["port"] = a.port
yaml.safe_dump(c, open(a.config, "w", encoding="utf-8"), allow_unicode=True, sort_keys=False)
print(f"已写 {a.config}")

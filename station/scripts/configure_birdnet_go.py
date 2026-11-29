"""把 BirdNET-Go 的默认 config.yaml 改成本站要的样子（需要 PyYAML；树莓派系统自带）。

改动：上海城市中心坐标 + 地理过滤、人声过滤开、中文标签、不连天气服务、
音源 = 一路 UDP 流（模拟站；真实站改成 USB 麦克风或 RTSP）、只用 BirdNET+ v3.0、网页端口 8765。
"""
import argparse

import yaml

ap = argparse.ArgumentParser()
ap.add_argument("config")
ap.add_argument("--runtime", required=True, help="station/.runtime 的绝对路径")
ap.add_argument("--lat", type=float, default=31.23)
ap.add_argument("--lon", type=float, default=121.47)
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
# 默认 0.05 太敏感：2026-11-29 实测在 88 条鸟鸣录音上触发 15 次（同一模型离线看抽查的录音，人声分都 ≤0.05），
# 吞掉 13 条录音的正确识别
# （第一答案正确 55/88 → 关掉后 68/88）。改 0.5，见 docs/realtime-vs-offline.md。
r["privacyfilter"]["confidence"] = 0.5
r["weather"]["provider"] = "none"             # 天气服务会把站点坐标发出去，关掉
r["dynamicthreshold"]["enabled"] = False      # 固定阈值，复核数据才前后可比
r["rtsp"]["streams"] = [] if not a.udp else [{
    "name": "sim-window", "url": a.udp, "enabled": True, "type": "udp", "transport": "",
    "gain": 0, "models": models, "quietHours": {"enabled": False}}]
c["webserver"]["port"] = a.port
yaml.safe_dump(c, open(a.config, "w", encoding="utf-8"), allow_unicode=True, sort_keys=False)
print(f"已写 {a.config}")

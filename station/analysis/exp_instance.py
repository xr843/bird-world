"""为对照实验生成一个独立的 BirdNET-Go 实例配置（独立数据目录与端口，共用二进制和模型）。

用法：python exp_instance.py <名字> <网页端口> <UDP起始端口> [--privacy on|off] [--threshold 0.5] [--streams 4]
生成 station/.runtime/exp/<名字>/config.yaml；四路 UDP 流名为 sim-0..sim-3，端口为 起始端口+0..3。
"""
import argparse
from pathlib import Path

import yaml

S = Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser()
ap.add_argument("name"); ap.add_argument("http"); ap.add_argument("udp", type=int)
ap.add_argument("--privacy", default="on"); ap.add_argument("--threshold", type=float, default=0.5)
ap.add_argument("--streams", type=int, default=4)
ap.add_argument("--privacy-conf", type=float, default=None)
ap.add_argument("--vad", default="off")
a = ap.parse_args()
c = yaml.safe_load((S / ".runtime/config/config.yaml").read_text(encoding="utf-8"))
d = S / ".runtime/exp" / a.name
(d / "data").mkdir(parents=True, exist_ok=True)
c["webserver"]["port"] = a.http
c["birdnet"]["threshold"] = a.threshold
c["realtime"]["privacyfilter"]["enabled"] = a.privacy == "on"
if a.privacy_conf is not None:
    c["realtime"]["privacyfilter"]["confidence"] = a.privacy_conf
c["realtime"]["privacyfilter"].setdefault("vad", {})["enabled"] = a.vad == "on"
c["realtime"]["rtsp"]["streams"] = [{
    "name": f"sim-{i}", "url": f"udp://127.0.0.1:{a.udp + i}", "enabled": True, "type": "udp", "transport": "",
    "gain": 0, "models": ["birdnet_plus_v3.0"], "quietHours": {"enabled": False}} for i in range(a.streams)]
(d / "config.yaml").write_text(yaml.safe_dump(c, allow_unicode=True, sort_keys=False), encoding="utf-8")
print(d / "config.yaml")

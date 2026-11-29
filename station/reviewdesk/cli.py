"""命令行入口：reviewdesk serve | poll | export。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import birdnetgo, db, feed
from .config import Config
from .rule import ReleaseRule
from .species import SpeciesIndex


def build(cfg_path: str | None):
    cfg = Config.load(cfg_path)
    con = db.connect(cfg.path("db"))
    rule = ReleaseRule.load(cfg.path("release_rule"))
    species = SpeciesIndex(cfg.path("species_json"), cfg.synonyms, cfg.path("birdnet_labels"))
    client = birdnetgo.Client(cfg.birdnetgo_url)
    return cfg, con, rule, species, client


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="reviewdesk", description="bird-world 电台复核台")
    ap.add_argument("-c", "--config", help="station.toml 路径（默认 station/config/station.toml）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve", help="启动复核网页，并定时从 BirdNET-Go 拉数据")
    s.add_argument("--poll", type=float, default=60, help="拉取间隔秒数，0 = 不自动拉")
    s.add_argument("--host", help="监听地址，覆盖配置；从手机经 Tailscale 访问时填本机的 Tailscale IP（tailscale ip -4）")
    s.add_argument("--port", type=int, help="监听端口，覆盖配置")
    sub.add_parser("poll", help="从 BirdNET-Go 拉一次")
    e = sub.add_parser("export", help="导出 feed.json")
    e.add_argument("-o", "--out", help="输出路径（默认 config 里的 paths.feed）")
    a = ap.parse_args(argv)

    cfg, con, rule, species, client = build(a.config)
    if a.cmd == "poll":
        print(json.dumps(birdnetgo.ingest(con, client, species), ensure_ascii=False))
    elif a.cmd == "export":
        f = feed.build_feed(con, rule, cfg.station, cfg.raw.get("export", {}).get("max_detections", 500), species)
        p = feed.write_feed(f, Path(a.out) if a.out else cfg.path("feed"))
        n = count_reviews(f)
        print(f"已写 {p}：上墙 {len(f['detections'])} 条（人工确认 {n['confirmed']}，自动放行 {n['auto']}）")
    elif a.cmd == "serve":
        from .auth import Auth, load_or_create_token
        from .server import App, serve
        srv = cfg.raw.get("server", {})
        token_file = cfg.path("token") or (cfg.path("db").parent / "reviewdesk.token")
        auth = Auth(load_or_create_token(token_file))
        print(f"访问口令在 {token_file}（权限 0600）", flush=True)
        serve(App(con, rule, client, species, cfg, auth), a.host or srv.get("host", "127.0.0.1"),
              a.port or int(srv.get("port", 8766)), a.poll)
    return 0


def count_reviews(f):
    from collections import Counter
    return Counter(d["review"] for d in f["detections"])


if __name__ == "__main__":
    sys.exit(main())

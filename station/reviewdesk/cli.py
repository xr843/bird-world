"""命令行入口：reviewdesk serve | poll | export | push | push-file | second-opinion | health。"""
from __future__ import annotations

import argparse
import json
import os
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
    pu = sub.add_parser("push", help="导出 feed.json 并推到网站")
    pu.add_argument("--endpoint", help="推送地址（也可用环境变量 BW_FEED_ENDPOINT 或配置 [push].endpoint）")
    pu.add_argument("--token-file", help="推送口令文件（也可用 BW_FEED_TOKEN_FILE 或 [push].token_file；默认 /etc/bird-world/feed-token）")
    pu.add_argument("--allow-demo", action="store_true", help="允许推送演示数据（station.demo = true）")
    pu.add_argument("--timeout", type=float, default=20, help="单次请求超时秒数")
    so = sub.add_parser("second-opinion", help="用第二个模型（Perch）把还没复听过的鸟类记录再听一遍")
    so.add_argument("--limit", type=int, help="本次最多处理多少条（默认 config [second_opinion].limit 或 200）")
    sub.add_parser("health", help="输出体检统计 JSON（识别、复听积压、近 7 天双模型一致率）")
    pf = sub.add_parser("push-file", help="推一个已导出的 feed.json（中转用，不需要复核台数据库）")
    pf.add_argument("feed", help="feed.json 路径")
    pf.add_argument("--endpoint", help="推送地址（也可用环境变量 BW_FEED_ENDPOINT）")
    pf.add_argument("--token-file", help="推送口令文件（也可用 BW_FEED_TOKEN_FILE）")
    pf.add_argument("--state", help="把结果写进这个状态文件")
    pf.add_argument("--dry-run", action="store_true", help="只检查，不读口令、不发送")
    pf.add_argument("--timeout", type=float, default=20, help="单次请求超时秒数")
    a = ap.parse_args(argv)

    if a.cmd == "push-file":
        from . import push
        try:
            print(push.push_file(
                Path(a.feed),
                a.endpoint or os.environ.get("BW_FEED_ENDPOINT") or push.DEFAULT_ENDPOINT,
                Path(a.token_file or os.environ.get("BW_FEED_TOKEN_FILE") or push.DEFAULT_TOKEN_FILE),
                Path(a.state) if a.state else None, dry_run=a.dry_run, timeout=a.timeout,
                log=lambda m: print(m, file=sys.stderr, flush=True)))
        except push.PushError as e:
            print(str(e), file=sys.stderr)
            return 1
        return 0

    cfg, con, rule, species, client = build(a.config)
    if a.cmd == "poll":
        print(json.dumps(birdnetgo.ingest(con, client, species), ensure_ascii=False))
    elif a.cmd == "export":
        f = feed.build_feed(con, rule, cfg.station, cfg.raw.get("export", {}).get("max_detections", 500), species)
        p = feed.write_feed(f, Path(a.out) if a.out else cfg.path("feed"))
        n = count_reviews(f)
        print(f"已写 {p}：上墙 {len(f['detections'])} 条（人工确认 {n['confirmed']}，自动放行 {n['auto']}，双模型一致 {n['agree']}）")
    elif a.cmd == "push":
        return do_push(a, cfg, con, rule, species)
    elif a.cmd == "health":
        from . import health
        print(json.dumps(health.stats(con, species), ensure_ascii=False))
    elif a.cmd == "second-opinion":
        from . import second_opinion
        sc = cfg.raw.get("second_opinion", {})
        if not sc.get("model"):
            print("config 里没有 [second_opinion].model，跳过", file=sys.stderr)
            return 0
        perch = second_opinion.Perch(cfg.base / sc["model"], cfg.base / sc["labels"],
                                     sc.get("rest_logit"), int(sc.get("threads", 1)))
        res = second_opinion.run(con, perch, client.audio_url, species, a.limit or int(sc.get("limit", 200)),
                                 log=lambda m: print(m, file=sys.stderr, flush=True))
        print(json.dumps(res, ensure_ascii=False))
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


def do_push(a, cfg, con, rule, species) -> int:
    from . import push
    pcfg = cfg.raw.get("push", {})
    endpoint = a.endpoint or os.environ.get("BW_FEED_ENDPOINT") or pcfg.get("endpoint") or push.DEFAULT_ENDPOINT
    token_file = Path(a.token_file or os.environ.get("BW_FEED_TOKEN_FILE") or
                      (cfg.base / pcfg["token_file"] if pcfg.get("token_file") else push.DEFAULT_TOKEN_FILE))
    state = cfg.path("push_state") or (cfg.path("db").parent / "push-state.json")
    try:
        f = feed.build_feed(con, rule, cfg.station, cfg.raw.get("export", {}).get("max_detections", 500), species)
        feed.write_feed(f, cfg.path("feed"))  # 本地也留一份
        data = push.prepare(f, allow_demo=a.allow_demo)
        token = push.read_token(token_file)
        code = push.post(data, endpoint, token, timeout=a.timeout, log=lambda m: print(m, file=sys.stderr, flush=True))
    except (push.PushError, feed.FeedError, ValueError) as e:
        push.write_state(state, False, str(e))
        print(f"推送失败：{e}" if not str(e).startswith("推送失败") else str(e), file=sys.stderr)
        return 1
    msg = f"已推送 {len(f['detections'])} 条到 {endpoint}（HTTP {code}）"
    push.write_state(state, True, msg, len(f["detections"]))
    print(msg)
    return 0


def count_reviews(f):
    from collections import Counter
    return Counter(d["review"] for d in f["detections"])


if __name__ == "__main__":
    sys.exit(main())

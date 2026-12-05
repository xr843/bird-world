"""中转电脑上的自动体检：python -m reviewdesk.watch（cron 每 30 分钟）。

做什么：经 SSH 取监测站的体检统计（reviewdesk health）和系统状态，结合本机中转推送的状态判断有没有问题。
- 同一个问题连续两次体检都在，才提醒（电脑刚睡醒、偶发抖动不打扰人）
- 提醒过的问题恢复了，说一声「已恢复」；没恢复的每 24 小时再提醒一次
- 每次都写 latest.json / latest.md；每周一第一次体检另存一份周报 reports/<年>-W<周>.md
- 没问题就什么都不弹

环境变量（写在本机，不进仓库）：
  BW_STATION_SSH / BW_STATION_KEY   同中转推送
  BW_STATION_APP   站上代码目录，默认 /opt/bird-world/station
  BW_STATION_CFG   站上复核台配置，默认 /var/lib/bird-world/reviewdesk/station.toml
  BW_STATION_USER  站上跑复核台的用户，默认 birder
  BW_RELAY_STATE   中转推送状态文件，默认 ~/.local/state/bird-world/relay-push-state.json
  BW_HEALTH_DIR    体检结果目录，默认 ~/.local/state/bird-world/health
  BW_NOTIFY_CMD    提醒命令，调用方式：<命令> "标题" "正文" <报告路径>；不设就只写文件
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

from . import health

SERVICES = ("birdnet-go.service", "bird-world-reviewdesk.service", "bird-world-second-opinion.timer",
            "bird-world-export.timer")
REMIND_HOURS = 24


def remote_script(app: str, cfg: str, user: str) -> str:
    svc = " ".join(SERVICES)
    return (f"cd {shlex.quote(app)} && sudo -n -u {shlex.quote(user)} python3 -m reviewdesk.cli "
            f"-c {shlex.quote(cfg)} health; echo ===SYS===; vcgencmd measure_temp; vcgencmd get_throttled; "
            f"df --output=pcent / | tail -1; uptime -p; for s in {svc}; do echo \"svc $s $(systemctl is-active $s)\"; done")


def parse_remote(out: str) -> tuple[dict, dict]:
    st_txt, _, sys_txt = out.partition("===SYS===")
    st = json.loads(st_txt.strip().splitlines()[-1])
    si: dict = {"services": {}}
    for line in sys_txt.strip().splitlines():
        line = line.strip()
        if line.startswith("temp="):
            si["tempC"] = float(line.split("=")[1].rstrip("'C"))
        elif line.startswith("throttled="):
            si["throttled"] = line.split("=")[1]
        elif line.endswith("%") and line[:-1].strip().isdigit():
            si["diskPct"] = int(line[:-1])
        elif line.startswith("up "):
            si["uptime"] = line[3:]
        elif line.startswith("svc "):
            _, name, state = line.split(" ", 2)
            si["services"][name] = state
    return st, si


def _ts(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s) if s else None


def decide(current: list[tuple[str, str]], state: dict, now: datetime) -> tuple[list[str], list[str], dict]:
    """去重：返回（要提醒的问题，已恢复的问题，新状态）。state = {"seen": [key], "alerted": {key: [文字, 时间]}}"""
    cur = dict(current)
    seen = set(state.get("seen", []))
    alerted = dict(state.get("alerted", {}))
    alert, recovered = [], []
    for k, text in cur.items():
        if k in alerted:
            if now - datetime.fromisoformat(alerted[k][1]) >= timedelta(hours=REMIND_HOURS):
                alert.append(text)
                alerted[k] = [text, now.isoformat(timespec="seconds")]
        elif k in seen:                       # 连续第二次出现
            alert.append(text)
            alerted[k] = [text, now.isoformat(timespec="seconds")]
    for k in list(alerted):
        if k not in cur:
            recovered.append(alerted.pop(k)[0])
    return alert, recovered, {"seen": sorted(cur), "alerted": alerted}


def notify(cmd: str | None, title: str, body: str, path: Path) -> None:
    if not cmd:
        return
    try:
        subprocess.run([*shlex.split(cmd), title, body, str(path)], timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"提醒发送失败：{e}", file=sys.stderr)


def main() -> int:
    env = os.environ
    home = Path.home()
    out_dir = Path(env.get("BW_HEALTH_DIR", home / ".local/state/bird-world/health"))
    out_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now().astimezone()
    st = si = None
    err = None
    try:
        r = subprocess.run(["ssh", "-i", env["BW_STATION_KEY"], "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
                            "-o", "ConnectTimeout=15", env["BW_STATION_SSH"],
                            remote_script(env.get("BW_STATION_APP", "/opt/bird-world/station"),
                                          env.get("BW_STATION_CFG", "/var/lib/bird-world/reviewdesk/station.toml"),
                                          env.get("BW_STATION_USER", "birder"))],
                           capture_output=True, text=True, timeout=180)
        if r.returncode not in (0, 1) or "===SYS===" not in r.stdout:
            err = (r.stderr or r.stdout or f"退出码 {r.returncode}")
        else:
            st, si = parse_remote(r.stdout)
    except (subprocess.TimeoutExpired, json.JSONDecodeError, KeyError, IndexError, ValueError) as e:
        err = f"{type(e).__name__}: {e}"
    relay = {}
    rp = Path(env.get("BW_RELAY_STATE", home / ".local/state/bird-world/relay-push-state.json"))
    if rp.exists():
        try:
            relay = json.loads(rp.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            relay = {}
    probs = health.problems(st, si, _ts(relay.get("lastSuccess")), now, err, _ts(relay.get("lastAttempt")))

    sf = out_dir / "watch-state.json"
    state = json.loads(sf.read_text(encoding="utf-8")) if sf.exists() else {}
    alert, recovered, state = decide(probs, state, now)
    sf.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")

    (out_dir / "latest.json").write_text(json.dumps({"now": now.isoformat(timespec="seconds"), "problems": probs,
                                                     "station": st, "system": si, "relay": relay},
                                                    ensure_ascii=False, indent=1), encoding="utf-8")
    md = out_dir / "latest.md"
    md.write_text(health.weekly_markdown(st, si, probs) if st else
                  f"# 电台体检（{now:%F %H:%M}）\n\n" + "\n".join(f"- {t}" for _, t in probs) + "\n", encoding="utf-8")
    if st and now.weekday() == 0:
        y, w, _ = now.isocalendar()
        wk = out_dir / "reports" / f"{y}-W{w:02d}.md"
        if not wk.exists():
            wk.parent.mkdir(parents=True, exist_ok=True)
            wk.write_text(md.read_text(encoding="utf-8"), encoding="utf-8")

    cmd = env.get("BW_NOTIFY_CMD")
    if alert:
        notify(cmd, "鸟鸣电台需要看一下", "；".join(alert)[:240], md)
    if recovered:
        notify(cmd, "鸟鸣电台已恢复", "；".join(recovered)[:240], md)
    print(f"{now:%F %T} 问题 {len(probs)} 个" + (f"：{'；'.join(t for _, t in probs)}" if probs else "")
          + (f" | 已提醒 {len(alert)}" if alert else "") + (f" | 已恢复 {len(recovered)}" if recovered else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""把公开数据 feed.json 推到网站：POST <endpoint>，请求头 Authorization: Bearer <口令>。

- 口令只从文件读（默认 /etc/bird-world/feed-token），不写日志、不进状态文件、不出现在报错里。
- 发送前再查一遍：结构符合契约、不是演示数据（除非明确允许）、没有经纬度、城市只到市一级、不超过 512 KB。
- 网络错误、超时、429 和 5xx 会重试 3 次（间隔 2、4、8 秒）；400/401/403 不重试，直接失败。
- 每次推送的结果写进一个状态文件，供 deploy/doctor.sh 检查「最近 30 分钟内推成功过」。
"""
from __future__ import annotations

import json
import os
import re
import stat
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .feed import FeedError, check_city
from .schema import validate_feed

DEFAULT_ENDPOINT = "https://bird-world.pages.dev/api/station/feed"
DEFAULT_TOKEN_FILE = "/etc/bird-world/feed-token"
MAX_BYTES = 512 * 1024
RETRIES = 3
RETRY_STATUS = {408, 425, 429, 500, 502, 503, 504}
COORD_KEY = re.compile(r"^(lat|lon|lng|latitude|longitude|coords?|coordinates?|geo|location|gps)$", re.I)
COORD_TEXT = re.compile(r"-?\d{1,3}\.\d{2,}\s*[,，]\s*-?\d{1,3}\.\d{2,}")


class PushError(RuntimeError):
    pass


def read_token(path: Path) -> str:
    path = Path(path)
    try:
        st = path.stat()
    except FileNotFoundError:
        raise PushError(f"找不到推送口令文件 {path}") from None
    if st.st_mode & stat.S_IROTH or st.st_mode & stat.S_IWOTH:
        raise PushError(f"推送口令文件 {path} 对所有用户可读写，请先 chmod 640 或 600")
    tok = path.read_text(encoding="utf-8").strip()
    if len(tok) < 16 or any(c.isspace() for c in tok):
        raise PushError(f"推送口令文件 {path} 的内容不像口令（太短或含空白）")
    return tok


def _coord_problems(obj, where="feed") -> list[str]:
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if COORD_KEY.match(str(k)):
                out.append(f"{where}.{k}")
            out += _coord_problems(v, f"{where}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out += _coord_problems(v, f"{where}[{i}]")
    elif isinstance(obj, str) and COORD_TEXT.search(obj):
        out.append(where)
    return out


def prepare(feed: dict, allow_demo: bool = False) -> bytes:
    """推送前的检查（纵深防御：导出时已经查过一次），返回要发送的字节。"""
    if feed.get("station", {}).get("demo") and not allow_demo:
        raise PushError("这是演示数据（station.demo = true），不推送；确需推送请加 --allow-demo")
    bad = _coord_problems(feed)
    if bad:
        raise PushError(f"数据里有疑似经纬度的字段或文字，拒绝推送：{', '.join(bad[:5])}")
    try:
        check_city(feed.get("station", {}).get("city", ""))
    except FeedError as e:
        raise PushError(str(e)) from None
    body = {**feed, "detections": [{k: v for k, v in d.items() if k != "clip"} for d in feed["detections"]]}
    validate_feed(body)
    data = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(data) > MAX_BYTES:
        raise PushError(f"数据 {len(data)} 字节，超过网站上限 {MAX_BYTES}；调小 export.max_detections")
    return data


def _redact(text: str, token: str) -> str:
    return text.replace(token, "<口令已隐去>") if token else text


def post(data: bytes, endpoint: str, token: str, *, timeout: float = 20, retries: int = RETRIES,
         backoff: float = 2.0, sleep=None, log=print) -> int:
    """发送；成功返回 HTTP 状态码，失败抛 PushError。log 只会收到不含口令的文字。"""
    if not endpoint.startswith("https://") and not endpoint.startswith("http://127.0.0.1"):
        raise PushError("推送地址必须是 https（本机测试可用 http://127.0.0.1）")
    last = ""
    for attempt in range(retries + 1):
        if attempt:
            wait = backoff * 2 ** (attempt - 1)
            log(f"第 {attempt} 次重试，{wait:.0f} 秒后……（上次：{last}）")
            (sleep or time.sleep)(wait)
        req = urllib.request.Request(endpoint, data=data, method="POST", headers={
            "Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "bird-world-station/0.1"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status
        except urllib.error.HTTPError as e:
            detail = _redact(e.read(300).decode("utf-8", "replace"), token).strip()
            last = f"HTTP {e.code} {detail}".strip()
            if e.code not in RETRY_STATUS:
                hint = {401: "口令不对", 403: "没有权限", 400: "网站拒收了数据", 413: "数据太大"}.get(e.code, "")
                raise PushError(f"推送失败：{last}{('（' + hint + '）') if hint else ''}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = _redact(f"{type(e).__name__}: {getattr(e, 'reason', e)}", token)
    raise PushError(f"推送失败，已重试 {retries} 次：{last}")


def write_state(path: Path, ok: bool, message: str, detections: int | None = None) -> None:
    """记下这次推送的结果。原子写入；只含时间、成败、条数和不含口令的说明。"""
    path = Path(path)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    prev = {}
    if path.exists():
        try:
            prev = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            prev = {}
    state = {"lastAttempt": now, "lastOk": ok, "message": message,
             "lastSuccess": now if ok else prev.get("lastSuccess"),
             "detections": detections if ok else prev.get("detections")}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def push_file(feed_path: Path, endpoint: str, token_file: Path, state: Path | None = None, *,
              dry_run: bool = False, timeout: float = 20, log=print) -> str:
    """推一个已经导出好的 feed.json（中转机用：监测站连不上网站时，由同一局域网里能上网的电脑代推）。

    与站上直推走同一套检查（prepare）；dry_run 只做检查、不读口令、不发送。返回一行结果说明。
    """
    try:
        try:
            f = json.loads(Path(feed_path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            raise PushError(f"读不了 {feed_path}：{type(e).__name__}") from None
        data = prepare(f)
        n = len(f["detections"])
        if dry_run:
            return f"检查通过（未发送）：{n} 条，{len(data)} 字节"
        code = post(data, endpoint, read_token(token_file), timeout=timeout, log=log)
    except (PushError, ValueError) as e:
        if state is not None and not dry_run:
            write_state(state, False, str(e))
        raise PushError(str(e) if str(e).startswith("推送失败") else f"推送失败：{e}") from None
    msg = f"已推送 {n} 条到 {endpoint}（HTTP {code}）"
    if state is not None:
        write_state(state, True, msg, n)
    return msg

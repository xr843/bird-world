"""带磁盘缓存与限速的 HTTP 下载。

- 所有原始下载都缓存在 pipeline/.cache/ 下，重跑管线不重复请求。
- iNaturalist 接口限速 ≤ 1 次/秒（官方建议上限），其余站点同样客气对待。
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

USER_AGENT = "bird-world-pipeline/0.1 (+https://github.com/xr843/bird-world)"
PIPELINE_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = PIPELINE_DIR / ".cache"
MIN_INTERVAL_S = 1.05

_last_request = 0.0


def _throttle() -> None:
    global _last_request
    wait = MIN_INTERVAL_S - (time.monotonic() - _last_request)
    if wait > 0:
        time.sleep(wait)
    _last_request = time.monotonic()


def fetch_bytes(url: str, *, retries: int = 4, timeout: int = 90) -> bytes:
    """不经缓存地取一个 URL（带限速与重试）。"""
    last_err: Exception | None = None
    for attempt in range(retries):
        _throttle()
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(5 * (attempt + 1))
                continue
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last_err = e
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"下载失败 {url}: {last_err}")


def _cache_path(sub: str, key: str, suffix: str) -> Path:
    h = hashlib.sha1(key.encode()).hexdigest()[:16]
    return CACHE_DIR / sub / f"{h}{suffix}"


def get_json(base: str, params: dict | None = None, *, sub: str = "inat") -> dict:
    """GET 一个 JSON 接口；结果按完整 URL 缓存。"""
    url = base
    if params:
        url += "?" + urllib.parse.urlencode(params, doseq=True)
    p = _cache_path(sub, url, ".json")
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    data = json.loads(fetch_bytes(url))
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


def get_file(url: str, *, sub: str, name: str | None = None) -> Path:
    """下载文件到缓存目录并返回本地路径（已存在则直接返回）。"""
    if name is None:
        tail = urllib.parse.urlparse(url).path.rsplit("/", 1)[-1]
        ext = ("." + tail.rsplit(".", 1)[-1][:5]) if "." in tail else ""
        p = _cache_path(sub, url, ext)
    else:
        p = CACHE_DIR / sub / name
    if p.exists() and p.stat().st_size > 0:
        return p
    data = fetch_bytes(url)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".part")
    tmp.write_bytes(data)
    tmp.replace(p)
    return p

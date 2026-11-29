"""人工核对过的补充插图（data/plates_extra.yaml）：下载、核实许可、裁切、存 WebP。"""
from __future__ import annotations

import html
import io
import re
import urllib.parse
from functools import lru_cache
from pathlib import Path

import yaml
from PIL import Image

from .http import get_file, get_json

MANIFEST = Path(__file__).resolve().parent.parent / "data" / "plates_extra.yaml"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
FETCH_WIDTH = 1600
MAX_WIDTH = 600


@lru_cache(maxsize=None)
def manifest() -> dict:
    return yaml.safe_load(MANIFEST.read_text(encoding="utf-8")) or {}


def _strip(v) -> str:
    return html.unescape(re.sub("<[^>]+>", "", str(v))).strip()


def fetch(entry: dict) -> tuple[Path, str, str]:
    """下载原图（宽 1600 的版本）并核实公有领域。返回 (本地文件, 可点开的出处页, 经由)。"""
    if entry["source"] == "commons":
        r = get_json(COMMONS_API, {"action": "query", "titles": entry["title"], "prop": "imageinfo",
                                   "iiprop": "url|extmetadata", "iiurlwidth": FETCH_WIDTH, "format": "json"},
                     sub="commons")
        page = next(iter(r["query"]["pages"].values()))
        ii = page["imageinfo"][0]
        lic = _strip(ii["extmetadata"].get("LicenseShortName", {}).get("value", "")).lower()
        if "public domain" not in lic:
            raise RuntimeError(f"{entry['title']} 在 Commons 上不是公有领域：{lic!r}")
        return get_file(ii.get("thumburl") or ii["url"], sub="commons/files"), ii["descriptionurl"], "Wikimedia Commons"
    if entry["source"] == "ia":
        item, n = entry["item"], int(entry["page"])
        md = get_json(f"https://archive.org/metadata/{item}/metadata", sub="ia")["result"]
        status = str(md.get("possible-copyright-status", "")).lower()
        if "public domain" not in status:
            raise RuntimeError(f"Internet Archive 条目 {item} 未标为公有领域：{status!r}")
        url = f"https://archive.org/download/{item}/page/n{n}_w{FETCH_WIDTH}.jpg"
        f = get_file(url, sub="ia/pages", name=f"{item}_n{n}_w{FETCH_WIDTH}.jpg")
        return f, f"https://archive.org/details/{item}/page/n{n}/mode/1up", \
            "Internet Archive（Biodiversity Heritage Library 扫描）"
    raise ValueError(f"未知 source：{entry['source']}")


def build(species_id: str, sci: str, media_dir: Path) -> dict | None:
    entry = manifest().get(sci)
    if not entry:
        return None
    src, source_url, via = fetch(entry)
    out = media_dir / "plates" / f"{species_id}.webp"
    im = Image.open(src).convert("RGB")
    w, h = im.size
    x0, y0, x1, y1 = entry["crop"]
    im = im.crop((round(x0 * w), round(y0 * h), round(x1 * w), round(y1 * h)))
    if im.width > MAX_WIDTH:
        im = im.resize((MAX_WIDTH, round(im.height * MAX_WIDTH / im.width)), Image.LANCZOS)
    out.parent.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    im.save(buf, "WEBP", quality=80, method=6)
    if not out.exists() or out.read_bytes() != buf.getvalue():
        out.write_bytes(buf.getvalue())
    plate = {"file": f"/media/plates/{species_id}.webp", "artist": entry["artist"], "work": entry["work"],
             "year": str(entry["year"]), "license": "public-domain", "sourceUrl": source_url, "via": via}
    plate["_caption"] = entry.get("caption", "")
    plate["_nameNote"] = entry.get("nameNote")
    return plate

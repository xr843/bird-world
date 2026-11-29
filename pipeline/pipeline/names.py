"""中文名：主来源 + 多方交叉核对。

主来源：iNaturalist zh-CN 俗名（locale=zh-CN）。原因见 README：没有找到
郑光美《中国鸟类分类与分布名录（第四版）》可信的机器可读版本，所以不声称名字出自该书。
个别 iNaturalist 没有独立条目的种，用 data/name_overrides.json 里写明出处的名字。

交叉核对（只比对、不采用，所有不一致写进 reports/name_crosscheck.md）：
- 中国观鸟年报-中国鸟类名录 v10.0（CBR，社区仓库 makenv/bird-list-en 里的 CSV 转换版）
- 鸟有记 Chinese-bird-name-bridge（IOC 学名 + 「郑四兼容」整理，CC BY-NC 4.0）
- 中国生物物种名录 2023 版（Catalogue of Life China，CC BY-NC 4.0）
- BirdNET 3.0 自带 zh-CN 标签；BirdNET 2.4 自带 zh 标签（繁体，转简体后比对）
"""
from __future__ import annotations

import csv
import json
import re
import zipfile
from functools import lru_cache
from pathlib import Path

from . import birdnet_labels
from .http import CACHE_DIR, get_file
from .plates import PLATE_ALIASES

DATA = Path(__file__).resolve().parent.parent / "data"
CJK = re.compile(r"[一-鿿]")

CBR_URL = ("https://raw.githubusercontent.com/makenv/bird-list-en/"
           "aa0dba25679670d131a2a60331f6a0ebbbc2cf3c/v10_0.csv")
NIAOYOUJI_URL = ("https://raw.githubusercontent.com/Niaoyouji/Chinese-bird-name-bridge/"
                 "28982a4182ad5358adff43102437fca74ab54c53/data/ioc-species-db.json")
COL_CHINA_URL = "http://www.gbifchina.org.cn/archive.do?r=chinacol2023"

INAT_SOURCE = "iNaturalist zh-CN"


def overrides() -> dict:
    return json.loads((DATA / "name_overrides.json").read_text(encoding="utf-8"))


def _aliases(sci: str) -> list[str]:
    out = [sci]
    for s in birdnet_labels.SYNONYMS.get(sci, []) + PLATE_ALIASES.get(sci, []):
        if s not in out:
            out.append(s)
    return out


@lru_cache(maxsize=None)
def cbr() -> tuple[dict[str, str], dict[str, str]]:
    """返回 (学名->中文名, 科学名->科中文名)。"""
    p = get_file(CBR_URL, sub="names", name="cbr_v10.csv")
    sp, fam = {}, {}
    for row in csv.reader(open(p, encoding="utf-8")):
        if len(row) < 4:
            continue
        if row[1].isupper():
            fam[row[3].split(" (")[0].strip()] = row[2].strip()
        elif " " in row[1]:
            sp[row[1].strip()] = row[2].strip()
    return sp, fam


@lru_cache(maxsize=None)
def niaoyouji() -> dict[str, str]:
    p = get_file(NIAOYOUJI_URL, sub="names", name="niaoyouji-ioc-species-db.json")
    d = json.loads(p.read_text(encoding="utf-8"))
    return {s["latin"]: s["names"].get("zh_CN", {}).get("primary", "") for s in d["species"]}


@lru_cache(maxsize=None)
def col_china() -> dict[str, str]:
    """学名（含同义名）-> 接受名的中文名。"""
    p = get_file(COL_CHINA_URL, sub="names", name="colchina2023-dwca.zip")
    rows = []
    with zipfile.ZipFile(p) as z, z.open("taxon.txt") as f:
        header = f.readline().decode("utf-8").rstrip("\n").split("\t")
        ix = {h: i for i, h in enumerate(header)}
        for line in f:
            r = line.decode("utf-8").rstrip("\n").split("\t")
            if len(r) < len(header) or r[ix["class"]] != "Aves":
                continue
            rows.append(r)
    accepted = {}
    for r in rows:
        if r[ix["taxonomicStatus"]] == "Accepted" and " subsp. " not in r[ix["scientificName"]]:
            accepted[r[ix["scientificName"]]] = r[ix["vernacularName"]]
    out = dict(accepted)
    for r in rows:
        if r[ix["taxonomicStatus"]] == "Synonym":
            acc = r[ix["acceptedNameUsage"]]
            if acc in accepted and r[ix["scientificName"]] not in out:
                out[r[ix["scientificName"]]] = accepted[acc]
    return out


@lru_cache(maxsize=None)
def _t2s():
    import opencc
    return opencc.OpenCC("t2s")


def _lookup(table: dict[str, str], sci: str) -> tuple[str, str] | None:
    for a in _aliases(sci):
        if table.get(a):
            return a, table[a]
    return None


def crosscheck(sci: str, zh: str, birdnet_map: dict[str, list[str]]) -> list[dict]:
    """返回各核对来源给出的名字（只列出与 zh 不一致的）。"""
    found: list[dict] = []
    sp, _ = cbr()
    for label, table in [("中国观鸟年报-中国鸟类名录 v10.0", sp), ("鸟有记 name-bridge（郑四兼容）", niaoyouji()),
                         ("中国生物物种名录 2023", col_china())]:
        hit = _lookup(table, sci)
        found.append({"source": label, "sci_src": hit[0] if hit else "", "zh_src": hit[1] if hit else "（未收录）"})
    b30 = birdnet_labels.load("3.0")
    for s in birdnet_map.get("3.0", []):
        found.append({"source": "BirdNET 3.0 zh-CN", "sci_src": s, "zh_src": b30[s]["zh_cn"] or "（无）"})
    b24 = birdnet_labels.load("2.4")
    for s in birdnet_map.get("2.4", []):
        raw = b24[s]["zh"]
        found.append({"source": "BirdNET 2.4 zh（繁转简）", "sci_src": s,
                      "zh_src": _t2s().convert(raw) if CJK.search(raw) else f"（仍是英文：{raw}）",
                      "raw": raw})
    return [f for f in found if f["zh_src"] != zh]


def family_crosscheck(family_sci: str, family_zh: str) -> str | None:
    _, fam = cbr()
    other = fam.get(family_sci)
    if other and other != family_zh:
        return other
    return None

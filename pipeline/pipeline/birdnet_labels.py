"""BirdNET 标签表（2.4 与 3.0）的离线快照与学名映射。

快照由 scripts/dump_birdnet_labels.py 从 birdnet 包导出，存在 data/birdnet/ 下。
"""
from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "birdnet"

# 本站学名（随 iNaturalist / 现行名录） -> BirdNET 可能使用的旧名或同义名
SYNONYMS: dict[str, list[str]] = {
    "Spilopelia chinensis": ["Streptopelia chinensis"],
    "Turdus mandarinus": ["Turdus merula"],
    "Spodiopsar sericeus": ["Sturnus sericeus"],
    "Spodiopsar cineraceus": ["Sturnus cineraceus"],
    "Gracupica nigricollis": ["Sturnus nigricollis"],
    "Schoeniclus spodocephalus": ["Emberiza spodocephala"],
    "Schoeniclus elegans": ["Emberiza elegans"],
    "Schoeniclus pusillus": ["Emberiza pusilla"],
    "Schoeniclus rusticus": ["Emberiza rustica"],
    "Schoeniclus chrysophrys": ["Emberiza chrysophrys"],
    "Schoeniclus tristrami": ["Emberiza tristrami"],
    "Suthora webbiana": ["Sinosuthora webbiana"],
    "Pterorhinus perspicillatus": ["Garrulax perspicillatus"],
    "Pterorhinus pectoralis": ["Garrulax pectoralis"],
    "Pterorhinus sannio": ["Garrulax sannio", "Ianthocincla sannio"],
    "Periparus venustulus": ["Pardaliparus venustulus"],
    "Yungipicus canicapillus": ["Dendrocopos canicapillus"],
    "Lophospiza trivirgata": ["Accipiter trivirgatus"],
    "Thinornis dubius": ["Charadrius dubius"],
    "Ardea coromanda": ["Bubulcus coromandus"],
    "Botaurus sinensis": ["Ixobrychus sinensis"],
    # 远东山雀/大山雀：BirdNET 2.4 有 Parus minor；3.0 没有，东亚的大山雀并在 Parus cinereus 下
    "Parus minor": ["Parus cinereus"],
    "Horornis fortipes": ["Cettia fortipes"],
    "Horornis canturians": ["Cettia canturians"],
    "Phylloscopus valentini": ["Seicercus valentini"],
}


@lru_cache(maxsize=None)
def load(version: str) -> dict[str, dict]:
    """返回 {学名: 行}。version 取 "2.4" 或 "3.0"。"""
    path = DATA / f"labels_{version}.tsv"
    with open(path, encoding="utf-8") as f:
        return {r["sci"]: r for r in csv.DictReader(f, delimiter="\t")}


@lru_cache(maxsize=None)
def by_inat_id_30() -> dict[int, list[str]]:
    out: dict[int, list[str]] = {}
    for sci, r in load("3.0").items():
        if r.get("inat_id", "").isdigit():
            out.setdefault(int(r["inat_id"]), []).append(sci)
    return out


def labels_for(sci: str, inat_taxon_id: int | None = None) -> dict[str, list[str]]:
    """给出本种在 BirdNET 两个版本里对应的学名。

    返回 {"2.4": [...], "3.0": [...], "all": [...]}。匹配方式：本名、SYNONYMS 里的同义名、
    以及 BirdNET 3.0 标签自带的 iNaturalist 编号与本种一致的条目。
    """
    candidates = [sci, *SYNONYMS.get(sci, [])]
    res: dict[str, list[str]] = {"2.4": [], "3.0": []}
    for v in ("2.4", "3.0"):
        table = load(v)
        res[v] = [c for c in candidates if c in table]
    if inat_taxon_id is not None:
        for s in by_inat_id_30().get(inat_taxon_id, []):
            if s not in res["3.0"]:
                res["3.0"].append(s)
    allv: list[str] = []
    for v in ("2.4", "3.0"):
        for s in res[v]:
            if s not in allv:
                allv.append(s)
    # 现行学名排在最前
    allv.sort(key=lambda s: s != sci)
    res["all"] = allv
    return res

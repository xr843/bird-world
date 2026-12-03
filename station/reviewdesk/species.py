"""把 BirdNET 的学名对上 bird-world 的物种 id。

有 src/data/species.json 时，用其中每种的 birdnetLabels（含旧名/同义词）；
没有时退回：先按 station.toml 的 [synonyms] 换成名录学名，再转小写连字符。
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


def slug(sci: str) -> str:
    return "-".join(sci.strip().lower().split())


@dataclass(frozen=True)
class Resolved:
    species_id: str
    sci: str           # 名录学名
    zh: str | None     # 规范简体中文名（来自 species.json），可能没有


class SpeciesIndex:
    def __init__(self, species_json: Path | None = None, synonyms: dict[str, str] | None = None,
                 labels_tsv: Path | None = None):
        self.synonyms = {k.lower(): v for k, v in (synonyms or {}).items()}
        self.label_zh: dict[str, str] = {}   # 学名小写 -> BirdNET 3.0 简体中文名
        self.label_group: dict[str, str] = {}  # 学名小写 -> 类群（Aves / Insecta / Amphibia / Mammalia / Anthropogenic …）
        if labels_tsv and Path(labels_tsv).exists():
            lines = Path(labels_tsv).read_text(encoding="utf-8").splitlines()
            head = lines[0].split("\t")
            i_sci, i_zh = head.index("sci"), head.index("zh_cn")
            i_grp = head.index("taxon_group") if "taxon_group" in head else None
            for ln in lines[1:]:
                cols = ln.split("\t")
                if i_grp is not None and len(cols) > i_grp and cols[i_grp].strip():
                    self.label_group[cols[i_sci].strip().lower()] = cols[i_grp].strip()
                if len(cols) > i_zh and cols[i_zh].strip():
                    self.label_zh[cols[i_sci].strip().lower()] = cols[i_zh].strip()
        self.by_label: dict[str, Resolved] = {}
        self.source = "fallback"
        if species_json and Path(species_json).exists():
            data = json.loads(Path(species_json).read_text(encoding="utf-8"))
            items = data if isinstance(data, list) else data.get("species", [])
            for s in items:
                r = Resolved(s["id"], s["sci"], s.get("zh"))
                for lab in [s["sci"], *s.get("birdnetLabels", [])]:
                    self.by_label[lab.strip().lower()] = r
            self.source = str(species_json)

    def resolve(self, birdnet_sci: str) -> Resolved:
        """图鉴收录的种：图鉴的 id/学名/中文名；未收录的：同义词换算后的学名 + BirdNET 3.0 简体中文名。"""
        key = birdnet_sci.strip().lower()
        if key in self.by_label:
            return self.by_label[key]
        sci = self.synonyms.get(key, birdnet_sci.strip())
        if sci.lower() in self.by_label:
            return self.by_label[sci.lower()]
        zh = self.label_zh.get(sci.lower()) or self.label_zh.get(key)
        return Resolved(slug(sci), sci, zh)


    def group(self, birdnet_sci: str) -> str:
        """类群；查不到的（含图鉴收录的鸟、旧标签）按鸟算。"""
        return self.label_group.get(birdnet_sci.strip().lower(), "Aves")

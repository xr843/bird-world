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
    def __init__(self, species_json: Path | None = None, synonyms: dict[str, str] | None = None):
        self.synonyms = {k.lower(): v for k, v in (synonyms or {}).items()}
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
        key = birdnet_sci.strip().lower()
        if key in self.by_label:
            return self.by_label[key]
        sci = self.synonyms.get(key, birdnet_sci.strip())
        if sci.lower() in self.by_label:
            return self.by_label[sci.lower()]
        return Resolved(slug(sci), sci, None)

"""自动放行规则。规则本身只来自 config/release.toml 一个文件。"""
from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

ID_RE = re.compile(r"^[a-z]+(-[a-z]+)+$")


@dataclass(frozen=True)
class ReleaseRule:
    min_confidence: float
    common: frozenset[str]

    @classmethod
    def load(cls, path: Path) -> "ReleaseRule":
        d = tomllib.loads(Path(path).read_text(encoding="utf-8"))
        mc = float(d["min_confidence"])
        if not 0.5 <= mc <= 1.0:
            raise ValueError(f"min_confidence 应在 0.5–1.0 之间，实际 {mc}")
        common = d.get("common") or []
        bad = [s for s in common if not ID_RE.match(s)]
        if bad:
            raise ValueError(f"common 里有不是物种 id 的条目：{bad}")
        return cls(min_confidence=mc, common=frozenset(common))

    def auto_release(self, species_id: str, confidence: float) -> bool:
        """True = 不经人工直接上墙。两个条件缺一不可。"""
        return species_id in self.common and confidence >= self.min_confidence

    def reason(self, species_id: str, confidence: float) -> str:
        if self.auto_release(species_id, confidence):
            return "本地常见且高置信，自动放行"
        if species_id not in self.common:
            return "不在本地常见种名单，必须人工确认"
        return f"置信 {confidence:.0%} 低于 {self.min_confidence:.0%}，需人工确认"

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

STATION_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = STATION_DIR / "config" / "station.toml"


@dataclass
class Config:
    raw: dict
    base: Path

    @classmethod
    def load(cls, path: Path | None = None) -> "Config":
        p = Path(path or DEFAULT_CONFIG).resolve()
        return cls(tomllib.loads(p.read_text(encoding="utf-8")), p.parent)

    def path(self, key: str) -> Path | None:
        v = self.raw["paths"].get(key)
        return (self.base / v).resolve() if v else None

    @property
    def station(self) -> dict:
        return self.raw["station"]

    @property
    def birdnetgo_url(self) -> str:
        return self.raw["birdnetgo"]["base_url"].rstrip("/")

    @property
    def synonyms(self) -> dict[str, str]:
        return self.raw.get("synonyms", {})

"""BirdNET-Go HTTP API（/api/v2）的最小客户端。只读，不改它的数据。"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request

from . import db
from .species import SpeciesIndex

PAGE = 1000  # BirdNET-Go 的 numResults 上限（internal/api/v2/detections/detections.go: maxNumResults）


class Client:
    def __init__(self, base_url: str, timeout: float = 15):
        self.base = base_url.rstrip("/") + "/api/v2"
        self.timeout = timeout

    def get_json(self, path: str, **params):
        q = ("?" + urllib.parse.urlencode(params)) if params else ""
        with urllib.request.urlopen(self.base + path + q, timeout=self.timeout) as r:
            return json.load(r)

    def detections(self, start_date: str | None = None):
        """按时间正序翻页取全部识别。start_date=YYYY-MM-DD 时只取那天及以后。"""
        offset = 0
        while True:
            params = {"numResults": PAGE, "offset": offset, "sortBy": "date_asc"}
            if start_date:
                params.update(queryType="search", start_date=start_date)
            page = self.get_json("/detections", **params)
            rows = page.get("data") or []
            yield from rows
            offset += len(rows)
            if not rows or offset >= page.get("total", 0):
                return

    def installed_models(self) -> list[dict]:
        return self.get_json("/models/installed")

    def audio_url(self, detection_id: int) -> str:
        return f"{self.base}/audio/{int(detection_id)}"


def model_label(installed: list[dict]) -> str | None:
    """把已装模型列表写成一句公开描述，如「BirdNET+ v3.0.1 + Geomodel v3.0.2 地理过滤（BirdNET-Go）」。"""
    by = {m["catalogId"]: m.get("version", "") for m in installed}
    if "birdnet-plus-v3.0" in by:
        s = f"BirdNET+ v{by['birdnet-plus-v3.0']}"
    elif "birdnet-v3.0" in by:
        s = f"BirdNET v{by['birdnet-v3.0']}（预览版）"
    elif "birdnet-v2.4" in by:
        s = "BirdNET v2.4"
    else:
        return None
    if "birdnet-geomodel-v3" in by:
        s += f" + Geomodel v{by['birdnet-geomodel-v3']} 地理过滤"
    return s + "（BirdNET-Go）"


def to_row(raw: dict, species: SpeciesIndex) -> dict:
    r = species.resolve(raw["scientificName"])
    contrib = raw.get("modelContributions") or []
    model = ", ".join(f"{c.get('modelName')} {c.get('modelVersion')}" for c in contrib) or raw.get("modelType")
    return {
        "id": int(raw["id"]),
        "birdnet_sci": raw["scientificName"],
        "species_id": r.species_id,
        "sci": r.sci,
        "zh": r.zh or raw.get("commonName"),
        "time": raw["timestamp"],
        "begin_time": raw.get("beginTime"),
        "end_time": raw.get("endTime"),
        "confidence": float(raw["confidence"]),
        "clip_name": raw.get("clipName"),
        "model": model,
    }


def ingest(con, client: Client, species: SpeciesIndex) -> dict:
    """增量拉取：从库里最新一条的日期起重拉（同一天的重复记录靠主键跳过）。"""
    last = con.execute("SELECT max(time) FROM detections").fetchone()[0]
    start = last[:10] if last else None
    seen = new = 0
    for raw in client.detections(start_date=start):
        seen += 1
        new += db.upsert_detection(con, to_row(raw, species))
    con.commit()
    try:
        label = model_label(client.installed_models())
        if label:
            db.set_meta(con, "model", label)
    except OSError:
        pass
    db.set_meta(con, "last_poll", db.now())
    return {"seen": seen, "new": new}

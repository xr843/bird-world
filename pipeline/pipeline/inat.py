"""iNaturalist 接口封装（全部经 http.get_json 缓存 + 限速）。"""
from __future__ import annotations

from .http import get_json
from .licenses import ALLOWED_RECORDING_LICENSES

API = "https://api.inaturalist.org/v1"
AVES = 3
CHINA = 6903
EAST_CHINA = (6904, 7285, 53098)  # 上海、江苏、浙江


def species_counts(place_ids, *, sounds: bool = False, locale: str = "zh-CN",
                   max_pages: int = 10, extra: dict | None = None) -> list[dict]:
    """研究级鸟类物种计数（按记录数降序），自动翻页。"""
    if isinstance(place_ids, (list, tuple)):
        place_ids = ",".join(str(p) for p in place_ids)
    params = {"taxon_id": AVES, "place_id": place_ids, "quality_grade": "research",
              "per_page": 500, "locale": locale}
    if sounds:
        params["sounds"] = "true"
        params["sound_license"] = ",".join(sorted(ALLOWED_RECORDING_LICENSES))
    if extra:
        params.update(extra)
    out: list[dict] = []
    for page in range(1, max_pages + 1):
        d = get_json(f"{API}/observations/species_counts", {**params, "page": page})
        out += d["results"]
        if len(out) >= d["total_results"] or not d["results"]:
            break
    return out


def taxa(ids: list[int], locale: str) -> dict[int, dict]:
    out: dict[int, dict] = {}
    for i in range(0, len(ids), 30):
        chunk = ids[i:i + 30]
        d = get_json(f"{API}/taxa/{','.join(map(str, chunk))}", {"locale": locale})
        for t in d["results"]:
            out[t["id"]] = t
    return out


def month_histogram(taxon_id: int, place_id: int = CHINA) -> list[int]:
    d = get_json(f"{API}/observations/histogram", {
        "taxon_id": taxon_id, "place_id": place_id, "quality_grade": "research",
        "interval": "month_of_year", "date_field": "observed"})
    m = d["results"]["month_of_year"]
    return [int(m.get(str(i), 0)) for i in range(1, 13)]


def sound_observations(taxon_id: int, place_id: int = CHINA, per_page: int = 60) -> list[dict]:
    d = get_json(f"{API}/observations", {
        "taxon_id": taxon_id, "place_id": place_id, "quality_grade": "research",
        "sounds": "true", "sound_license": ",".join(sorted(ALLOWED_RECORDING_LICENSES)),
        "per_page": per_page, "order_by": "votes"})
    return d["results"]


def taxon_by_name(name: str) -> dict | None:
    d = get_json(f"{API}/taxa", {"q": name, "rank": "species", "is_active": "true", "per_page": 10})
    for t in d["results"]:
        if t["name"] == name:
            return t
    return None


def species_counts_near(lat: float, lng: float, radius: int, *, max_pages: int = 2, per_page: int = 100,
                        locale: str = "zh-CN") -> list[dict]:
    """某坐标半径 radius 公里内的研究级鸟类物种计数。"""
    out: list[dict] = []
    for page in range(1, max_pages + 1):
        d = get_json(f"{API}/observations/species_counts", {
            "lat": lat, "lng": lng, "radius": radius, "taxon_id": AVES, "quality_grade": "research",
            "per_page": per_page, "page": page, "locale": locale})
        out += d["results"]
        if len(out) >= d["total_results"] or not d["results"]:
            break
    return out

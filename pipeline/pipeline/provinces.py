"""中国省级行政区：iNaturalist 地点 ↔ 中文名。

iNaturalist 的地点编号不在这里写死，而是按英文名查 /v1/places/autocomplete，
只接受 admin_level=10（省级）且上级包含 China（6903）的结果，再缓存下来。
"""
from __future__ import annotations

from .http import get_json

API = "https://api.inaturalist.org/v1"
CHINA_PLACE_ID = 6903

# iNaturalist 英文地名 -> 中文省名
PROVINCES_ZH = {
    "Anhui": "安徽", "Beijing": "北京", "Chongqing": "重庆", "Fujian": "福建", "Gansu": "甘肃",
    "Guangdong": "广东", "Guangxi": "广西", "Guizhou": "贵州", "Hainan": "海南", "Hebei": "河北",
    "Heilongjiang": "黑龙江", "Henan": "河南", "Hubei": "湖北", "Hunan": "湖南", "Jiangsu": "江苏",
    "Jiangxi": "江西", "Jilin": "吉林", "Liaoning": "辽宁", "Nei Mongol": "内蒙古", "Ningxia": "宁夏",
    "Qinghai": "青海", "Shaanxi": "陕西", "Shandong": "山东", "Shanghai": "上海", "Shanxi": "山西",
    "Sichuan": "四川", "Tianjin": "天津", "Xinjiang": "新疆", "Xizang": "西藏", "Yunnan": "云南",
    "Zhejiang": "浙江",
}
# 自治区在 iNaturalist 里可能用别名
ALIASES = {"Nei Mongol": ["Inner Mongolia", "Nei Mongol"], "Xizang": ["Xizang", "Tibet"]}


def province_places() -> dict[int, str]:
    """返回 {iNaturalist place_id: 中文省名}。"""
    out: dict[int, str] = {}
    for en, zh in PROVINCES_ZH.items():
        found = None
        for q in ALIASES.get(en, [en]):
            d = get_json(f"{API}/places/autocomplete", {"q": q, "per_page": 10})
            for p in d.get("results", []):
                anc = p.get("ancestor_place_ids") or []
                if p.get("admin_level") == 10 and CHINA_PLACE_ID in anc and p["id"] != CHINA_PLACE_ID:
                    found = p["id"]
                    break
            if found:
                break
        if found is None:
            raise RuntimeError(f"iNaturalist 上找不到省级地点：{en}")
        out[found] = zh
    return out

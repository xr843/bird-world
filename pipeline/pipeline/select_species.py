"""挑选物种：华东（沪苏浙）研究级观察最多、BirdNET 3.0 能认、公园里听得到的约 60 种。

规则（按顺序）：
1. 必收：eval/species_shanghai20.tsv 里的 20 种（含远东山雀/大山雀 Parus minor）。
2. 候选：沪苏浙研究级鸟类观察数前 300 的物种。
3. 必须在 BirdNET 3.0 标签里有对应学名（本名、同义名或 iNaturalist 编号对得上）。
4. 去掉「看得到、少听到」的类群：雁鸭、䴙䴘、鹭类、鸬鹚、鸻鹬鸥、鹰隼等
   （EXCLUDED_ORDERS）；例外 ALLOW_ANYWAY 里在城市公园常被听到的几种。
5. 中国境内开放许可的录音少于 2 条的不收（图鉴页需要能放出鸣声）。
6. 按「华东观察数 × √(1 + 中国境内开放许可录音数)」排序取足 60 种：
   观察多代表常见，录音多代表人们常听到它叫。
7. 华南补充：取某个华南城市
   40 公里内研究级观察前 200 种，按同样的 3–5 条规则过滤，去掉已选的，
   按「华南观察数 × √(1 + 录音数)」再取 EXTRA_ADDITIONS 种。哪些种是为华南补的，
   见每次生成的 reports/species_selection.md（「来源」一列）。
"""
from __future__ import annotations

import csv
import math
from pathlib import Path

from . import birdnet_labels, inat

REPO = Path(__file__).resolve().parents[2]
EVAL_TSV = REPO / "eval" / "species_shanghai20.tsv"
TARGET = 60
EXTRA = {"lat": None, "lng": None, "radius": 40}  # 坐标不进仓库
EXTRA_ADDITIONS = 18

EXCLUDED_ORDERS = {
    "Anseriformes", "Podicipediformes", "Pelecaniformes", "Suliformes", "Charadriiformes",
    "Accipitriformes", "Falconiformes", "Ciconiiformes", "Gaviiformes", "Procellariiformes",
    "Phoenicopteriformes",
}
ALLOW_ANYWAY = {"Tachybaptus ruficollis", "Nycticorax nycticorax"}  # 小䴙䴘的颤音、夜鹭夜里的「呱」声在公园很常听到
EXCLUDED_SPECIES = {
    "Cygnus atratus", "Columba livia",  # 外来/家养逸出种
    "Lophura nycthemera",  # 白鹇：华南记录多，但开放许可录音只有 2 条，叫声并不常被录到
    # 橙腹叶鹎：仅 2 条开放许可录音，BirdNET 3.0 两条都认不出；且 iNaturalist 的 hardwickii 未拆分，
    # 中国观鸟年报名录把华南的种另列（hardwickii 称「黄冠橙腹叶鹎」），名称归属待人工核定
    "Chloropsis hardwickii",
}

# iNaturalist 上没有独立条目的种 -> 并入的 iNaturalist 类群编号
INAT_TAXON_OVERRIDE = {"Parus minor": 339691}  # iNaturalist 把远东山雀并入 Parus cinereus


def mandatory() -> list[str]:
    with open(EVAL_TSV, encoding="utf-8") as f:
        return [r["scientific"] for r in csv.DictReader(f, delimiter="\t")]


def _order_of(taxon: dict, details: dict[int, dict]) -> str:
    t = details.get(taxon["id"], {})
    for a in t.get("ancestors", []):
        if a["rank"] == "order":
            return a["name"]
    return ""


def select() -> list[dict]:
    """返回 [{"sci", "inat_id", "east_obs", "china_sounds", "mandatory"}]，按得分排序。"""
    east = inat.species_counts(list(inat.EAST_CHINA), max_pages=1)  # 前 500 种
    east = [r for r in east if r["taxon"]["rank"] == "species"][:300]
    sounds = inat.species_counts(inat.CHINA, sounds=True)
    sound_n = {r["taxon"]["id"]: r["count"] for r in sounds}
    east_n = {r["taxon"]["id"]: r["count"] for r in east}

    must = mandatory()
    must_ids: dict[int, str] = {}
    for sci in must:
        if sci in INAT_TAXON_OVERRIDE:
            must_ids[INAT_TAXON_OVERRIDE[sci]] = sci
            continue
        t = inat.taxon_by_name(sci)
        if t is None:
            raise RuntimeError(f"iNaturalist 找不到必收物种 {sci}")
        must_ids[t["id"]] = sci

    details = inat.taxa([r["taxon"]["id"] for r in east], "en")
    chosen: list[dict] = []
    for tid, sci in must_ids.items():
        chosen.append({"sci": sci, "inat_id": tid, "east_obs": east_n.get(tid, 0),
                       "china_sounds": sound_n.get(tid, 0), "mandatory": True})
    pool = []
    for r in east:
        t = r["taxon"]
        if t["id"] in must_ids or t["name"] in EXCLUDED_SPECIES:
            continue
        if _order_of(t, details) in EXCLUDED_ORDERS and t["name"] not in ALLOW_ANYWAY:
            continue
        if not birdnet_labels.labels_for(t["name"], t["id"])["3.0"]:
            continue
        ns = sound_n.get(t["id"], 0)
        if ns < 2:
            continue
        pool.append({"sci": t["name"], "inat_id": t["id"], "east_obs": r["count"],
                     "china_sounds": ns, "mandatory": False,
                     "score": r["count"] * math.sqrt(1 + ns)})
    pool.sort(key=lambda x: -x["score"])
    chosen += pool[: max(0, TARGET - len(chosen))]
    for c in chosen:
        c["region"] = "华东"
    chosen += extra_additions({c["inat_id"] for c in chosen}, sound_n)
    return chosen


def extra_additions(have: set[int], sound_n: dict[int, int]) -> list[dict]:
    rows = inat.species_counts_near(**EXTRA, max_pages=2, per_page=100)
    rows = [r for r in rows if r["taxon"]["rank"] == "species"]
    details = inat.taxa([r["taxon"]["id"] for r in rows], "en")
    pool = []
    for r in rows:
        t = r["taxon"]
        if t["id"] in have or t["name"] in EXCLUDED_SPECIES:
            continue
        if _order_of(t, details) in EXCLUDED_ORDERS and t["name"] not in ALLOW_ANYWAY:
            continue
        if not birdnet_labels.labels_for(t["name"], t["id"])["3.0"]:
            continue
        ns = sound_n.get(t["id"], 0)
        if ns < 2:
            continue
        pool.append({"sci": t["name"], "inat_id": t["id"], "east_obs": 0, "extra_obs": r["count"],
                     "china_sounds": ns, "mandatory": False, "region": "华南",
                     "score": r["count"] * math.sqrt(1 + ns)})
    pool.sort(key=lambda x: -x["score"])
    return pool[:EXTRA_ADDITIONS]


if __name__ == "__main__":
    for i, c in enumerate(select(), 1):
        print(i, c["region"], c["sci"], c["inat_id"], c.get("extra_obs", c["east_obs"]), c["china_sounds"],
              "必收" if c["mandatory"] else "")

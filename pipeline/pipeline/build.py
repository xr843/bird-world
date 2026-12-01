"""bird-world 数据管线入口。

    cd pipeline && uv run python -m pipeline.build

产出：
- ../src/data/species.json          物种表（契约见 ../src/data/types.ts）
- ../public/media/plates/*.webp     插图
- ../public/media/audio/*.mp3       鸣声（≤20 秒，单声道 64 kbps）
- ../public/media/spectro/*.webp    频谱图（600×120，0–10 kHz）
- ../NOTICE-media.md                逐文件署名
- reports/name_crosscheck.md        中文名多方核对报告

所有原始下载缓存在 .cache/，重跑不重复请求；重跑结果相同（除非删缓存后上游数据变了）。
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from . import birdnet_labels, inat, names, plates, recordings
from .licenses import LICENSE_URLS
from .provinces import province_places
from .select_species import select

PIPELINE = Path(__file__).resolve().parent.parent
REPO = PIPELINE.parent
MEDIA = REPO / "public" / "media"
SPECIES_JSON = REPO / "src" / "data" / "species.json"
NOTICE = REPO / "NOTICE-media.md"
REPORTS = PIPELINE / "reports"
MAX_PROVINCES = 8


def species_id(sci: str) -> str:
    return sci.lower().replace(" ", "-")


def log(*a) -> None:
    print(*a, flush=True)


# ---------------- 统计 ----------------

def china_counts() -> dict[int, int]:
    rows = inat.species_counts(inat.CHINA)
    return {r["taxon"]["id"]: r["count"] for r in rows}


def province_counts(ids: set[int]) -> dict[int, list[dict]]:
    out: dict[int, list[dict]] = {i: [] for i in ids}
    for pid, zh in province_places().items():
        for r in inat.species_counts(pid):
            tid = r["taxon"]["id"]
            if tid in out:
                out[tid].append({"name": zh, "count": r["count"]})
    for tid in out:
        out[tid].sort(key=lambda x: (-x["count"], x["name"]))
        out[tid] = out[tid][:MAX_PROVINCES]
    return out


def taxon_rank(t: dict, rank: str) -> dict:
    for a in t.get("ancestors", []):
        if a["rank"] == rank:
            return a
    raise RuntimeError(f"{t['name']} 缺 {rank}")


# ---------------- 主流程 ----------------

def build(limit: int | None = None) -> list[dict]:
    picked = select()
    if limit:
        picked = picked[:limit]
    ids = [p["inat_id"] for p in picked]
    log(f"选出 {len(picked)} 种")
    REPORTS.mkdir(exist_ok=True)
    rows = ["# 物种选择", "", "由 `pipeline/select_species.py` 生成。来源「华东」= 沪苏浙常见种（含评测表 20 种必收）；"
            "「华南」= 补充的华南城市常见鸣禽（名单见 data/extra_species.tsv）。", "",
            "| # | 来源 | 学名 | iNaturalist 编号 | 华东/华南观察数 | 全国开放许可录音数 | 必收 |", "|---|---|---|---|---|---|---|"]
    for i, p in enumerate(picked, 1):
        n = p.get("extra_obs", p["east_obs"])
        rows.append(f"| {i} | {p['region']} | *{p['sci']}* | {p['inat_id']} | {n} | {p['china_sounds']} | {'是' if p['mandatory'] else ''} |")
    (REPORTS / "species_selection.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
    zh_taxa = inat.taxa(ids, "zh-CN")
    en_taxa = inat.taxa(ids, "en")
    china = china_counts()
    log("统计各省记录 …")
    provs = province_counts(set(ids))
    prov_map = province_places()
    over = names.overrides()

    species, cross_rows, fam_rows, rec_specs = [], [], [], []
    for i, p in enumerate(picked, 1):
        sci, tid = p["sci"], p["inat_id"]
        sid = species_id(sci)
        tz, te = zh_taxa[tid], en_taxa[tid]
        o = over.get(sci, {})
        zh = o.get("zh") or tz.get("preferred_common_name") or ""
        if not names.CJK.search(zh):
            raise RuntimeError(f"{sci} 没有中文名（iNaturalist 返回 {zh!r}），请在 data/name_overrides.json 补")
        zh_source = o.get("zhSource", names.INAT_SOURCE)
        en = o.get("en") or te.get("preferred_common_name") or te.get("english_common_name") or ""
        order_zh, order_en = taxon_rank(tz, "order"), taxon_rank(te, "order")
        fam_zh = taxon_rank(tz, "family")
        bn = birdnet_labels.labels_for(sci, tid)
        if not bn["3.0"]:
            raise RuntimeError(f"{sci} 在 BirdNET 3.0 里没有标签")
        log(f"[{i}/{len(picked)}] {zh} {sci}")

        notes = []
        if o.get("nameNote"):
            notes.append(o["nameNote"])
        else:
            old = [s for s in bn["all"] if s != sci]
            if old:
                notes.append(f"BirdNET 标签里写作 {'、'.join(old)}（旧名或同义名）。")
            if sci != tz["name"]:
                notes.append(f"iNaturalist 上的学名为 {tz['name']}。")

        for c in names.crosscheck(sci, zh, bn):
            cross_rows.append({"id": sid, "sci": sci, "zh": zh, **c})
        other_fam = names.family_crosscheck(fam_zh["name"], fam_zh.get("preferred_common_name", ""))
        if other_fam:
            fam_rows.append((fam_zh["name"], fam_zh.get("preferred_common_name", ""), other_fam))

        plate = plates.build_plate(sid, sci, MEDIA)
        if plate and plate.get("_nameNote"):
            notes.append(plate["_nameNote"])
        rec_specs.append({"sid": sid, "tid": tid, "labels": bn["all"]})

        sp = {
            "id": sid, "sci": sci, "zh": zh, "en": en, "zhSource": zh_source,
            "order": {"sci": order_zh["name"], "zh": order_zh.get("preferred_common_name", "")},
            "family": {"sci": fam_zh["name"], "zh": fam_zh.get("preferred_common_name", "")},
            "birdnetLabels": bn["all"], "inatTaxonId": tid,
            "months": inat.month_histogram(tid), "provinces": provs.get(tid, []),
            "chinaObs": china.get(tid, 0), "plate": plate, "recordings": [],
        }
        if notes:
            sp["nameNote"] = " ".join(notes)
        species.append(sp)

    log("挑选录音（BirdNET 3.0 确认目标鸟）…")
    recs = recordings.pick_all(rec_specs, prov_map, MEDIA)
    for sp in species:
        sp["recordings"] = recs[sp["id"]]
        # 清掉旧的多余编号
        for n in range(len(sp["recordings"]) + 1, 10):
            for f in (MEDIA / "audio" / f"{sp['id']}-{n}.mp3", PIPELINE / ".cache" / "trim" / f"{sp['id']}-{n}.json",
                      MEDIA / "spectro" / f"{sp['id']}-{n}.webp"):
                f.unlink(missing_ok=True)

    species.sort(key=lambda s: -s["chinaObs"])
    for sp in species:  # 介绍文字：data/intros/<id>.json，没有文件就不写 intro
        intro = load_intro(sp["id"])
        if intro:
            sp["intro"] = intro
    write_outputs(species, cross_rows, fam_rows)
    return species


def _public(obj):
    """去掉以下划线开头的内部字段（只给 NOTICE 用）。"""
    if isinstance(obj, dict):
        return {k: _public(v) for k, v in obj.items() if not k.startswith("_")}
    if isinstance(obj, list):
        return [_public(v) for v in obj]
    return obj


INTROS = PIPELINE / "data" / "intros"


def load_intro(species_id: str) -> dict | None:
    """读 data/intros/<id>.json（形状同 types.ts 的 Species.intro），只保留契约字段。"""
    f = INTROS / f"{species_id}.json"
    if not f.exists():
        return None
    d = json.loads(f.read_text(encoding="utf-8"))
    sources = []
    for src in d["sources"]:
        x = {"title": src["title"], "url": src["url"]}
        if src.get("license"):
            x["license"] = src["license"]
        sources.append(x)
    return {"sentences": [{"text": t["text"], "sourceIds": list(t["sourceIds"])} for t in d["sentences"]],
            "sources": sources}


def write_outputs(species: list[dict], cross_rows: list[dict], fam_rows: list) -> None:
    SPECIES_JSON.parent.mkdir(parents=True, exist_ok=True)
    SPECIES_JSON.write_text(json.dumps(_public(species), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    NOTICE.write_text(render_notice(species), encoding="utf-8")
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "name_crosscheck.md").write_text(render_crosscheck(species, cross_rows, fam_rows),
                                                encoding="utf-8")
    # 清理不再被引用的媒体文件
    used = {s["plate"]["file"] for s in species if s["plate"]}
    for s in species:
        for r in s["recordings"]:
            used |= {r["file"], r["spectrogram"]}
    for sub in ("plates", "audio", "spectro"):
        d = MEDIA / sub
        if not d.exists():
            continue
        for f in d.iterdir():
            if f"/media/{sub}/{f.name}" not in used:
                f.unlink()


def render_notice(species: list[dict]) -> str:
    today = dt.date.today().isoformat()
    L = ["# 第三方素材署名（NOTICE-media）", "",
         f"本文件由 `pipeline/` 自动生成（{today}），请勿手改；重新运行 `cd pipeline && uv run python -m pipeline.build` 即更新。",
         "",
         "bird-world 的代码采用 MIT 许可；下列插图与录音不在 MIT 范围内，各自沿用原许可。",
         "录音多为 CC BY-NC / CC BY-NC-SA（禁止商用），因此本站的媒体部分只能用于非商业用途。",
         "录音均经裁剪（用 BirdNET 3.0 找出目标鸟最明显的一段，最长 20 秒）、响度归一化并转为单声道 MP3；插图经缩放。频谱图由本项目根据裁剪后的录音生成，与录音同许可。",
         "经由 Fugleramme 的插图是其 CC BY-SA 4.0 切图的缩放版，按相同方式共享，仍以 CC BY-SA 4.0 提供。",
         "",
         "## 插图", "",
         "| 文件 | 物种 | 画家 | 出处 | 年代 | 许可 | 原图 | 经由 |",
         "|---|---|---|---|---|---|---|---|"]
    for s in species:
        p = s["plate"]
        if not p:
            continue
        via = p.get("via", "")
        if p.get("_viaFile"):
            via = f"[{via}]({p['_viaFile']})（切图 CC BY-SA 4.0，© Fugleramme 贡献者）"
        lic = p["license"]
        L.append(f"| `{p['file']}` | {s['zh']} *{s['sci']}* | {p['artist']} | *{p['work']}* | {p.get('year', '')} "
                 f"| [{lic}]({LICENSE_URLS.get(lic, '')}) | [原图]({p['sourceUrl']}) | {via} |")
    missing = [f"{s['zh']}（{s['sci']}）" for s in species if not s["plate"]]
    if missing:
        L += ["", f"暂无插图（{len(missing)} 种）：" + "、".join(missing)]
    L += ["", "## 鸣声录音", "",
          "全部来自 iNaturalist 研究级观察，署名为 iNaturalist 用户名，许可为录音者本人选定的许可。", "",
          "| 文件 | 物种 | 录音者 | 许可 | 原始署名 | 原观察 | 裁剪 | BirdNET 3.0 置信度 |",
          "|---|---|---|---|---|---|---|---|"]
    for s in species:
        for r in s["recordings"]:
            lic = r["license"]
            st, du = r.get("_trim", [0, r["durationS"]])
            L.append(f"| `{r['file']}`（频谱 `{r['spectrogram']}`） | {s['zh']} | {r['author']} "
                     f"| [{lic}]({LICENSE_URLS.get(lic, '')}) | {r.get('_attribution', '')} "
                     f"| [{r['sourceUrl'].rsplit('/', 1)[-1]}]({r['sourceUrl']}) | 从 {st:.1f} 秒起 {du:.1f} 秒 "
                     f"| {r.get('modelConfidence', '')} |")
    L += ["", "## 数据", "",
          "- 物种选择、月份分布、省份分布、记录数：iNaturalist API（研究级观察的汇总统计），https://www.inaturalist.org/",
          "- 中文名：见 `src/data/species.json` 每种的 `zhSource` 字段；核对报告见 `pipeline/reports/name_crosscheck.md`。",
          "- BirdNET 标签表：BirdNET（Cornell Lab of Ornithology & Chemnitz University of Technology）。", ""]
    return "\n".join(L)


def render_crosscheck(species: list[dict], rows: list[dict], fam_rows: list) -> str:
    L = ["# 中文名交叉核对", "",
         "由 `pipeline/` 自动生成。主来源见各物种 `zhSource`（多数为 iNaturalist zh-CN）。",
         "下表只列出**与本站所用名字不一致**的核对结果；BirdNET 2.4 的繁体名已转成简体再比。", "",
         "| 本站中文名 | 学名 | 核对来源 | 该来源的学名 | 该来源的中文名 |", "|---|---|---|---|---|"]
    for r in rows:
        sci_src = f"*{r['sci_src']}*" if r["sci_src"] else ""
        L.append(f"| {r['zh']} | *{r['sci']}* | {r['source']} | {sci_src} | {r['zh_src']} |")
    L += ["", "## 科名不一致（iNaturalist zh-CN vs 中国观鸟年报名录 v10.0）", "",
          "| 科 | iNaturalist | CBR v10.0 |", "|---|---|---|"]
    for f in sorted(set(fam_rows)):
        L.append(f"| *{f[0]}* | {f[1]} | {f[2]} |")
    L += ["", f"共 {len(species)} 种，{len({r['id'] for r in rows})} 种至少有一处不一致。", ""]
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, help="只处理前 N 种（调试用）")
    a = ap.parse_args(argv)
    sp = build(a.limit)
    n_rec = sum(len(s["recordings"]) for s in sp)
    n_plate = sum(1 for s in sp if s["plate"])
    log(f"完成：{len(sp)} 种，插图 {n_plate}，录音 {n_rec} 条 -> {SPECIES_JSON}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

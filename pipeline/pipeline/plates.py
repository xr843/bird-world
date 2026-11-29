"""插图：优先 Fugleramme 的 classic 切图，其次 Wikimedia Commons 上已核实公有领域的 19 世纪图谱。

- Fugleramme 切图本身以 CC BY-SA 4.0 发布（原图为公有领域或 CC 许可），所以 license 记 cc-by-sa-4.0，
  via 记 Fugleramme，sourceUrl 指向切图所依据的原始图版（取自其 manifest.json）。
- 只认学名完全一致（或纯命名变动的同义名）的切图：比如乌鸫 Turdus mandarinus 不用欧乌鸫 Turdus merula 的图。
- 画家、书名、年份由 SOURCES 表按 manifest 的 source 键给出；同一键涵盖多部书的，按原图 URL 细分；
  分不清是哪部书的切图不用（宁可缺图，不写错出处）。
- 绝不使用 AI 生成图。找不到合格插图就 plate = null。
"""
from __future__ import annotations

import html
import io
import json
import re
from dataclasses import dataclass

from PIL import Image

from .http import CACHE_DIR, get_file, get_json

FUGLERAMME_REPO = "arnegiacomo/fugleramme"
FUGLERAMME_REF = "main"
RAW = f"https://raw.githubusercontent.com/{FUGLERAMME_REPO}/{FUGLERAMME_REF}/assets/artwork/classic"
MAX_WIDTH = 600

# 纯命名变动（同一物种换了属名）的旧学名，可用于找切图文件名
PLATE_ALIASES = {
    "Spilopelia chinensis": ["Streptopelia chinensis"],
    "Spodiopsar sericeus": ["Sturnus sericeus"],
    "Spodiopsar cineraceus": ["Sturnus cineraceus"],
    "Gracupica nigricollis": ["Sturnus nigricollis"],
    "Schoeniclus spodocephalus": ["Emberiza spodocephala"],
    "Schoeniclus elegans": ["Emberiza elegans"],
    "Suthora webbiana": ["Sinosuthora webbiana", "Paradoxornis webbianus"],
    "Pterorhinus perspicillatus": ["Garrulax perspicillatus"],
    "Periparus venustulus": ["Pardaliparus venustulus", "Parus venustulus"],
    "Horornis fortipes": ["Cettia fortipes"],
    "Psilopogon virens": ["Megalaima virens"],
    "Yungipicus canicapillus": ["Dendrocopos canicapillus"],
}


@dataclass
class Work:
    artist: str
    work: str
    year: str
    asian: bool = False  # 画的是亚洲（东亚、南亚）的鸟，优先采用


# Fugleramme manifest 的 source 键 -> 画家/书名/年份（据其 ATTRIBUTION.md）
SOURCES: dict[str, Work] = {
    "siebold": Work("Philipp Franz von Siebold, Coenraad Jacob Temminck, Hermann Schlegel (eds.)",
                    "Fauna Japonica, Aves", "1844–1850", True),
    "arnoul": Work("Arnoul", "Les oiseaux de la Chine (Armand David & Émile Oustalet)", "1877", True),
    "knip": Work("Pauline Knip", "Les Pigeons (with C. J. Temminck)", "1808–1811"),
    "npm": Work("Yu Sheng, Zhang Weibang", "Niaopu (Manual of Birds), Qing court album", "1750–1761", True),
    "gwillim": Work("Elizabeth Gwillim", "Bird watercolours painted in Madras", "c. 1800", True),
    "jerdon": Work("T. C. Jerdon", "Illustrations of Indian Ornithology", "1843–1847", True),
    "legge": Work("J. G. Keulemans", "A History of the Birds of Ceylon (W. Vincent Legge)", "1878–1880", True),
    "prevost": Work("Florent Prévost", "Oiseaux, voyage de La Favorite (Eydoux & Gervais)", "1839", True),
    "levaillant": Work("Jacques Barraband et al.", "Histoire naturelle des oiseaux d'Afrique (François Levaillant)",
                       "1796–1808"),
    "werner": Work("Jean-Charles Werner", "Atlas des oiseaux d'Europe", "1840s"),
    "vonwright": Work("Magnus, Wilhelm & Ferdinand von Wright", "Svenska Fåglar", "1828–1838"),
    "dresser": Work("J. G. Keulemans et al.", "A History of the Birds of Europe (H. E. Dresser)", "1871–1881"),
    "edwards": Work("George Edwards", "A Natural History of Uncommon Birds", "1743–1751"),
}


# 逐个核实过的原图页面（页面标题里写明了出处）
VERIFIED_URL_WORKS = {
    # KU Libraries 页面标题 "Vinous-throated Parrotbill plate 72"，所属合集为 Birds of Asia
    "https://digital.lib.ku.edu/ku-gould/16781": Work("John Gould, H. C. Richter, William Hart",
                                                     "The Birds of Asia", "1850–1883", True),
    # Commons 分类 "The Birds of Europe (Gould) Volume 2"，描述为 Gould「Dalmatian Regulus」图版的裁切
    "https://commons.wikimedia.org/wiki/File:Dalmatian_regulus_gould.jpg": Work("John Gould", "The Birds of Europe",
                                                                                "1832–1837"),
}


def _work_for(source: str, url: str) -> Work | None:
    """按 manifest 的 source 键与原图 URL 确定画家与书名；确定不了返回 None。"""
    if url in VERIFIED_URL_WORKS:
        return VERIFIED_URL_WORKS[url]
    u = url.lower()
    if source == "gould":
        if "birdsasia" in u or "birds_of_asia" in u or "birds%20of%20asia" in u:
            return Work("John Gould, H. C. Richter, William Hart", "The Birds of Asia", "1850–1883", True)
        if "centurybirds" in u:
            return Work("Elizabeth Gould", "A Century of Birds from the Himalaya Mountains (John Gould)",
                        "1831–1832", True)
        if "gouldbirdseurope" in u or "birds_of_europe" in u:
            return Work("John Gould", "The Birds of Europe", "1832–1837")
        return None
    if source == "swainson":
        if "fasciculus" in u:
            return Work("William Swainson", "A Fasciculus of the Birds of China (G. R. Gray)", "1871", True)
        return None
    if source == "cassin":
        if "wellcome" in u or "perry" in u:
            return Work("John Cassin", "Narrative of the Expedition of an American Squadron to the China Seas "
                        "and Japan (Perry expedition), vol. 2", "1856", True)
        return None
    if source == "wolf":
        if "proceedingsofzoo002zool" in u:
            return Work("Joseph Wolf", "Proceedings of the Zoological Society of London", "1852")
        return None
    return SOURCES.get(source)


def _slug(name: str) -> str:
    return name.lower().replace(" ", "-")


_manifest: dict | None = None


def fugleramme_manifest() -> dict:
    global _manifest
    if _manifest is None:
        p = get_file(f"{RAW}/manifest.json", sub="fugleramme", name="manifest.json")
        get_file(f"{RAW}/ATTRIBUTION.md", sub="fugleramme", name="ATTRIBUTION.md")
        _manifest = json.loads(p.read_text(encoding="utf-8"))
    return _manifest


def fugleramme_candidates(sci: str) -> list[dict]:
    m = fugleramme_manifest()
    slugs = [_slug(n) for n in [sci, *PLATE_ALIASES.get(sci, [])]]
    out = []
    for key, meta in m.items():
        if not key.startswith("birds/"):
            continue
        stem = key[len("birds/"):].rsplit(".", 1)[0]
        base = re.sub(r"-\d+$", "", stem)
        if base not in slugs:
            continue
        work = _work_for(meta["source"], meta["url"])
        if work is None:
            continue
        out.append({"key": key, "stem": stem, "source": meta["source"], "url": meta["url"], "work": work,
                    "primary": stem == base and base == slugs[0]})
    # 亚洲图谱优先，其次主文件（不带 -2 后缀、且用现行学名命名）
    out.sort(key=lambda c: (not c["work"].asian, not c["primary"], c["stem"]))
    return out


# ---------- Wikimedia Commons 兜底 ----------
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
PD_ARTISTS = ("gould", "richter", "hart", "keulemans", "wolf", "swainson", "jerdon", "temminck", "smit")


def _norm(s: str) -> str:
    return re.sub(r"[^a-z]", "", s.lower())


def commons_candidate(sci: str) -> dict | None:
    """在 Commons 上找 19 世纪公有领域图版：文件名或标题里要有本种（或旧）学名，
    许可为 Public domain，作者为已知 19 世纪鸟类画家，年份早于 1900。"""
    names = [sci, *PLATE_ALIASES.get(sci, [])]
    for name in names:
        d = get_json(COMMONS_API, {"action": "query", "list": "search", "srnamespace": 6,
                                   "srsearch": f'"{name}" Gould', "srlimit": 20, "format": "json"},
                     sub="commons")
        for hit in d.get("query", {}).get("search", []):
            title = hit["title"]
            if _norm(name) not in _norm(title):
                continue
            info = get_json(COMMONS_API, {"action": "query", "titles": title, "prop": "imageinfo",
                                          "iiprop": "url|extmetadata|size", "iiurlwidth": MAX_WIDTH,
                                          "format": "json"}, sub="commons")
            page = next(iter(info["query"]["pages"].values()))
            ii = (page.get("imageinfo") or [None])[0]
            if not ii:
                continue
            md = {k: re.sub("<[^>]+>", "", str(v.get("value", ""))) for k, v in ii.get("extmetadata", {}).items()}
            lic = md.get("LicenseShortName", "").lower()
            artist = md.get("Artist", "")
            date = md.get("DateTimeOriginal", "")
            years = [int(y) for y in re.findall(r"1[5-9]\d\d", date)]
            if "public domain" not in lic and lic not in ("pd", "cc0"):
                continue
            if not any(a in artist.lower() for a in PD_ARTISTS):
                continue
            if not years or max(years) >= 1900:
                continue
            cats = get_json(COMMONS_API, {"action": "query", "titles": title, "prop": "categories",
                                          "cllimit": 50, "format": "json"}, sub="commons")
            cat_titles = [c["title"] for p in cats["query"]["pages"].values() for c in p.get("categories", [])]
            if any("Birds of Asia" in c for c in cat_titles):
                work = "The Birds of Asia"
            else:
                work = md.get("ObjectName", "").strip()[:160] or title
            year = f"{min(years)}–{max(years)}" if min(years) != max(years) else str(years[0])
            return {"title": title, "thumb": ii.get("thumburl") or ii["url"],
                    "sourceUrl": ii.get("descriptionurl"), "artist": html.unescape(artist).strip()[:120],
                    "work": work, "year": year, "license": "public-domain"}
    return None


def _save_webp(src_bytes: bytes, out_path, transparent: bool) -> None:
    im = Image.open(io.BytesIO(src_bytes))
    im = im.convert("RGBA" if transparent or im.mode in ("RGBA", "LA", "P") else "RGB")
    if im.width > MAX_WIDTH:
        h = round(im.height * MAX_WIDTH / im.width)
        im = im.resize((MAX_WIDTH, h), Image.LANCZOS)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_path, "WEBP", quality=80, method=6)


def build_plate(species_id: str, sci: str, media_dir) -> dict | None:
    """给一个物种生成插图文件并返回 Plate 字典（契约字段），没有合格插图返回 None。"""
    out = media_dir / "plates" / f"{species_id}.webp"
    cands = fugleramme_candidates(sci)
    if cands:
        c = cands[0]
        src = get_file(f"{RAW}/{c['key']}", sub="fugleramme/birds", name=c["key"].split("/", 1)[1])
        if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
            _save_webp(src.read_bytes(), out, transparent=True)
        w = c["work"]
        return {"file": f"/media/plates/{species_id}.webp", "artist": w.artist, "work": w.work,
                "year": w.year, "license": "cc-by-sa-4.0", "sourceUrl": c["url"], "via": "Fugleramme",
                "_viaFile": f"https://github.com/{FUGLERAMME_REPO}/blob/{FUGLERAMME_REF}/assets/artwork/classic/{c['key']}"}
    from . import plates_extra
    extra = plates_extra.build(species_id, sci, media_dir)
    if extra:
        return extra
    cc = commons_candidate(sci)
    if cc:
        src = get_file(cc["thumb"], sub="commons/files")
        if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
            _save_webp(src.read_bytes(), out, transparent=False)
        return {"file": f"/media/plates/{species_id}.webp", "artist": cc["artist"], "work": cc["work"],
                "year": cc["year"], "license": "public-domain", "sourceUrl": cc["sourceUrl"],
                "via": "Wikimedia Commons"}
    if out.exists():
        out.unlink()
    return None


def cache_dir():
    return CACHE_DIR

"""从 iNaturalist 下载中国境内、研究级、开放许可的鸟鸣录音，用于测 BirdNET 准确率。
用法: python fetch_inat_sounds.py species.tsv data/ [每种条数]
"""
import csv, json, sys, time, urllib.parse, urllib.request
from pathlib import Path

UA = {"User-Agent": "bird-world-eval/0.1"}
OK_LIC = {"cc0", "cc-by", "cc-by-sa", "cc-by-nc", "cc-by-nc-sa"}

def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()

def main(tsv, out, per=5):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    manifest = []
    for row in csv.DictReader(open(tsv), delimiter="\t"):
        sci = row["scientific"]
        q = urllib.parse.urlencode({"taxon_name": sci, "place_id": 6903, "sounds": "true",
                                    "quality_grade": "research", "per_page": 30, "order_by": "votes"})
        obs = json.loads(get(f"https://api.inaturalist.org/v1/observations?{q}"))["results"]
        n = 0
        for o in obs:
            if o["taxon"]["name"] != sci:  # 只要精确到种
                continue
            for s in o.get("sounds", []):
                if (s.get("license_code") or "") not in OK_LIC or not s.get("file_url"):
                    continue
                url = s["file_url"]; ext = url.split("?")[0].rsplit(".", 1)[-1][:4]
                f = out / f"{sci.replace(' ', '_')}__{o['id']}.{ext}"
                if not f.exists():
                    f.write_bytes(get(url)); time.sleep(1)
                manifest.append({"file": f.name, "scientific": sci, "zh": row["zh"], "obs": o["id"],
                                 "license": s["license_code"], "user": o["user"]["login"]})
                n += 1
                break
            if n >= per:
                break
        print(f"{row['zh']}\t{sci}\t{n}", flush=True)
        time.sleep(1)
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 5)

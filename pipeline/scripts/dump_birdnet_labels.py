"""把 BirdNET 2.4 与 3.0 的标签表导出成快照，供管线和测试离线使用。

需要装了 birdnet 包的 Python（仓库里 eval/.venv 就有）：
    cd pipeline && uv run python scripts/dump_birdnet_labels.py

产出 data/birdnet/labels_2.4.tsv、labels_3.0.tsv，列为：
    sci  en  zh  zh_cn  inat_id
2.4 的 zh 是繁体（且部分仍是英文），没有 zh_cn 和 inat_id；3.0 自带 zh / zh-CN 两列和 iNaturalist 编号。
"""
import csv
import glob
import os
import sys
from pathlib import Path

import birdnet

OUT = Path(__file__).resolve().parent.parent / "data" / "birdnet"


def find_cache_dir() -> Path:
    for base in [os.environ.get("BIRDNET_HOME"), "~/.local/share/birdnet"]:
        if base and Path(base).expanduser().is_dir():
            return Path(base).expanduser()
    sys.exit("找不到 BirdNET 模型缓存目录（可设 BIRDNET_HOME）")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    cache = find_cache_dir()

    # 2.4
    m24 = birdnet.load("acoustic", "2.4", "tf", library="litert")
    zh24 = {}
    zh_file = cache / "acoustic-models/v2.4/tf/labels/zh.txt"
    for line in zh_file.read_text(encoding="utf-8").splitlines():
        sci, _, name = line.partition("_")
        zh24[sci] = name
    with open(OUT / "labels_2.4.tsv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["sci", "en", "zh", "zh_cn", "inat_id"])
        for label in m24.species_list:
            sci, _, en = label.partition("_")
            w.writerow([sci, en, zh24.get(sci, ""), "", ""])

    # 3.0
    m30 = birdnet.load("acoustic", "3.0", "onnx")
    raw = {}
    raw_files = glob.glob(str(cache / "acoustic-models/v3.0/labels_raw-*.csv"))
    if raw_files:
        for row in csv.DictReader(open(raw_files[0], encoding="utf-8")):
            raw[row["scientific_name"]] = row
    with open(OUT / "labels_3.0.tsv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["sci", "en", "zh", "zh_cn", "inat_id", "taxon_group"])
        for label in m30.species_list:
            sci, _, en = label.partition("_")
            r = raw.get(sci, {})
            w.writerow([sci, en, r.get("common_name_zh", ""), r.get("common_name_zh-CN", ""),
                        r.get("inat_id", ""), r.get("taxon_group", "")])
    print(f"2.4: {len(m24.species_list)}  3.0: {len(m30.species_list)} -> {OUT}")


if __name__ == "__main__":
    main()

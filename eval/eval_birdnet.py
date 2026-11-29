"""测 BirdNET 在中国常见鸟录音上的准确率。
每条录音取「全段最高置信度的那个物种」作为模型答案，与 iNaturalist 社区鉴定（研究级）比对。
用法: python eval_birdnet.py 2.4|3.0 [lat lon]
"""
import glob, json, sys, collections
import birdnet

def main():
    ver = sys.argv[1]
    lat, lon = (float(sys.argv[2]), float(sys.argv[3])) if len(sys.argv) > 3 else (None, None)
    if ver == "2.4":
        m = birdnet.load("acoustic", "2.4", "tf", library="litert")
    elif ver == "3.0.1":  # BirdNET+ 3.0.1：BirdNET-Go 实际装的那个文件（station/.runtime，需先运行 station/scripts/install_models.py）
        d = "../station/.runtime/models/birdnet-plus-v3.0/"
        m = birdnet.load_custom("acoustic", "3.0", "onnx", d + "birdnet_plus_v3.0.1_fp32.onnx",
                                d + "birdnet_plus_v3.0.1_labels.txt")
    else:
        m = birdnet.load("acoustic", "3.0", "onnx")
    species_filter = None
    if lat is not None:
        g = birdnet.load("geo", "2.4", "tf", library="litert") if ver == "2.4" else birdnet.load("geo", "3.0", "onnx")
        gp = g.predict(lat, lon, min_confidence=0.03)
        print([a for a in dir(gp) if not a.startswith("_")][:30])
        species_filter = set(gp.to_dataframe()["species_name"])
        print("geo filter species:", len(species_filter))

    files = sorted(glob.glob("wav/*.wav"))
    res = m.predict(files, top_k=25, default_confidence_threshold=0.1, n_workers=8)
    df = res.to_dataframe()
    SYN = {"Streptopelia chinensis": "Spilopelia chinensis",  # BirdNET 用旧属名
           "Turdus merula": "Turdus mandarinus",               # 乌鸫已从欧亚乌鸫拆分
           "Sturnus sericeus": "Spodiopsar sericeus"}
    df["sci"] = df["species_name"].str.split("_").str[0]
    if species_filter is not None:  # 先识别、再按当地物种名单过滤（只比学名，两个模型的俗名格式不同）
        geo_sci = {x.split("_")[0] for x in species_filter}
        df = df[df["sci"].isin(geo_sci)]
    df["sci"] = df["sci"].replace(SYN)
    out = []
    for f in files:
        truth = f.split("/")[-1].split("__")[0].replace("_", " ")
        d = df[df["input"].str.endswith(f.split("/")[-1])]
        best = d.groupby("sci")["confidence"].max().sort_values(ascending=False)
        top1 = best.index[0] if len(best) else None
        tconf = float(best.get(truth, 0.0))
        others_hi = [s for s, c in best.items() if s != truth and c >= 0.5]
        out.append(dict(file=f, truth=truth, top1=top1, top1_conf=float(best.iloc[0]) if len(best) else 0,
                        truth_conf=tconf, others_ge50=others_hi))
    n = len(out)
    top1_ok = sum(o["top1"] == o["truth"] for o in out)
    hit50 = sum(o["truth_conf"] >= 0.5 for o in out)
    hit_any = sum(o["truth_conf"] > 0 for o in out)
    fp = sum(bool(o["others_ge50"]) for o in out)
    print(f"model={ver} geo={'on' if lat else 'off'} n={n}")
    print(f"top1 正确: {top1_ok}/{n} = {top1_ok/n:.0%}")
    print(f"目标鸟被检出(置信≥0.5): {hit50}/{n} = {hit50/n:.0%};  被检出(≥0.1): {hit_any}/{n} = {hit_any/n:.0%}")
    print(f"同时出现别的鸟且置信≥0.5 的录音: {fp}/{n} = {fp/n:.0%}  (含录音里真有别的鸟的情况，是误报上限)")
    per = collections.defaultdict(lambda: [0, 0])
    for o in out:
        per[o["truth"]][1] += 1; per[o["truth"]][0] += o["top1"] == o["truth"]
    print("各物种 top1:", {k: f"{a}/{b}" for k, (a, b) in per.items()})
    wrong = collections.Counter(o["top1"] for o in out if o["top1"] != o["truth"])
    print("错认成:", wrong.most_common(10))
    json.dump(out, open(f"result_{ver}_{'geo' if lat else 'nogeo'}.json", "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":  # 多进程推理会重新导入本文件，必须有这道门
    main()

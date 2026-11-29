"""通过 BirdNET-Go 的接口安装 Geomodel v3 和 BirdNET+ v3.0（全球版 fp32-3.0.1）。

两个模型都要求同意 BirdNET Acceptable Use Policy；脚本会先把条款全文打印出来，
输入 yes 才会代为同意并安装。装完把 config.yaml 的 models.enabled 改成 [birdnet_plus_v3.0] 再重启。
"""
import http.cookiejar
import json
import sys
import time
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765").rstrip("/") + "/api/v2"
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def get(p):
    return json.load(op.open(BASE + p, timeout=30))


def install(cid, variant=""):
    entry = next(e for e in get("/models/catalog")["catalog"] if e["id"] == cid)
    if entry.get("installed"):
        print(f"{cid} 已装"); return
    docs = [d for d in entry.get("documents", []) if d.get("requiresAgreement")]
    for d in docs:
        print(get(f"/models/documents/{d['sha256']}")["text"])
    if docs and input(f"同意以上 {cid} 的使用条款？输入 yes 继续：").strip() != "yes":
        sys.exit("未同意，退出")
    token = get("/app/config")["csrfToken"]
    body = json.dumps({"variantId": variant, "acceptedDocuments": [d["sha256"] for d in docs]}).encode()
    req = urllib.request.Request(BASE + f"/models/install/{cid}", data=body, method="POST",
                                 headers={"Content-Type": "application/json", "X-CSRF-Token": token})
    print(json.load(op.open(req, timeout=30)))
    while not any(m["catalogId"] == cid for m in get("/models/installed")):
        time.sleep(3)
    print(f"{cid} 安装完成")


install("birdnet-geomodel-v3")
install("birdnet-plus-v3.0", "fp32-3.0.1")

"""复核台本地网页服务（标准库 http.server，只听 127.0.0.1）。

GET  /login, POST /login   登录（口令换会话 cookie）；POST /logout 退出
除登录页外都要先登录：网页请求跳转到 /login，接口请求返回 401。
GET  /                    复核页面
GET  /api/queue?view=     队列（sample 今日抽检 / new 新物种待确认 / pending 待人工复核（近 3 天，按阵）/
                          nonbird 虫与蛙 / auto 将自动放行 / done 已复核 / all）
POST /api/reviews         {"detectionId": 1, "decision": "correct|wrong|unsure", "reviewer": "...", "simulated": false, "sampled": false}
GET  /api/stats           各物种实测正确率与计数
POST /api/poll            立即从 BirdNET-Go 拉一次
POST /api/export          立即导出 feed.json
GET  /audio/<id>          转发 BirdNET-Go 的录音片段（浏览器只需连复核台）
GET  /spectro/<id>        录音片段的声谱图 PNG（ffmpeg 生成，缓存在库旁的 spectro/）
"""
from __future__ import annotations

import json
import subprocess
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import birdnetgo, db, feed
from .auth import Auth
from . import calibrate, triage
from .rule import ReleaseRule

STATIC = Path(__file__).parent / "static"


class App:
    def __init__(self, con, rule: ReleaseRule, client: birdnetgo.Client, species, cfg, auth: Auth):
        self.con, self.rule, self.client, self.species, self.cfg = con, rule, client, species, cfg
        self.auth = auth
        self.lock = threading.Lock()

    BOUT_VIEWS = ("new", "pending", "nonbird")

    def queue(self, view: str) -> list[dict]:
        """sample 今日抽检 / new 新物种待确认 / pending 待人工复核（近几天）/ nonbird 虫与蛙 /
        auto 将自动放行 / done 已复核 / all 全部。new、pending、nonbird 按「阵」合并成一条。"""
        rows = db.all_rows(self.con)
        thr = calibrate.thresholds(rows, self.rule)
        cat = {r["id"]: triage.category(r, self.species) for r in rows}
        known = triage.confirmed_species(rows)

        def status(r):
            t = thr.get(r["species_id"])
            return "done" if r["decision"] else ("auto" if t is not None and r["confidence"] >= t else "pending")

        def entry(r):
            return {
                "id": r["id"], "speciesId": r["species_id"], "sci": r["sci"], "zh": r["zh"],
                "birdnetSci": r["birdnet_sci"], "time": r["time"], "confidence": r["confidence"],
                "status": status(r), "rule": calibrate.reason(r["species_id"], r["confidence"], thr, self.rule),
                "decision": r["decision"], "simulated": bool(r["simulated"]) if r["decision"] else False,
                "sample": view == "sample",
            }

        if view == "sample":
            return [entry(r) for r in calibrate.sample([r for r in rows if cat[r["id"]] == "bird"])]
        if view in self.BOUT_VIEWS:
            pick = []
            for r in rows:
                if status(r) != "pending":
                    continue
                c = cat[r["id"]]
                if view == "nonbird":
                    ok = c == "nonbird"
                elif view == "new":
                    ok = c == "bird" and r["species_id"] not in known and r["species_id"] not in self.rule.common
                else:
                    ok = c == "bird" and (r["species_id"] in known or r["species_id"] in self.rule.common) and triage.is_fresh(r)
                if ok:
                    pick.append(r)
            out = []
            for b in triage.bouts(pick):
                best = max(b, key=lambda r: r["confidence"])   # 一阵里把握最高的那条当代表来听
                e = entry(best)
                e.update(ids=[r["id"] for r in b], count=len(b), first=b[-1]["time"], last=b[0]["time"])
                out.append(e)
            return out
        return [entry(r) for r in rows if view == "all" or (status(r) == view and cat[r["id"]] != "excluded")]

    def review(self, body: dict) -> int:
        """标一条，或按阵一起标（detectionIds）。按阵标的只决定上不上墙，一律不算抽检。"""
        ids = body.get("detectionIds") or [body["detectionId"]]
        many = len(ids) > 1
        for i in ids:
            db.set_review(self.con, int(i), body["decision"], reviewer=body.get("reviewer") or "站长",
                          simulated=bool(body.get("simulated")), note=body.get("note"),
                          sampled=bool(body.get("sampled")) and not many)
        return len(ids)

    def stats(self) -> dict:
        rows = db.all_rows(self.con)
        thr = calibrate.thresholds(rows, self.rule)
        acc = feed.species_accuracy(rows, thr)
        zh = {r["species_id"]: r["zh"] for r in rows}
        for a in acc:
            n = a["confirmed"] + a["rejected"]
            a["zh"] = zh.get(a["speciesId"])
            a["accuracy"] = round(a["confirmed"] / n, 3) if n else None
        for a in acc:
            smp = calibrate._sampled(rows).get(a["speciesId"], [])
            a["sampled"] = len(smp)
        views = {v: len(self.queue(v)) for v in ("sample", "new", "pending", "nonbird", "auto", "done")}
        lowered = {s: t for s, t in thr.items() if s not in self.rule.common or t < self.rule.min_confidence}
        return {"counts": views, "total": len(rows), "speciesAccuracy": acc,
                "lastPoll": db.get_meta(self.con, "last_poll"), "minConfidence": self.rule.min_confidence,
                "calibrated": lowered}


def make_handler(app: App):
    class H(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # 安静一点
            pass

        def _json(self, obj, code=200):
            body = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _html(self, body: bytes, code=200, extra: dict | None = None):
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _redirect(self, to: str, cookie: str | None = None):
            self.send_response(303)
            self.send_header("Location", to)
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _login_page(self, error: str = "", code=200):
            body = (STATIC / "login.html").read_text(encoding="utf-8")
            if error:
                body = body.replace("<!--ERROR-->", f'<p class="err">{error}</p>')
            self._html(body.encode(), code)

        def _authed(self, api: bool) -> bool:
            if app.auth.check_request(self.headers):
                return True
            if api:
                self._json({"error": "未登录"}, 401)
            else:
                self._redirect("/login")
            return False

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/login":
                return self._login_page()
            if not self._authed(api=u.path.startswith(("/api/", "/audio/", "/spectro/"))):
                return
            if u.path in ("/", "/index.html"):
                self._html((STATIC / "index.html").read_bytes())
            elif u.path == "/api/queue":
                view = parse_qs(u.query).get("view", ["pending"])[0]
                with app.lock:
                    self._json(app.queue(view))
            elif u.path == "/api/stats":
                with app.lock:
                    self._json(app.stats())
            elif u.path.startswith("/audio/"):
                self._audio(u.path.rsplit("/", 1)[-1])
            elif u.path.startswith("/spectro/"):
                self._spectro(u.path.rsplit("/", 1)[-1])
            else:
                self._json({"error": "not found"}, 404)

        def _spectro(self, ident: str):
            """录音片段的声谱图（PNG），第一次生成后缓存。不用听、扫一眼就能排除空白和噪声。"""
            if not ident.isdigit():
                return self._json({"error": "bad id"}, 400)
            cache = app.cfg.path("db").parent / "spectro"
            cache.mkdir(exist_ok=True)
            png = cache / f"{int(ident)}.png"
            if not png.exists():
                try:
                    with urllib.request.urlopen(app.client.audio_url(int(ident)), timeout=30) as r:
                        audio = r.read()
                    out = subprocess.run(
                        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0", "-lavfi",
                         "showspectrumpic=s=900x160:legend=0:fscale=lin:stop=12000:color=intensity",
                         "-f", "image2pipe", "-vcodec", "png", "pipe:1"],
                        input=audio, capture_output=True, timeout=30, check=True).stdout
                    tmp = png.with_suffix(".tmp")
                    tmp.write_bytes(out)
                    tmp.replace(png)
                except (OSError, urllib.error.URLError, subprocess.SubprocessError) as e:
                    return self._json({"error": f"生成声谱图失败：{type(e).__name__}"}, 502)
            body = png.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "private, max-age=86400")
            self.end_headers()
            self.wfile.write(body)

        def _audio(self, ident: str):
            if not ident.isdigit():
                return self._json({"error": "bad id"}, 400)
            req = urllib.request.Request(app.client.audio_url(int(ident)))
            if self.headers.get("Range"):
                req.add_header("Range", self.headers["Range"])
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    self.send_response(r.status)
                    for h in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges"):
                        if r.headers.get(h):
                            self.send_header(h, r.headers[h])
                    self.end_headers()
                    while chunk := r.read(65536):
                        self.wfile.write(chunk)
            except urllib.error.HTTPError as e:
                self._json({"error": f"BirdNET-Go 返回 {e.code}（片段可能已按保留策略删除）"}, 502)
            except OSError as e:
                self._json({"error": f"连不上 BirdNET-Go：{e}"}, 502)

        def do_POST(self):
            u = urlparse(self.path)
            n = min(int(self.headers.get("Content-Length") or 0), 1 << 20)
            if u.path == "/login":
                form = parse_qs(self.rfile.read(n).decode("utf-8", "replace"))
                if app.auth.check_token((form.get("token") or [""])[0]):
                    return self._redirect("/", app.auth.set_cookie_header())
                time.sleep(1)  # 拖慢猜口令
                return self._login_page("口令不对", 401)
            if u.path == "/logout":
                return self._redirect("/login", Auth.clear_cookie_header())
            if not self._authed(api=True):
                return
            try:
                body = json.loads(self.rfile.read(n) or b"{}")
            except json.JSONDecodeError:
                return self._json({"error": "请求体不是 JSON"}, 400)
            try:
                if u.path == "/api/reviews":
                    with app.lock:
                        n = app.review(body)
                    return self._json({"ok": True, "count": n})
                if u.path == "/api/poll":
                    with app.lock:
                        return self._json(birdnetgo.ingest(app.con, app.client, app.species))
                if u.path == "/api/export":
                    with app.lock:
                        f = feed.build_feed(app.con, app.rule, app.cfg.station,
                                            app.cfg.raw.get("export", {}).get("max_detections", 500), app.species)
                        p = feed.write_feed(f, Path(body.get("path") or app.cfg.path("feed")))
                    return self._json({"ok": True, "path": str(p), "detections": len(f["detections"])})
            except KeyError as e:
                return self._json({"error": f"找不到或缺少：{e}"}, 404)
            except (ValueError, feed.FeedError) as e:
                return self._json({"error": str(e)}, 400)
            except OSError as e:
                return self._json({"error": str(e)}, 502)
            self._json({"error": "not found"}, 404)

    return H


def serve(app: App, host: str, port: int, poll_every: float = 0) -> None:
    if poll_every > 0:
        def loop():
            import time
            while True:
                try:
                    with app.lock:
                        birdnetgo.ingest(app.con, app.client, app.species)
                except OSError:
                    pass
                time.sleep(poll_every)
        threading.Thread(target=loop, daemon=True).start()
    httpd = ThreadingHTTPServer((host, port), make_handler(app))
    print(f"复核台：http://{host}:{port}/  （BirdNET-Go: {app.client.base}）", flush=True)
    httpd.serve_forever()

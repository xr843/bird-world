"""复核台本地网页服务（标准库 http.server，只听 127.0.0.1）。

GET  /login, POST /login   登录（口令换会话 cookie）；POST /logout 退出
除登录页外都要先登录：网页请求跳转到 /login，接口请求返回 401。
GET  /                    复核页面
GET  /api/queue?view=     队列（view=sample 今天的抽检 / pending 需人工 / auto 将自动放行 / done 已复核 / all）
POST /api/reviews         {"detectionId": 1, "decision": "correct|wrong|unsure", "reviewer": "...", "simulated": false, "sampled": false}
GET  /api/stats           各物种实测正确率与计数
POST /api/poll            立即从 BirdNET-Go 拉一次
POST /api/export          立即导出 feed.json
GET  /audio/<id>          转发 BirdNET-Go 的录音片段（浏览器只需连复核台）
"""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import birdnetgo, db, feed
from .auth import Auth
from . import calibrate
from .rule import ReleaseRule

STATIC = Path(__file__).parent / "static"


class App:
    def __init__(self, con, rule: ReleaseRule, client: birdnetgo.Client, species, cfg, auth: Auth):
        self.con, self.rule, self.client, self.species, self.cfg = con, rule, client, species, cfg
        self.auth = auth
        self.lock = threading.Lock()

    def queue(self, view: str) -> list[dict]:
        rows = db.all_rows(self.con)
        thr = calibrate.thresholds(rows, self.rule)
        if view == "sample":
            rows = calibrate.sample(rows)
        out = []
        for r in rows:
            t = thr.get(r["species_id"])
            auto = t is not None and r["confidence"] >= t
            status = "done" if r["decision"] else ("auto" if auto else "pending")
            if view not in ("all", "sample") and status != view:
                continue
            out.append({
                "id": r["id"], "speciesId": r["species_id"], "sci": r["sci"], "zh": r["zh"],
                "birdnetSci": r["birdnet_sci"], "time": r["time"], "confidence": r["confidence"],
                "status": status, "rule": calibrate.reason(r["species_id"], r["confidence"], thr, self.rule),
                "decision": r["decision"], "simulated": bool(r["simulated"]) if r["decision"] else False,
                "sample": view == "sample",
            })
        return out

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
        views = {v: len(self.queue(v)) for v in ("sample", "pending", "auto", "done")}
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
            if not self._authed(api=u.path.startswith(("/api/", "/audio/"))):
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
            else:
                self._json({"error": "not found"}, 404)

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
                        db.set_review(app.con, int(body["detectionId"]), body["decision"],
                                      reviewer=body.get("reviewer") or "站长",
                                      simulated=bool(body.get("simulated")), note=body.get("note"),
                                      sampled=bool(body.get("sampled")))
                    return self._json({"ok": True})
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

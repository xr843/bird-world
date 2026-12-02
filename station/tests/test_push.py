"""reviewdesk push：带口令、拒推演示与坐标、会重试、口令不进日志。用本机模拟服务器，不连真网站。"""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from conftest import STATION, add
from reviewdesk import cli, push
from reviewdesk.feed import build_feed

TOKEN = "test-token-" + "x" * 24
CFG = {"name": "测试站", "city": "示例市", "since": "2026-11-29", "model": "BirdNET+ v3.0.1"}


class Mock:
    """按脚本依次返回状态码，记下收到的请求。"""

    def __init__(self, codes, body=b""):
        self.codes, self.body, self.requests = list(codes), body, []
        mock = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                mock.requests.append({"headers": dict(self.headers), "body": self.rfile.read(n)})
                code = mock.codes.pop(0) if mock.codes else 204
                self.send_response(code)
                self.send_header("Content-Length", str(len(mock.body) if code != 204 else 0))
                self.end_headers()
                if code != 204:
                    self.wfile.write(mock.body)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/api/station/feed"

    def close(self):
        self.httpd.shutdown()


@pytest.fixture
def feed(con, rule):
    add(con, 1, "pycnonotus-sinensis", 0.95)
    add(con, 2, "anser-caerulescens", 0.7, "correct")
    return build_feed(con, rule, CFG)


def test_auth_header_and_body(feed):
    m = Mock([204])
    try:
        feed["detections"][0]["clip"] = "/station/clips/1.mp3"
        assert push.post(push.prepare(feed), m.url, TOKEN, sleep=lambda s: None) == 204
        r = m.requests[0]
        assert r["headers"]["Authorization"] == f"Bearer {TOKEN}"
        assert r["headers"]["Content-Type"].startswith("application/json")
        sent = json.loads(r["body"])
        assert sent["station"]["city"] == "示例市" and len(sent["detections"]) == 2
        assert all("clip" not in d for d in sent["detections"])      # 片段路径不外传
    finally:
        m.close()


def test_demo_refused_unless_allowed(con, rule):
    add(con, 1, "pycnonotus-sinensis", 0.95, "correct", simulated=True)
    f = build_feed(con, rule, {**CFG, "name": "测试演示站"})
    assert f["station"]["demo"] is True
    with pytest.raises(push.PushError, match="演示"):
        push.prepare(f)
    assert push.prepare(f, allow_demo=True)


@pytest.mark.parametrize("mutate", [
    lambda f: f["station"].__setitem__("lat", 12.34),
    lambda f: f["detections"][0].__setitem__("longitude", 56.78),
    lambda f: f["station"].__setitem__("city", "12.34, 56.78"),
    lambda f: f["station"].__setitem__("city", "示例市某某区"),
    lambda f: f["station"].__setitem__("name", "窗外 12.3456,56.7890"),
])
def test_coordinates_refused(feed, mutate):
    mutate(feed)
    with pytest.raises(push.PushError):
        push.prepare(feed)


def test_retries_then_success(feed):
    m = Mock([503, 502, 204])
    waits = []
    try:
        assert push.post(push.prepare(feed), m.url, TOKEN, sleep=waits.append, log=lambda s: None) == 204
        assert len(m.requests) == 3 and waits == [2.0, 4.0]
    finally:
        m.close()


def test_gives_up_after_three_retries(feed):
    m = Mock([503] * 10)
    try:
        with pytest.raises(push.PushError, match="重试 3 次"):
            push.post(push.prepare(feed), m.url, TOKEN, sleep=lambda s: None, log=lambda s: None)
        assert len(m.requests) == 4
    finally:
        m.close()


def test_401_not_retried(feed):
    m = Mock([401])
    try:
        with pytest.raises(push.PushError, match="口令不对"):
            push.post(push.prepare(feed), m.url, TOKEN, sleep=lambda s: None)
        assert len(m.requests) == 1
    finally:
        m.close()


def test_plain_http_refused(feed):
    with pytest.raises(push.PushError, match="https"):
        push.post(push.prepare(feed), "http://example.com/api", TOKEN)


def test_token_file_permissions(tmp_path):
    p = tmp_path / "t"
    p.write_text(TOKEN + "\n")
    os.chmod(p, 0o644)
    with pytest.raises(push.PushError, match="chmod"):
        push.read_token(p)
    os.chmod(p, 0o640)
    assert push.read_token(p) == TOKEN


def write_cfg(tmp_path, endpoint, token_file, name="测试站"):
    cfg = tmp_path / "station.toml"
    cfg.write_text(f'''
[station]
name = "{name}"
city = "示例市"
since = "2026-11-29"
model = "test"
[birdnetgo]
base_url = "http://127.0.0.1:9"
[paths]
db = "rd.db"
release_rule = "{STATION / 'config' / 'release.toml'}"
feed = "out/feed.json"
push_state = "push-state.json"
[push]
endpoint = "{endpoint}"
token_file = "{token_file}"
''', encoding="utf-8")
    return cfg


def test_cli_push_success_failure_and_no_token_leak(tmp_path, capsys):
    tok = tmp_path / "feed-token"
    tok.write_text(TOKEN + "\n")
    os.chmod(tok, 0o600)
    # 服务器在出错响应里回显口令：客户端必须把它隐去
    m = Mock([500, 500, 500, 500, 204], body=f"bad {TOKEN}".encode())
    try:
        cfg = write_cfg(tmp_path, m.url, tok)
        from reviewdesk import db
        con = db.connect(tmp_path / "rd.db")
        add(con, 1, "pycnonotus-sinensis", 0.95)
        con.close()
        orig = push.time.sleep
        push.time.sleep = lambda s: None
        try:
            assert cli.main(["-c", str(cfg), "push"]) == 1          # 4 次 500：失败，退出码非 0
            assert cli.main(["-c", str(cfg), "push"]) == 0          # 下一次 204：成功
        finally:
            push.time.sleep = orig
        out = capsys.readouterr()
        state = (tmp_path / "push-state.json").read_text(encoding="utf-8")
        for text in (out.out, out.err, state):
            assert TOKEN not in text
        assert "<口令已隐去>" in out.err
        s = json.loads(state)
        assert s["lastOk"] is True and s["lastSuccess"] and s["detections"] == 1
        assert (tmp_path / "out" / "feed.json").exists()
        assert all(r["headers"]["Authorization"] == f"Bearer {TOKEN}" for r in m.requests)
    finally:
        m.close()


def test_cli_push_refuses_demo(tmp_path, capsys):
    tok = tmp_path / "feed-token"
    tok.write_text(TOKEN)
    os.chmod(tok, 0o600)
    m = Mock([204])
    try:
        cfg = write_cfg(tmp_path, m.url, tok, name="测试演示站")
        from reviewdesk import db
        con = db.connect(tmp_path / "rd.db")
        add(con, 1, "pycnonotus-sinensis", 0.95, "correct", simulated=True)
        con.close()
        assert cli.main(["-c", str(cfg), "push"]) == 1
        assert m.requests == []                                     # 一个请求都没发
        assert json.loads((tmp_path / "push-state.json").read_text())["lastOk"] is False
    finally:
        m.close()


def test_cli_push_file_relay(tmp_path, feed, capsys):
    """中转：推一个从监测站取来的 feed.json。dry-run 不发送；带坐标的文件一个字节都不发出去。"""
    tok = tmp_path / "feed-token"
    tok.write_text(TOKEN)
    os.chmod(tok, 0o600)
    f = tmp_path / "feed.json"
    f.write_text(json.dumps(feed, ensure_ascii=False), encoding="utf-8")
    m = Mock([204])
    try:
        args = ["push-file", str(f), "--endpoint", m.url, "--token-file", str(tok), "--state", str(tmp_path / "st.json")]
        assert cli.main(args + ["--dry-run"]) == 0
        assert m.requests == []
        assert cli.main(args) == 0
        assert len(m.requests) == 1
        sent = json.loads(m.requests[0]["body"])
        assert len(sent["detections"]) == len(feed["detections"])
        assert json.loads((tmp_path / "st.json").read_text(encoding="utf-8"))["lastOk"] is True

        bad = json.loads(f.read_text(encoding="utf-8"))
        bad["station"]["lat"] = 26.1
        f.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
        assert cli.main(args) == 1
        assert len(m.requests) == 1                    # 没有发出第二次
        out = capsys.readouterr()
        assert "经纬度" in out.err and TOKEN not in out.out + out.err
    finally:
        m.close()

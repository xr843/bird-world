"""复核台口令：没登录的请求拿不到任何数据；口令不进网址。"""
import http.client
import os
import stat
import threading
import urllib.parse
from http.server import ThreadingHTTPServer

import pytest

from conftest import RULE_FILE, add
from reviewdesk import birdnetgo
from reviewdesk.auth import COOKIE, Auth, load_or_create_token
from reviewdesk.rule import ReleaseRule
from reviewdesk.server import App, make_handler
from reviewdesk.species import SpeciesIndex


@pytest.fixture
def server(con, tmp_path):
    add(con, 1, "pycnonotus-sinensis", 0.9)
    tok = load_or_create_token(tmp_path / "rd.token")
    app = App(con, ReleaseRule.load(RULE_FILE), birdnetgo.Client("http://127.0.0.1:9"), SpeciesIndex(), None, Auth(tok))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd.server_address[1], tok
    httpd.shutdown()


def req(port, method, path, body=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request(method, path, body=body, headers=headers or {})
    r = c.getresponse()
    data = r.read()
    return r.status, dict(r.getheaders()), data


@pytest.mark.parametrize("method,path", [("GET", "/api/queue"), ("GET", "/api/stats"), ("GET", "/audio/1"),
                                         ("POST", "/api/reviews"), ("POST", "/api/export"), ("POST", "/api/poll")])
def test_api_without_auth_is_401(server, method, path):
    port, _ = server
    body = b'{"detectionId": 1, "decision": "correct"}' if method == "POST" else None
    status, _, _ = req(port, method, path, body)
    assert status == 401


def test_page_without_auth_redirects_to_login(server):
    port, _ = server
    status, h, _ = req(port, "GET", "/")
    assert status == 303 and h["Location"] == "/login"
    status, _, body = req(port, "GET", "/login")
    assert status == 200 and "访问口令".encode() in body


def test_wrong_token_rejected(server):
    port, _ = server
    status, h, _ = req(port, "POST", "/login", "token=wrong-guess-0000000000",
                       {"Content-Type": "application/x-www-form-urlencoded"})
    assert status == 401 and "Set-Cookie" not in h


def test_login_sets_cookie_not_token(server):
    port, tok = server
    status, h, _ = req(port, "POST", "/login", urllib.parse.urlencode({"token": tok}),
                       {"Content-Type": "application/x-www-form-urlencoded"})
    assert status == 303 and h["Location"] == "/"          # 口令不出现在跳转网址里
    cookie = h["Set-Cookie"]
    assert cookie.startswith(COOKIE + "=") and "HttpOnly" in cookie and "SameSite=Strict" in cookie
    assert tok not in cookie                                # cookie 存的是 HMAC，不是口令
    session = cookie.split(";")[0]
    status, _, body = req(port, "GET", "/api/queue?view=all", headers={"Cookie": session})
    assert status == 200 and b"pycnonotus" in body
    status, _, _ = req(port, "GET", "/api/queue", headers={"Cookie": COOKIE + "=forged"})
    assert status == 401


def test_bearer_header_for_scripts(server):
    port, tok = server
    status, _, _ = req(port, "POST", "/api/reviews", b'{"detectionId": 1, "decision": "correct"}',
                       {"Authorization": "Bearer " + tok, "Content-Type": "application/json"})
    assert status == 200
    status, _, _ = req(port, "GET", "/api/stats", headers={"Authorization": "Bearer nope"})
    assert status == 401


def test_token_file_is_0600_and_stable(tmp_path):
    p = tmp_path / "sub" / "t"
    a = load_or_create_token(p)
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    assert load_or_create_token(p) == a and len(a) >= 24
    os.chmod(p, 0o644)
    load_or_create_token(p)
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600      # 被放宽的权限会被收紧

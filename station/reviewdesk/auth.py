"""复核台的访问口令。

- 口令（token）存在一个只有属主能读的文件里（权限 0600），安装时生成；文件不存在时首次启动自动生成。
- 浏览器：在 /login 输入口令，换得一个 HttpOnly + SameSite=Strict 的会话 cookie。cookie 里放的是口令的
  HMAC，不是口令本身；口令和 cookie 都不会出现在网址里。
- 脚本：在请求头里带 `Authorization: Bearer <口令>`。
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from pathlib import Path

COOKIE = "rd_session"
MAX_AGE = 30 * 24 * 3600


def load_or_create_token(path: Path) -> str:
    path = Path(path)
    if path.exists():
        mode = path.stat().st_mode & 0o777
        if mode & 0o077:
            os.chmod(path, 0o600)  # 别人可读的口令文件：收紧权限
        tok = path.read_text(encoding="utf-8").strip()
        if len(tok) < 16:
            raise ValueError(f"口令文件 {path} 内容太短（至少 16 个字符）")
        return tok
    path.parent.mkdir(parents=True, exist_ok=True)
    tok = secrets.token_urlsafe(24)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(tok + "\n")
    return tok


class Auth:
    def __init__(self, token: str):
        self.token = token
        self.session = hmac.new(token.encode(), b"reviewdesk-session-v1", hashlib.sha256).hexdigest()

    def check_token(self, candidate: str | None) -> bool:
        return bool(candidate) and hmac.compare_digest(candidate.strip().encode(), self.token.encode())

    def check_request(self, headers) -> bool:
        a = headers.get("Authorization") or ""
        if a.startswith("Bearer ") and self.check_token(a[7:]):
            return True
        for part in (headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == COOKIE and hmac.compare_digest(v.encode(), self.session.encode()):
                return True
        return False

    def set_cookie_header(self) -> str:
        return f"{COOKIE}={self.session}; Max-Age={MAX_AGE}; Path=/; HttpOnly; SameSite=Strict"

    @staticmethod
    def clear_cookie_header() -> str:
        return f"{COOKIE}=; Max-Age=0; Path=/; HttpOnly; SameSite=Strict"

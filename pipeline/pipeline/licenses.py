"""许可证过滤规则。

只收允许转载与改编（剪辑、转码）的 CC 许可：
- 收：cc0 / cc-by / cc-by-sa / cc-by-nc / cc-by-nc-sa
- 拒：任何 ND（禁止演绎，剪辑转码就算演绎）、保留所有权利（iNaturalist 里 license_code 为空）、未知代码
"""
from __future__ import annotations

ALLOWED_RECORDING_LICENSES = frozenset({"cc0", "cc-by", "cc-by-sa", "cc-by-nc", "cc-by-nc-sa"})


def normalize(code: str | None) -> str:
    return (code or "").strip().lower().replace("_", "-")


def recording_license_ok(code: str | None) -> bool:
    c = normalize(code)
    if not c or "nd" in c.split("-"):
        return False
    return c in ALLOWED_RECORDING_LICENSES


LICENSE_URLS = {
    "cc0": "https://creativecommons.org/publicdomain/zero/1.0/",
    "cc-by": "https://creativecommons.org/licenses/by/4.0/",
    "cc-by-sa": "https://creativecommons.org/licenses/by-sa/4.0/",
    "cc-by-nc": "https://creativecommons.org/licenses/by-nc/4.0/",
    "cc-by-nc-sa": "https://creativecommons.org/licenses/by-nc-sa/4.0/",
    "cc-by-sa-4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
    "public-domain": "https://creativecommons.org/publicdomain/mark/1.0/",
}

import sys
from pathlib import Path

import pytest

STATION = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(STATION))

from reviewdesk import db  # noqa: E402
from reviewdesk.rule import ReleaseRule  # noqa: E402

RULE_FILE = STATION / "config" / "release.toml"


@pytest.fixture
def rule():
    """用仓库里真实的规则文件，而不是测试自己捏一个——测的就是线上会用的那份。"""
    return ReleaseRule.load(RULE_FILE)


@pytest.fixture
def con():
    c = db.connect(":memory:")
    yield c
    c.close()


def add(con, id, species_id, conf, decision=None, sci=None, time="2026-11-29T20:09:00+08:00", simulated=False,
        sampled=False):
    db.upsert_detection(con, {
        "id": id, "birdnet_sci": sci or species_id.replace("-", " ").capitalize(), "species_id": species_id,
        "sci": sci or species_id.replace("-", " ").capitalize(), "zh": None, "time": time,
        "begin_time": None, "end_time": None, "confidence": conf, "clip_name": None, "model": "test"})
    con.commit()
    if decision:
        db.set_review(con, id, decision, simulated=simulated, sampled=sampled)

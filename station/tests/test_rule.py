"""自动放行规则：罕见种置信再高也不能自动上墙。"""
import pytest

from reviewdesk.rule import ReleaseRule

SNOW_GOOSE = "anser-caerulescens"   # 雪雁：参考站首页 96% 置信直接上墙的那条
BULBUL = "pycnonotus-sinensis"      # 白头鹎：华东城市最常见的鸟之一


def test_rare_species_at_099_is_never_auto_released(rule):
    assert not rule.auto_release(SNOW_GOOSE, 0.99)
    assert not rule.auto_release(SNOW_GOOSE, 0.96)
    assert not rule.auto_release(SNOW_GOOSE, 1.0)


def test_mimic_is_not_on_allowlist(rule):
    # 棕背伯劳会模仿别的鸟，实测 3.0 只认对 1/5，必须人工
    assert not rule.auto_release("lanius-schach", 0.99)


def test_common_species_needs_high_confidence(rule):
    assert rule.auto_release(BULBUL, 0.95)
    assert rule.auto_release(BULBUL, rule.min_confidence)          # 边界值放行
    assert not rule.auto_release(BULBUL, rule.min_confidence - 0.001)
    assert not rule.auto_release(BULBUL, 0.5)


def test_reason_is_chinese_and_specific(rule):
    assert "常见种名单" in rule.reason(SNOW_GOOSE, 0.99)
    assert "低于" in rule.reason(BULBUL, 0.6)
    assert "自动放行" in rule.reason(BULBUL, 0.99)


def test_rule_file_is_sane(rule):
    assert 0.5 <= rule.min_confidence <= 1.0
    assert BULBUL in rule.common
    assert SNOW_GOOSE not in rule.common


def test_bad_rule_files_are_rejected(tmp_path):
    p = tmp_path / "r.toml"
    p.write_text('min_confidence = 0.2\ncommon = ["pycnonotus-sinensis"]\n')
    with pytest.raises(ValueError):
        ReleaseRule.load(p)
    p.write_text('min_confidence = 0.9\ncommon = ["白头鹎"]\n')
    with pytest.raises(ValueError):
        ReleaseRule.load(p)

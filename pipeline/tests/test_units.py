"""不依赖网络和生成物的单元测试：许可过滤、学名映射、裁剪窗口。"""
import pytest

from pipeline import birdnet_labels, detect
from pipeline.licenses import recording_license_ok


@pytest.mark.parametrize("code", ["cc0", "cc-by", "cc-by-sa", "cc-by-nc", "cc-by-nc-sa", "CC-BY-NC", "cc_by"])
def test_license_filter_accepts_open(code):
    assert recording_license_ok(code)


@pytest.mark.parametrize("code", [None, "", "  ", "cc-by-nd", "cc-by-nc-nd", "CC-BY-NC-ND", "nd",
                                  "all-rights-reserved", "copyright", "gpl", "cc-by-nd-4.0"])
def test_license_filter_rejects_nd_and_null(code):
    assert not recording_license_ok(code)


def test_birdnet_synonyms_resolve():
    r = birdnet_labels.labels_for("Spilopelia chinensis", 1455918)
    assert "Streptopelia chinensis" in r["2.4"] and "Spilopelia chinensis" in r["3.0"]
    assert r["all"][0] == "Spilopelia chinensis"
    r = birdnet_labels.labels_for("Turdus mandarinus")
    assert "Turdus merula" in r["all"] and "Turdus mandarinus" in r["3.0"]


def test_parus_minor_maps_to_30_via_cinereus():
    r = birdnet_labels.labels_for("Parus minor", 339691)
    assert r["2.4"][0] == "Parus minor"
    assert "Parus cinereus" in r["3.0"]


def test_best_window_picks_target_segments():
    # 60 秒录音：目标鸟在 42-45 秒最强，别的鸟在 3-6 秒
    rows = [[3.0, 6.0, "Other bird", 0.95], [42.0, 45.0, "Target bird", 0.8], [45.0, 48.0, "Target bird", 0.4],
            [9.0, 12.0, "Target bird", 0.2]]
    start, dur, conf = detect.best_window(rows, {"Target bird"}, 60.0)
    assert dur == 20.0 and conf == 0.8
    assert start <= 42.0 and start + dur >= 48.0
    assert start % detect.SEG_S == 0  # 对齐 3 秒网格


def test_best_window_short_recording_kept_whole():
    assert detect.best_window([[0.0, 3.0, "T", 0.5]], {"T"}, 8.0) == (0.0, 8.0, 0.5)


def test_best_window_no_target_gives_zero():
    assert detect.best_window([[0.0, 3.0, "X", 0.9]], {"T"}, 30.0)[2] == 0.0

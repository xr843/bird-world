#!/usr/bin/env bash
# 给已装好的监测站加「第二意见」：Google Perch v2 把 BirdNET 认出的每段鸟类录音再听一遍，
# 两个独立模型都听出同一种鸟的记录自动上墙（review=agree），不再需要每天人工复核。
#
#   sudo station/deploy/install-second-opinion.sh --model-dir DIR [--wheels DIR] [--data DIR] [--user NAME]
#
#   --model-dir  含 Perch v2 区域模型的目录（huggingface.co/tphakala/Perch-v2-Models 的 regional/<区域>/ 下
#                perch-v2-<区域>-no-dft-fp32-b<N>.onnx 与 -labels-b<N>.txt），以及 rest_logit 文件：
#                一行数字，取自该仓库 models.json 里这个区域模型的 score_calibration.rest_logit
#   --wheels     onnxruntime 等 aarch64 安装包所在目录（站点连不上 PyPI 时用；不给就从 PyPI 装）
#   --data       数据目录，默认 /var/lib/bird-world
#   --user       运行服务的用户，默认 birder
#
# Perch v2：Google Research，Apache-2.0。区域模型对保留的物种与完整模型逐位相同，在树莓派 5 上单核每 5 秒录音约 0.4 秒。
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
APP="$(cd "$HERE/../.." && pwd)"
DATA=/var/lib/bird-world; SVC_USER=birder; MODEL_DIR=""; WHEELS=""
while [ $# -gt 0 ]; do
  case "$1" in
    --model-dir) MODEL_DIR="$2"; shift 2 ;;
    --wheels) WHEELS="$2"; shift 2 ;;
    --data) DATA="$2"; shift 2 ;;
    --user) SVC_USER="$2"; shift 2 ;;
    -h|--help) sed -n '2,16p' "$0"; exit 0 ;;
    *) echo "未知选项：$1" >&2; exit 2 ;;
  esac
done
die() { echo "错误：$*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || die "请用 sudo 运行"
[ -d "$MODEL_DIR" ] || die "需要 --model-dir"
ONNX="$(ls "$MODEL_DIR"/perch-v2-*-no-dft-fp32-b*.onnx 2>/dev/null | sort -V | tail -1)"
LABELS="${ONNX%.onnx}"; LABELS="${LABELS/-no-dft-fp32-/-labels-}.txt"
[ -f "$ONNX" ] && [ -f "$LABELS" ] || die "$MODEL_DIR 里找不到 perch-v2-*-no-dft-fp32-b*.onnx 与对应的 labels"
[ -s "$MODEL_DIR/rest_logit" ] || die "$MODEL_DIR/rest_logit 不存在（见 --help）"
REST="$(tr -d ' \n' < "$MODEL_DIR/rest_logit")"
[[ "$REST" =~ ^[0-9]+(\.[0-9]+)?$ ]] || die "rest_logit 格式不对：$REST"
CFG="$DATA/reviewdesk/station.toml"
[ -f "$CFG" ] || die "没找到复核台配置 $CFG（先跑 install.sh）"

echo "== 模型 -> $DATA/perch/model"
install -d -m 0755 "$DATA/perch/model"
install -m 0644 "$ONNX" "$LABELS" "$DATA/perch/model/"
echo "== 运行环境 $DATA/perch/venv（借用系统的 numpy）"
[ -x "$DATA/perch/venv/bin/python" ] || python3 -m venv --system-site-packages "$DATA/perch/venv"
if [ -n "$WHEELS" ]; then "$DATA/perch/venv/bin/pip" install -q --no-index --find-links "$WHEELS" onnxruntime
else "$DATA/perch/venv/bin/pip" install -q onnxruntime; fi
"$DATA/perch/venv/bin/python" -c "import onnxruntime" || die "onnxruntime 装不上"

echo "== 配置 [second_opinion]"
if ! grep -q '^\[second_opinion\]' "$CFG"; then
  cat >> "$CFG" <<CONF

[second_opinion]
# Perch v2 区域模型；rest_logit 把区域模型的分数校回完整模型的尺度（models.json 的 score_calibration）
model = "$DATA/perch/model/$(basename "$ONNX")"
labels = "$DATA/perch/model/$(basename "$LABELS")"
rest_logit = $REST
threads = 1
limit = 300
CONF
fi

echo "== 定时任务"
render() { sed -e "s|@USER@|$SVC_USER|g" -e "s|@DATA@|$DATA|g" -e "s|@APP@|$APP|g" "$1"; }
for u in bird-world-second-opinion.service bird-world-second-opinion.timer; do
  render "$HERE/systemd/$u.in" > "/etc/systemd/system/$u"
done
systemctl daemon-reload
systemctl enable --now bird-world-second-opinion.timer
echo "完成。查看进度：journalctl -u bird-world-second-opinion -n 20"

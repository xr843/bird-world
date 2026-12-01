#!/usr/bin/env bash
# 下载并校验 BirdNET-Go 发行包，生成本站配置。不需要 sudo。
# 用法：BW_LAT=<纬度> BW_LON=<经度> scripts/setup-birdnet-go.sh [版本号，默认 20261122] [linux-amd64|linux-arm64]
# 坐标只写进本机的 BirdNET-Go 配置（.runtime/，不进仓库），用于地理过滤。
set -euo pipefail
: "${BW_LAT:?请设置 BW_LAT（站点纬度）}" "${BW_LON:?请设置 BW_LON（站点经度）}"
VER="${1:-20261122}"
ARCH="${2:-linux-amd64}"
S="$(cd "$(dirname "$0")/.." && pwd)"
R="$S/.runtime"
mkdir -p "$R/dl" "$R/bin" "$R/config" "$R/models" "$R/data"
cd "$R/dl"
TGZ="birdnet-go-$ARCH-$VER.tar.gz"
BASE="https://github.com/tphakala/birdnet-go/releases/download/$VER"
[ -f "$TGZ" ] || curl -fL -o "$TGZ" "$BASE/$TGZ"
curl -fsSL -o checksums.txt "$BASE/checksums.txt"
sha256sum -c checksums.txt --ignore-missing
tar xzf "$TGZ" -C "$R/bin"
if [ ! -f "$R/config/config.yaml" ]; then
  # 先空跑一次让它生成默认配置（它会写到 ~/.config/birdnet-go/config.yaml），再挪进来
  LD_LIBRARY_PATH="$R/bin" "$R/bin/birdnet-go" --help >/dev/null 2>&1 || true
  mv ~/.config/birdnet-go/config.yaml "$R/config/config.yaml"
fi
python3 "$S/scripts/configure_birdnet_go.py" "$R/config/config.yaml" --runtime "$R" --lat "$BW_LAT" --lon "$BW_LON"
echo "完成。启动：$S/scripts/run-birdnet-go.sh；然后装 BirdNET+ v3.0：python3 $S/scripts/install_models.py"

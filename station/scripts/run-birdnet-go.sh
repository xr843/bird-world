#!/usr/bin/env bash
# 在本机（WSL / Linux x86_64）不装系统库地运行 BirdNET-Go：二进制、配置、模型、数据库都在 station/.runtime/。
# 注：它仍会在 ~/.config/birdnet-go 写会话和令牌（取家目录用的是 user.Current()，见其源码 internal/conf/utils.go:50），体积很小。
set -euo pipefail
R="$(cd "$(dirname "$0")/.." && pwd)/.runtime"
export LD_LIBRARY_PATH="$R/bin${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
mkdir -p "$R/data"
cd "$R/data"
echo $$ > "$R/bng.pid"
exec "$R/bin/birdnet-go" -c "$R/config/config.yaml" serve

#!/usr/bin/env bash
# 中转推送：监测站连不上网站时（如单位网络要网页认证），由同一局域网里一台能上网的电脑代推。
# 每次从监测站取最新的 feed.json，走与站上直推相同的检查（无坐标、城市只到市一级、非演示数据），再推到网站。
# 监测站还没有任何记录时不推，免得网站电台页从演示数据变成一个空页面。
#
# 需要的环境变量（写在本机，不进仓库）：
#   BW_STATION_SSH      监测站登录地址，如 user@192.168.x.x
#   BW_STATION_KEY      登录监测站用的 SSH 私钥
#   BW_FEED_TOKEN_FILE  网站推送口令文件（权限 600）
# 可选：BW_STATION_FEED（站上 feed.json 路径）、BW_RELAY_STATE（结果状态文件）
# 用法：relay-push.sh [--dry-run]     典型用法：crontab 里每 10 分钟跑一次
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
: "${BW_STATION_SSH:?请设置 BW_STATION_SSH}" "${BW_STATION_KEY:?请设置 BW_STATION_KEY}" "${BW_FEED_TOKEN_FILE:?请设置 BW_FEED_TOKEN_FILE}"
FEED_REMOTE="${BW_STATION_FEED:-/var/lib/bird-world/reviewdesk/public/feed.json}"
STATE="${BW_RELAY_STATE:-$HOME/.local/state/bird-world/relay-push-state.json}"
mkdir -p "$(dirname "$STATE")"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT

if ! err="$(ssh -i "$BW_STATION_KEY" -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=15 "$BW_STATION_SSH" \
     "sudo -n cat '$FEED_REMOTE'" 2>&1 > "$TMP/feed.json")"; then
  echo "$(date '+%F %T') 连不上监测站：$err"
  exit 1
fi

n="$(python3 -c 'import json,sys;print(len(json.load(open(sys.argv[1]))["detections"]))' "$TMP/feed.json")"
if [ "$n" = 0 ]; then
  echo "$(date '+%F %T') 监测站暂无记录，不推送"
  exit 0
fi
cd "$HERE/.."
rc=0; out="$(uv run --quiet python -m reviewdesk.cli push-file "$TMP/feed.json" --state "$STATE" "$@" 2>&1)" || rc=$?
echo "$(date '+%F %T') $out"
exit "$rc"

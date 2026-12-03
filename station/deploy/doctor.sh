#!/usr/bin/env bash
# bird-world 监测站自检：麦克风、硬盘、温度、服务、模型、最近识别、复核台口令。
#   sudo station/deploy/doctor.sh [--data /var/lib/bird-world]
# 每项输出「正常 / 注意 / 故障」，有故障时退出码为 1。
set -uo pipefail

DATA="${BW_DATA:-/var/lib/bird-world}"
BNG="http://127.0.0.1:8765"
RD_PORT=8766
while [ $# -gt 0 ]; do
  case "$1" in
    --data) DATA="$2"; shift 2 ;;
    *) echo "未知选项：$1" >&2; exit 2 ;;
  esac
done

FAIL=0
ok()   { printf '正常  %s\n' "$*"; }
warn() { printf '注意  %s\n' "$*"; }
bad()  { printf '故障  %s\n' "$*"; FAIL=1; }

# 麦克风
if command -v arecord >/dev/null; then
  if timeout 5 arecord -l 2>/dev/null | grep -qi usb; then ok "USB 录音设备：$(arecord -l | grep -m1 -i usb)"
  elif timeout 5 arecord -l 2>/dev/null | grep -q '^card'; then warn "有录音设备但不是 USB：$(arecord -l | grep -m1 '^card')"
  else bad "没有任何录音设备（arecord -l 为空）"; fi
else bad "没装 alsa-utils（arecord）"; fi

# 硬盘
if [ -d "$DATA" ]; then
  USE="$(df -P "$DATA" | awk 'NR==2 {gsub("%","",$5); print $5}')"
  DEV="$(df -P "$DATA" | awk 'NR==2 {print $1}')"
  if [ "$USE" -ge 90 ]; then bad "数据盘已用 ${USE}%"
  elif [ "$USE" -ge 80 ]; then warn "数据盘已用 ${USE}%（BirdNET-Go 在 80% 时开始删旧录音片段）"
  else ok "数据盘已用 ${USE}%（$DEV）"; fi
else bad "数据目录不存在：$DATA"; fi

# 温度与降频
if [ -r /sys/class/thermal/thermal_zone0/temp ]; then
  T=$(( $(cat /sys/class/thermal/thermal_zone0/temp) / 1000 ))
  if [ "$T" -ge 80 ]; then bad "CPU ${T}°C（≥80 会降频）"
  elif [ "$T" -ge 70 ]; then warn "CPU ${T}°C，检查散热器"
  else ok "CPU ${T}°C"; fi
else warn "读不到 CPU 温度"; fi
if command -v vcgencmd >/dev/null; then
  THR="$(vcgencmd get_throttled | cut -d= -f2)"
  if [ "$THR" = "0x0" ]; then ok "没有欠压或降频记录"; else warn "get_throttled=$THR（非 0 表示曾欠压或过热，检查电源与散热）"; fi
fi

# 服务
# 定时任务二选一：有网站推送口令时是 push，否则是只导出的 export
if systemctl is-enabled --quiet bird-world-push.timer 2>/dev/null; then TIMER=bird-world-push.timer; else TIMER=bird-world-export.timer; fi
for u in birdnet-go.service bird-world-reviewdesk.service "$TIMER"; do
  if systemctl is-active --quiet "$u"; then ok "$u 在运行"; else bad "$u 没在运行（journalctl -u $u -n 50）"; fi
done

# BirdNET-Go 接口、模型、最近识别
if curl -fs --max-time 5 "$BNG/api/v2/ping" >/dev/null; then
  ok "BirdNET-Go 接口可达"
  # 系统认得声卡 ≠ BirdNET-Go 在录：设备名写错时它照常运行，只是一路音源都没有（12-03 实机踩过）
  LV="$(timeout 6 curl -s -N "$BNG/api/v2/streams/audio-level" 2>/dev/null | grep -m1 '^data:' || true)"
  if printf '%s' "$LV" | grep -q '"levels":{"'; then ok "BirdNET-Go 正在接收声卡音频"
  else bad "BirdNET-Go 没有在录任何音源：检查 config.yaml 里 realtime.audio.sources 的 device（填 arecord -l 方括号里的声卡名）"; fi
  if curl -fs --max-time 5 "$BNG/api/v2/models/installed" | grep -q birdnet-plus-v3.0; then ok "已装 BirdNET+ v3.0"
  else warn "没装 BirdNET+ v3.0（还在用 2.4）：python3 station/scripts/install_models.py"; fi
  LAST="$(curl -fs --max-time 5 "$BNG/api/v2/detections?numResults=2&sortBy=date_desc" | python3 -c \
    'import json,sys; d=json.load(sys.stdin)["data"]; print(d[0]["timestamp"] if d else "")' 2>/dev/null)"
  if [ -z "$LAST" ]; then warn "还没有任何识别记录"
  else
    AGE=$(( $(date +%s) - $(date -d "$LAST" +%s) ))
    if [ "$AGE" -gt 86400 ]; then warn "最近一条识别是 $((AGE / 3600)) 小时前（$LAST）——麦克风是否在收音？"
    else ok "最近一条识别：$LAST"; fi
  fi
else bad "BirdNET-Go 接口不可达（$BNG）"; fi

# 复核台：在线且有口令保护
RD_HOST="$(sed -n 's/^host *= *"\(.*\)"/\1/p' "$DATA/reviewdesk/station.toml" 2>/dev/null | head -1)"
RD_HOST="${RD_HOST:-127.0.0.1}"
CODE="$(curl -s --max-time 5 -o /dev/null -w '%{http_code}' "http://$RD_HOST:$RD_PORT/api/stats")"
if [ "$CODE" = 401 ]; then ok "复核台在线，未登录请求被拒（http://$RD_HOST:$RD_PORT/）"
elif [ "$CODE" = 200 ]; then bad "复核台不要口令就能访问"
else bad "复核台不可达（http://$RD_HOST:$RD_PORT/，HTTP $CODE）"; fi
TOK="$DATA/reviewdesk/reviewdesk.token"
if [ -f "$TOK" ]; then
  M="$(stat -c %a "$TOK")"
  if [ "$M" = 600 ]; then ok "口令文件权限 600"; else bad "口令文件权限是 $M，应为 600：chmod 600 $TOK"; fi
else bad "没有口令文件 $TOK"; fi

# 公开数据
FEED="$DATA/reviewdesk/public/feed.json"
if [ -f "$FEED" ]; then
  AGE=$(( $(date +%s) - $(stat -c %Y "$FEED") ))
  if [ "$AGE" -gt 3600 ]; then warn "feed.json 已 $((AGE / 60)) 分钟没更新"; else ok "feed.json $((AGE / 60)) 分钟前更新"; fi
else warn "还没导出过 feed.json"; fi

# 推送到网站（只在启用了推送定时任务时检查）
STATE="${BW_PUSH_STATE:-$DATA/reviewdesk/push-state.json}"
FEED_TOKEN="${BW_FEED_TOKEN_DST:-/etc/bird-world/feed-token}"
if [ "$TIMER" = bird-world-push.timer ] || [ -n "${BW_CHECK_PUSH:-}" ]; then
  if [ -f "$FEED_TOKEN" ]; then
    M="$(stat -c '%a %U' "$FEED_TOKEN")"
    case "$M" in "640 root"|"600 root") ok "推送口令文件权限 $M" ;; *) bad "推送口令文件权限/属主是 $M，应为 640 root（chmod 640 $FEED_TOKEN）" ;; esac
  else bad "没有推送口令文件 $FEED_TOKEN"; fi
  if [ -f "$STATE" ]; then
    LAST="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("lastSuccess") or "")' "$STATE" 2>/dev/null)"
    MSG="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("message",""))' "$STATE" 2>/dev/null)"
    if [ -z "$LAST" ]; then bad "还没有成功推送过（最近一次：$MSG）"
    else
      AGE=$(( $(date +%s) - $(date -d "$LAST" +%s) ))
      if [ "$AGE" -gt 1800 ]; then bad "最近一次推送成功是 $((AGE / 60)) 分钟前（超过 30 分钟）；最近一次：$MSG"
      else ok "最近一次推送成功：$((AGE / 60)) 分钟前"; fi
    fi
  else bad "没有推送记录 $STATE（journalctl -u bird-world-push.service -n 50）"; fi
fi

exit "$FAIL"

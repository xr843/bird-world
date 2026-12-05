#!/usr/bin/env bash
# bird-world 监测站一键安装（树莓派 5 / Raspberry Pi OS 64 位）。
#
#   sudo station/deploy/install.sh --lat <纬度> --lon <经度> --city <城市名> [选项]
#
# 选项：
#   --lat/--lon      站点坐标（只写进本机 BirdNET-Go 配置，用于地理过滤；不会进公开数据）。也可用环境变量 BW_LAT/BW_LON
#   --city           公开显示的城市名（只到城市一级）。环境变量 BW_CITY
#   --name           公开站名，默认「bird-world 电台」
#   --data DIR       数据目录，默认 /var/lib/bird-world（在高耐用 microSD 卡上；BirdNET-Go 磁盘用到 80% 时自动删旧片段）。环境变量 BW_DATA
#   --user NAME      运行服务的用户，默认 birder（不存在则创建）
#   --mic DEVICE     ALSA 录音设备（arecord -L 里的名字），默认自动选第一个 USB 声卡
#   --bind ADDR      复核台监听地址，默认 127.0.0.1；手机经 Tailscale 访问时填 Tailscale IP
#   --version VER    BirdNET-Go 版本，默认 20261122
#   --no-models      不装 BirdNET+ v3.0（之后可再跑 install-models）
#   --bundle-dir DIR 事先下载好的 BirdNET-Go 安装包与 checksums.txt 所在目录（连不上 GitHub 时用）
#   --feed-token-file PATH  网站推送口令文件；给了就把它装到 /etc/bird-world/feed-token（root:用户组 0640），
#                    并启用每 10 分钟「导出 + 推送」的定时任务（取代只导出的定时任务）。口令内容不会显示
#   --feed-endpoint URL  推送地址，默认 https://bird-world.pages.dev/api/station/feed
#   --dry-run        只打印要执行的命令，不改系统
#   --render DIR     只把生成的 systemd 单元和配置渲染到 DIR（本地检查用，不需要 root）
#
# 模型使用条款：BirdNET+ v3.0 与 Geomodel 要求同意 BirdNET Acceptable Use Policy。
# 安装脚本会把条款全文显示给站长，必须由站长亲手输入 yes；没有终端（非交互）时跳过装模型，绝不代为同意。
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
STATION="$(cd "$HERE/.." && pwd)"
APP="$(cd "$STATION/.." && pwd)"          # bird-world 仓库根目录（复核台读其中的图鉴与标签表）

LAT="${BW_LAT:-}"; LON="${BW_LON:-}"; CITY="${BW_CITY:-}"; NAME="${BW_NAME:-bird-world 电台}"
DATA="${BW_DATA:-/var/lib/bird-world}"; SVC_USER="${BW_USER:-birder}"; MIC="${BW_MIC:-}"; BUNDLE="${BW_BUNDLE:-}"
BIND="${BW_BIND:-127.0.0.1}"; VER="${BW_VERSION:-20261122}"; BNG_PORT=8765
DRY=0; RENDER=""; MODELS=1
FEED_TOKEN_SRC="${BW_FEED_TOKEN_FILE:-}"; FEED_ENDPOINT="${BW_FEED_ENDPOINT:-https://bird-world.pages.dev/api/station/feed}"
FEED_TOKEN_DST=/etc/bird-world/feed-token

while [ $# -gt 0 ]; do
  case "$1" in
    --lat) LAT="$2"; shift 2 ;;
    --lon) LON="$2"; shift 2 ;;
    --city) CITY="$2"; shift 2 ;;
    --name) NAME="$2"; shift 2 ;;
    --data) DATA="$2"; shift 2 ;;
    --bundle-dir) BUNDLE="$2"; shift 2 ;;
    --user) SVC_USER="$2"; shift 2 ;;
    --mic) MIC="$2"; shift 2 ;;
    --bind) BIND="$2"; shift 2 ;;
    --version) VER="$2"; shift 2 ;;
    --no-models) MODELS=0; shift ;;
    --feed-token-file) FEED_TOKEN_SRC="$2"; shift 2 ;;
    --feed-endpoint) FEED_ENDPOINT="$2"; shift 2 ;;
    --dry-run) DRY=1; shift ;;
    --render) RENDER="$2"; shift 2 ;;
    -h|--help) sed -n '2,28p' "$0"; exit 0 ;;
    *) echo "未知选项：$1" >&2; exit 2 ;;
  esac
done

die() { echo "错误：$*" >&2; exit 1; }
say() { printf '\n== %s\n' "$*"; }
run() { if [ "$DRY" = 1 ]; then printf '[dry-run]'; printf ' %q' "$@"; echo; else "$@"; fi; }

# ---- 参数检查 ----
[ -n "$LAT" ] && [ -n "$LON" ] || die "需要 --lat 和 --lon（或环境变量 BW_LAT/BW_LON）"
[[ "$LAT" =~ ^-?[0-9]+(\.[0-9]+)?$ && "$LON" =~ ^-?[0-9]+(\.[0-9]+)?$ ]] || die "坐标格式不对：$LAT $LON"
[ -n "$CITY" ] || die "需要 --city（公开只显示城市名）"
if [[ "$CITY" =~ [0-9] || "$CITY" =~ (区|县|镇|乡|街道|路|号|弄|村|小区|公园)$ ]]; then
  die "--city 只能写到城市一级（如「某市」），不能含数字或更细的地名：$CITY"
fi
case "$BIND" in 0.0.0.0|::) die "--bind 不要用 $BIND（会暴露给整个局域网）；手机访问请填 Tailscale IP" ;; esac
case "$FEED_ENDPOINT" in https://*) ;; *) die "--feed-endpoint 必须是 https 地址" ;; esac
if [ -n "$FEED_TOKEN_SRC" ] && [ -z "$RENDER" ] && [ "$DRY" = 0 ]; then
  [ -s "$FEED_TOKEN_SRC" ] || die "推送口令文件不存在或为空：$FEED_TOKEN_SRC"
fi

render() {  # 模板 -> 文件：替换 @变量@
  sed -e "s|@USER@|$SVC_USER|g" -e "s|@DATA@|$DATA|g" -e "s|@APP@|$APP|g" \
      -e "s|@NAME@|$NAME|g" -e "s|@CITY@|$CITY|g" -e "s|@SINCE@|$(date +%F)|g" \
      -e "s|@BIND@|$BIND|g" -e "s|@BNG_PORT@|$BNG_PORT|g" -e "s|@FEED_ENDPOINT@|$FEED_ENDPOINT|g" "$1"
}

UNITS="birdnet-go.service bird-world-reviewdesk.service bird-world-export.service bird-world-export.timer bird-world-push.service bird-world-push.timer"
# 有推送口令：定时「导出 + 推送」；没有：只定时导出到本机
if [ -n "$FEED_TOKEN_SRC" ]; then TIMER=bird-world-push.timer; OTHER_TIMER=bird-world-export.timer
else TIMER=bird-world-export.timer; OTHER_TIMER=bird-world-push.timer; fi

if [ -n "$RENDER" ]; then
  mkdir -p "$RENDER/systemd"
  for u in $UNITS; do render "$HERE/systemd/$u.in" > "$RENDER/systemd/$u"; done
  render "$HERE/station.toml.in" > "$RENDER/station.toml"
  render "$HERE/logrotate.in" > "$RENDER/logrotate-bird-world"
  render "$HERE/journald.conf.in" > "$RENDER/journald-bird-world.conf"
  echo "已渲染到 $RENDER（定时任务：$TIMER）"
  exit 0
fi

# ---- 环境检查 ----
say "检查环境"
ARCH="$(uname -m)"
if [ "$ARCH" != "aarch64" ]; then
  [ "$DRY" = 1 ] || die "本脚本面向树莓派 5（aarch64），当前是 $ARCH"
  echo "（dry-run：当前架构 $ARCH，按 aarch64 继续演示）"
fi
[ "$DRY" = 1 ] || [ "$(id -u)" = 0 ] || die "请用 sudo 运行"
grep -qi "debian\|raspbian" /etc/os-release 2>/dev/null || echo "提醒：不是 Raspberry Pi OS / Debian，apt 步骤可能不适用"
case "$DATA" in /mnt/*|/media/*)
  if [ "$DRY" = 0 ] && ! mountpoint -q "$(dirname "$DATA")" 2>/dev/null; then
    echo "提醒：$(dirname "$DATA") 不是独立挂载点——确认外接硬盘已挂载，否则数据会写在 microSD 卡上"
  fi ;;
esac

say "安装依赖"
run apt-get update
run apt-get install -y ffmpeg python3 python3-yaml python3-numpy python3-pil curl alsa-utils logrotate

say "创建用户与目录（$SVC_USER, $DATA）"
if ! id "$SVC_USER" >/dev/null 2>&1; then run useradd --system --create-home --groups audio "$SVC_USER"; fi
run install -d -o "$SVC_USER" -g "$SVC_USER" -m 0750 \
  "$DATA" "$DATA/birdnet-go" "$DATA/birdnet-go/bin" "$DATA/birdnet-go/config" "$DATA/birdnet-go/models" \
  "$DATA/birdnet-go/data" "$DATA/reviewdesk" "$DATA/reviewdesk/public"

say "下载 BirdNET-Go $VER（linux-arm64）并核对 sha256"
TGZ="birdnet-go-linux-arm64-$VER.tar.gz"
BASE="https://github.com/tphakala/birdnet-go/releases/download/$VER"
DL="$DATA/birdnet-go/dl"
run install -d -o "$SVC_USER" -g "$SVC_USER" "$DL"
# 国内网络常连不上 GitHub：可以先在别的机器下好安装包和 checksums.txt，放进 $DL（或用 --bundle-dir 指定），
# 这里校验通过就直接用，不再下载
if [ -n "$BUNDLE" ] && [ "$DRY" = 0 ]; then
  cp "$BUNDLE/$TGZ" "$BUNDLE/checksums.txt" "$DL/" 2>/dev/null || die "--bundle-dir 里缺 $TGZ 或 checksums.txt"
fi
if [ "$DRY" = 0 ] && [ -f "$DL/$TGZ" ] && [ -f "$DL/checksums.txt" ] \
   && (cd "$DL" && grep " $TGZ\$" checksums.txt | sha256sum -c - >/dev/null 2>&1); then
  echo "已有校验通过的 $TGZ，跳过下载"
else
  run curl -fL -o "$DL/$TGZ" "$BASE/$TGZ"
  run curl -fsSL -o "$DL/checksums.txt" "$BASE/checksums.txt"
fi
if [ "$DRY" = 0 ]; then
  (cd "$DL" && grep " $TGZ\$" checksums.txt | sha256sum -c -) || die "sha256 校验失败，已停止"
fi
run tar xzf "$DL/$TGZ" -C "$DATA/birdnet-go/bin"
run chown -R "$SVC_USER:$SVC_USER" "$DATA/birdnet-go"

say "选择麦克风"
if [ -z "$MIC" ]; then
  # BirdNET-Go 按声卡的显示名（arecord -l 方括号里那段，如「USB Audio Device」）匹配设备，
  # 不认 ALSA 的 sysdefault:CARD=… 写法；用显示名还不受 USB 口和声卡编号变化影响
  if [ "$DRY" = 1 ]; then MIC="USB Audio Device"
  else
    CARD_LINE="$(arecord -l 2>/dev/null | grep -m1 -i usb || true)"
    MIC="$(printf '%s' "$CARD_LINE" | sed -n 's/^card [0-9]*: [^[]*\[\([^]]*\)\].*/\1/p')"
    [ -n "$CARD_LINE" ] || echo "提醒：没找到 USB 声卡（arecord -l）；插好麦克风后用 --mic 重跑"
  fi
fi
[ -n "$MIC" ] || die "找不到任何录音设备；插好 USB 麦克风后再试，或用 --mic 指定"
echo "录音设备：$MIC"

say "生成 BirdNET-Go 配置"
CFG="$DATA/birdnet-go/config/config.yaml"
SVC_HOME="$(getent passwd "$SVC_USER" | cut -d: -f6 || echo "/home/$SVC_USER")"
if [ "$DRY" = 1 ] || [ ! -f "$CFG" ]; then
  # 空跑一次让它写出默认配置（它写到服务用户的 ~/.config/birdnet-go/），再挪到数据目录
  # 必须在服务用户可写的目录里运行：BirdNET-Go 启动时会在当前目录建 logs/（在 sudo 调用者的目录里会因无权限而退出）
  ( { [ "$DRY" = 1 ] || cd "$DATA/birdnet-go"; } && run sudo -u "$SVC_USER" env LD_LIBRARY_PATH="$DATA/birdnet-go/bin" "$DATA/birdnet-go/bin/birdnet-go" --help )
  run mv "$SVC_HOME/.config/birdnet-go/config.yaml" "$CFG"
fi
run sudo -u "$SVC_USER" python3 "$STATION/scripts/configure_birdnet_go.py" "$CFG" \
  --runtime "$DATA/birdnet-go" --lat "$LAT" --lon "$LON" --port "$BNG_PORT" --udp "" \
  --audio-device "$MIC" --models birdnet --name "$NAME"

say "复核台配置与访问口令"
STCFG="$DATA/reviewdesk/station.toml"
if [ "$DRY" = 1 ]; then echo "[dry-run] 生成 $STCFG"; else
  render "$HERE/station.toml.in" > "$STCFG"; chown "$SVC_USER:$SVC_USER" "$STCFG"
fi
TOKEN="$DATA/reviewdesk/reviewdesk.token"
if [ "$DRY" = 1 ]; then echo "[dry-run] 生成口令 $TOKEN（0600）"
elif [ ! -f "$TOKEN" ]; then
  (umask 077; python3 -c 'import secrets; print(secrets.token_urlsafe(24))' > "$TOKEN")
  chown "$SVC_USER:$SVC_USER" "$TOKEN"; chmod 600 "$TOKEN"
fi

if [ -n "$FEED_TOKEN_SRC" ]; then
  say "安装网站推送口令（不显示内容）"
  run install -d -o root -g "$SVC_USER" -m 0750 /etc/bird-world
  run install -o root -g "$SVC_USER" -m 0640 "$FEED_TOKEN_SRC" "$FEED_TOKEN_DST"
  [ "$DRY" = 1 ] || echo "已装到 $FEED_TOKEN_DST（root:$SVC_USER 0640）。原文件 $FEED_TOKEN_SRC 用完可删除。"
fi

say "后备对时（单位网络需网页认证时 NTP 常被拦，树莓派又没有时钟电池）"
run install -m 0755 "$HERE/bw-http-timesync" /usr/local/sbin/bw-http-timesync
run install -m 0644 "$HERE/systemd/bw-http-timesync.service" "$HERE/systemd/bw-http-timesync.timer" /etc/systemd/system/
run mkdir -p /etc/systemd/timesyncd.conf.d
if [ "$DRY" = 0 ]; then
  printf "[Time]\nNTP=ntp.aliyun.com ntp.tencent.com cn.pool.ntp.org\nFallbackNTP=ntp1.aliyun.com time.edu.cn\n" > /etc/systemd/timesyncd.conf.d/cn.conf
fi
run systemctl daemon-reload
run systemctl enable --now bw-http-timesync.timer

say "Wi-Fi 掉线自愈 + 持久日志（企业无线网断开后会暂时拒绝重连；不留日志就查不到掉线原因）"
run install -m 0755 "$HERE/bw-wifi-watchdog" /usr/local/sbin/bw-wifi-watchdog
run install -m 0644 "$HERE/systemd/bw-wifi-watchdog.service" "$HERE/systemd/bw-wifi-watchdog.timer" /etc/systemd/system/
run mkdir -p /var/log/journal /etc/systemd/journald.conf.d
if [ "$DRY" = 0 ]; then
  printf "[Journal]\nStorage=persistent\nSystemMaxUse=100M\n" > /etc/systemd/journald.conf.d/bird-world.conf
  systemctl restart systemd-journald
  journalctl --flush   # 把内存里的日志转存到磁盘；不做这步，要等下次开机才真正开始持久保存（12-04 实机踩过）
  # 默认失败 4 次就不再自动重连；改成一直重连
  for c in $(nmcli -t -f UUID,TYPE con show | awk -F: '$2=="802-11-wireless"{print $1}'); do
    nmcli con modify "$c" connection.autoconnect-retries 0
  done
fi
run systemctl daemon-reload
run systemctl enable --now bw-wifi-watchdog.timer

say "安装 systemd 单元、日志轮转"
for u in $UNITS; do
  if [ "$DRY" = 1 ]; then echo "[dry-run] /etc/systemd/system/$u"; else render "$HERE/systemd/$u.in" > "/etc/systemd/system/$u"; fi
done
if [ "$DRY" = 0 ]; then
  render "$HERE/logrotate.in" > /etc/logrotate.d/bird-world
  install -d /etc/systemd/journald.conf.d
  render "$HERE/journald.conf.in" > /etc/systemd/journald.conf.d/bird-world.conf
fi
run systemctl daemon-reload
run systemctl restart systemd-journald
run systemctl disable --now "$OTHER_TIMER"
run systemctl enable --now birdnet-go.service bird-world-reviewdesk.service "$TIMER"

if [ "$MODELS" = 1 ]; then
  say "安装 BirdNET+ v3.0 与 Geomodel v3（约 370 MB）"
  if [ "$DRY" = 1 ]; then
    echo "[dry-run] 等 BirdNET-Go 起来后运行 install_models.py：显示条款全文，站长输入 yes 才安装"
  elif [ -t 0 ]; then
    for _ in $(seq 1 30); do curl -fs "http://127.0.0.1:$BNG_PORT/api/v2/ping" >/dev/null && break; sleep 2; done
    python3 "$STATION/scripts/install_models.py" "http://127.0.0.1:$BNG_PORT"
    sudo -u "$SVC_USER" python3 "$STATION/scripts/configure_birdnet_go.py" "$CFG" \
      --runtime "$DATA/birdnet-go" --lat "$LAT" --lon "$LON" --port "$BNG_PORT" --udp "" \
      --audio-device "$MIC" --models birdnet_plus_v3.0 --name "$NAME"
    systemctl restart birdnet-go.service
  else
    echo "没有终端，无法请站长确认模型使用条款——跳过。之后在终端里运行："
    echo "  python3 $STATION/scripts/install_models.py http://127.0.0.1:$BNG_PORT"
  fi
fi

say "完成"
cat <<EOF
BirdNET-Go：  http://127.0.0.1:$BNG_PORT/
复核台：      http://$BIND:8766/   访问口令：sudo cat $TOKEN
自检：        sudo $HERE/doctor.sh --data $DATA
从手机复核：  装好 Tailscale 后用 --bind \$(tailscale ip -4) 重跑本脚本，手机上也登录同一个 tailnet。
定时任务：    $TIMER$([ -n "$FEED_TOKEN_SRC" ] && echo "（推送到 $FEED_ENDPOINT；手动推一次：sudo -u $SVC_USER python3 -m reviewdesk.cli -c $STCFG push）")
EOF

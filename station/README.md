# 电台层（station/）

bird-world 的「24 小时鸟鸣电台」部分：窗外麦克风 → BirdNET-Go 识别 → **复核台**人工把关 → 导出 `public/station/feed.json` 给网站展示。

> 目前还没有硬件。本目录用一台电脑模拟监测站：把 `eval/` 里 88 条已知答案的 iNaturalist 录音按真实时间速度推给 BirdNET-Go，走完「识别 → 复核 → 上墙」全流程。演示数据只写在 `demo/`，不当作真实监测记录发布。

## 组成

| 部分 | 作用 |
|---|---|
| BirdNET-Go（上游，不改代码） | 收音、识别、存片段。用 **BirdNET+ v3.0** 模型 + Geomodel v3 地理过滤（上海），开人声过滤 |
| `sim/feed_udp.py` | 模拟麦克风：用 ffmpeg 把录音按实时速度经 UDP 推给 BirdNET-Go 的流输入（与真实站的 RTSP/麦克风走同一条实时识别路径） |
| `reviewdesk/`（复核台） | 每 60 秒从 BirdNET-Go 接口拉识别记录存进 SQLite；本地网页逐条听片段、标「对 / 错 / 不确定」；按复核结果算每个物种的本站实测正确率；导出 feed.json |
| `config/release.toml` | **自动放行规则**，全站唯一一处：置信度 ≥ 门槛 **且** 物种在本地常见种名单上，才可以不经人工上墙。罕见种置信再高也要人工确认 |
| `docs/birdnet-go-api.md` | 用到的 BirdNET-Go 接口、参数、实测的坑；`docs/samples/` 是真实响应 |

复核台用 Python 标准库写成，运行时零依赖：树莓派系统自带 Python，不用装 Node 或任何包，也不用构建前端。

### 上墙规则

| 情况 | 公开页 |
|---|---|
| 人工标「对」 | 上墙，`review: "confirmed"` |
| 没人复核，置信 ≥ 0.85 且是本地常见种 | 上墙，`review: "auto"` |
| 没人复核，罕见种（不在名单），哪怕置信 99% | **不上墙**，进复核队列 |
| 人工标「错」或「不确定」 | 不上墙 |

公开数据里位置只写城市名（导出时会拒绝区、街道、门牌、经纬度），不含音源地址。
库里只要有模拟复核记录，站名就必须含「演示」才能导出。

## 本地运行

需要：Linux x86_64（或 WSL）、ffmpeg、[uv](https://docs.astral.sh/uv/)、Python ≥ 3.11 带 PyYAML。不需要 sudo 和 Docker。

```bash
cd station
scripts/setup-birdnet-go.sh            # 下载 BirdNET-Go 20261122、核对 sha256、生成配置（都在 .runtime/，不进仓库）
scripts/run-birdnet-go.sh &            # BirdNET-Go 网页：http://127.0.0.1:8765
python3 scripts/install_models.py      # 装 Geomodel v3 + BirdNET+ v3.0（约 370 MB，需阅读并同意 BirdNET 使用条款）
#  装完把 .runtime/config/config.yaml 的 models.enabled 改为 [birdnet_plus_v3.0]，重启 BirdNET-Go

uv sync                                 # 只装测试用的 pytest
uv run pytest                           # 规则、契约、城市级位置、正确率
uv run python -m reviewdesk.cli serve   # 复核台：http://127.0.0.1:8766
```

复核台快捷键：`J`/`K` 上下条，空格播放，`1` 对、`2` 错、`3` 不确定，标完自动跳下一条。

### 端到端演示

```bash
python3 sim/feed_udp.py ../eval/wav     # 约 32 分钟，按实时速度推 88 条录音，时间表写到 var/schedule.json
uv run python demo/run_demo.py --pending 20 --spot 5
```

演示脚本通过复核台自己的接口拉数据、按录音文件名里的社区鉴定**模拟**人工复核（每条都标 `simulated=1`）、导出 `demo/feed.json` 并校验，摘要写到 `demo/summary.json`。

2026-11-29 的一次演示：88 条录音产生 100 条识别；30 条满足自动放行规则（事后按录音答案核对 30 条全对），70 条进复核队列（其中 18 条是名单外物种，如家八哥、黑领椋鸟、斑姬啄木鸟）；模拟复核 25 条后，公开数据上墙 41 条（人工确认 16、自动放行 25）。

推流注意：ffmpeg `-re` 在本机实测比实时慢约 10%（32 分钟音轨推了约 36 分钟），推流脚本会记录实际进度并据此校正时间表，否则越往后识别时间越对不上答案。

## 以后在树莓派 5 上

BirdNET-Go 发行包有 `linux-arm64` 版。它的模型目录里记着 BirdNET+ v3.0 在树莓派 5 上的实测：每次推理约 260 毫秒、内存约 460 MB（`internal/classifier/model_catalog.go`），实时识别够用。

```ini
# /etc/systemd/system/birdnet-go.service
[Unit]
Description=BirdNET-Go
After=network-online.target sound.target

[Service]
User=birder
ExecStart=/opt/bird-world/station/scripts/run-birdnet-go.sh
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```ini
# /etc/systemd/system/bird-world-reviewdesk.service
[Unit]
Description=bird-world 复核台
After=birdnet-go.service
Wants=birdnet-go.service

[Service]
User=birder
WorkingDirectory=/opt/bird-world/station
ExecStart=/usr/bin/python3 -m reviewdesk.cli serve --poll 60
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

```ini
# /etc/systemd/system/bird-world-export.service + .timer（每 10 分钟导出一次，再由同步脚本推到网站）
[Service]
Type=oneshot
User=birder
WorkingDirectory=/opt/bird-world/station
ExecStart=/usr/bin/python3 -m reviewdesk.cli export

[Timer]
OnBootSec=5min
OnUnitActiveSec=10min
```

换到真实硬件时要改的：`.runtime/config/config.yaml` 里去掉 UDP 流、在 `realtime.audio.sources` 填 USB 麦克风；`config/station.toml` 填真实站名和开站日期。复核台只监听 127.0.0.1，从手机复核要经 Tailscale 等内网通道访问，不要直接暴露到公网。

## 硬件清单（价格为 2026 年 11 月的估计价，未逐一核实）

| 物品 | 估计价（元） | 为什么 |
|---|---|---|
| 树莓派 5，4 GB（或 8 GB） | 450（8 GB 约 650） | BirdNET+ v3.0 推理约占 460 MB，4 GB 够用；想同时跑第二个模型（如 2.4 做交叉印证）或 Perch，选 8 GB |
| 官方主动散热器 | 40 | 24 小时满负荷推理，被动散热在夏天的密封盒里会降频 |
| 官方 27 W 电源 | 80 | 供电不足会让 USB 麦克风和硬盘掉线 |
| USB 固态硬盘 128–256 GB（或 NVMe 扩展板 + 固态） | 150–250 | 系统和录音片段长期频繁写入，microSD 卡容易写坏 |
| USB 麦克风（全向，低底噪；或 USB 声卡 + EM272 类驻极体咪头） | 150–350 | 识别准确率主要取决于收音质量；笔记本或摄像头自带的麦克风底噪太高 |
| 防风毛套（"死猫"） | 30 | 户外风噪是误报和漏报的主要来源 |
| 防水接线盒（IP65）+ 防水格兰头 | 60 | 主机放室内、只把麦克风伸出窗外最省事；整机放室外则需要防水盒，并注意散热 |
| 合计 | 约 960–1,260 | |

## 已知局限

- 演示录音是人凑近录的清晰鸟鸣，真实窗外录音会难得多，`demo/` 里的数字不代表真实站的表现。
- 模拟复核比真人死板：录音里真的混着别的鸟时，它也判「错」。
- BirdNET-Go 装的是 BirdNET+ **v3.0.1**（Hugging Face `tphakala/BirdNET-Plus-V3.0`），`eval/` 测的是 Zenodo 上的 3.0 原版文件，两者同属一个发布（DOI 10.5281/zenodo.24362980）但不是同一个文件，2026-11-29 已补测：3.0.1 第一答案正确率 83%，与 3.0 原版相同（见 eval/README.md）。

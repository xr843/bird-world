# 电台层（station/）

bird-world 的「24 小时鸟鸣电台」部分：窗外麦克风 → BirdNET-Go 识别 → **复核台**人工把关 → 定时推到网站（`reviewdesk push`），网站电台页展示。

> 目前还没有硬件。本目录用一台电脑模拟监测站：把 `eval/` 里 88 条已知答案的 iNaturalist 录音按真实时间速度推给 BirdNET-Go，走完「识别 → 复核 → 上墙」全流程。演示数据只写在 `demo/`，不当作真实监测记录发布。

## 组成

| 部分 | 作用 |
|---|---|
| BirdNET-Go（上游，不改代码） | 收音、识别、存片段。用 **BirdNET+ v3.0** 模型 + Geomodel v3 地理过滤（站点所在地），开人声过滤 |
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
BW_LAT=<纬度> BW_LON=<经度> scripts/setup-birdnet-go.sh   # 下载 BirdNET-Go 20261122、核对 sha256、生成配置（都在 .runtime/，不进仓库）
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

## 树莓派 5 上一键部署

BirdNET-Go 发行包有 `linux-arm64` 版。它的模型目录里记着 BirdNET+ v3.0 在树莓派 5 上的实测：每次推理约 260 毫秒、内存约 460 MB（`internal/classifier/model_catalog.go`），实时识别够用。

```bash
git clone https://github.com/xr843/bird-world.git /opt/bird-world
sudo /opt/bird-world/station/deploy/install.sh --lat <纬度> --lon <经度> --city <城市名>
sudo /opt/bird-world/station/deploy/doctor.sh   # 自检
```

`install.sh` 做的事：装 ffmpeg 等依赖；建服务用户 `birder`；下载 arm64 版 BirdNET-Go 并核对 sha256；
自动选第一个 USB 声卡（或 `--mic` 指定）；生成 BirdNET-Go 配置（坐标只用于本机地理过滤）和复核台配置（公开只写城市）；
生成复核台访问口令（权限 0600）；装 systemd 单元 `birdnet-go`、`bird-world-reviewdesk`、`bird-world-export.timer`（每 10 分钟导出）；
给 BirdNET-Go 日志配 logrotate、给 journald 封顶 200 MB。数据默认放在 `/var/lib/bird-world`（高耐用 microSD 卡上），可用 `--data` 改。

装模型时会把 BirdNET 使用条款全文显示出来，**必须由站长自己输入 yes**；没有终端时跳过，绝不代为同意。

`--dry-run` 只打印要执行的命令，`--render DIR` 只把单元和配置渲染到 DIR，二者都不改系统。

`doctor.sh` 逐项检查：USB 麦克风、数据盘占用及是否误放在 microSD 卡上、CPU 温度与欠压记录、三个服务是否在跑、
BirdNET-Go 是否可达且装了 v3.0、最近一条识别距今多久、复核台是否在线且拒绝未登录请求、口令文件权限、feed.json 是否按时更新。

## 用手机复核

复核台要先登录：首次启动时生成访问口令文件（权限 0600），在登录页输入口令后换得一个会话 cookie；口令和 cookie 都不会出现在网址里。
脚本调用接口时用 `Authorization: Bearer <口令>` 请求头。页面按手机宽度排版，对 / 错 / 不确定是大按钮（`docs/review-phone-390.png` 是 390 像素宽的实际截图）。

复核台默认只监听 127.0.0.1。要从手机访问：树莓派和手机都装 Tailscale 并登录同一个 tailnet，
把 `station.toml` 的 `[server].host` 改成树莓派的 Tailscale IP（`tailscale ip -4`，形如 100.x.y.z），重启 `bird-world-reviewdesk`，
手机打开 `http://100.x.y.z:8766/`。不要监听 `0.0.0.0`，也不要做公网端口转发。
Tailscale 本身对流量加密，所以 cookie 没有设 `Secure`（纯 http）；如果以后改走公网反向代理，必须换成 https 并加上 `Secure`。

## 把记录推到网站

`reviewdesk push` 先导出 feed.json（和 `export` 相同），再用 `POST <推送地址>` 发给网站，请求头带 `Authorization: Bearer <推送口令>`。

```bash
# 树莓派上：安装时把口令文件交给安装脚本，之后每 10 分钟自动「导出 + 推送」
sudo /opt/bird-world/station/deploy/install.sh --lat <纬度> --lon <经度> --city <城市名> \
     --feed-token-file <口令文件路径>
# 手动推一次
sudo -u birder python3 -m reviewdesk.cli -c <数据目录>/reviewdesk/station.toml push
```

- **口令只放在文件里**：安装后在 `/etc/bird-world/feed-token`（属主 root、组 birder、权限 0640）。不要写进配置、命令行参数或仓库。push 不会把口令写进日志；网站回显口令时也会被隐去。
- 推送地址默认是 `https://bird-world.pages.dev/api/station/feed`，可用 `--feed-endpoint` / `[push].endpoint` / 环境变量 `BW_FEED_ENDPOINT` 改，只接受 https。
- 推送前再检查一遍：演示数据（`station.demo = true`）不推，除非加 `--allow-demo`；有经纬度字段、经纬度样式的文字，或城市写得比市更细，一律不推；超过 512 KB 不推；录音片段路径不外传。
- 网络错误、超时、429/5xx 重试 3 次（间隔 2、4、8 秒）；口令错（401）或数据被拒（400）不重试。失败时退出码非 0。
- 每次结果记在 `<数据目录>/reviewdesk/push-state.json`。`doctor.sh` 会检查最近 30 分钟内是否推成功过，以及口令文件的权限。

## 不用每天人工复核：第二意见 + 自动体检

**第二意见**：Google Perch v2（Google Research，Apache-2.0）把 BirdNET 认出的每段鸟类录音独立再听一遍。
两个模型是不同团队、不同训练数据做的，都听出同一种鸟的记录自动上墙，网站标「双模型一致」（`review=agree`）：
本地常见鸟要 BirdNET 把握 ≥ 60% 且 Perch 给这种鸟的分数 ≥ 5%；名单外的鸟要 BirdNET ≥ 70% 且 Perch 的第一答案就是它。
人工标「错 / 不确定」的仍然一律不上墙。用 200 条本站录音实测的一致率见 `reviewdesk/second_opinion.py` 开头（`eval/cross_check_perch.py` 可复现）。
两个模型一致不等于一定对：它们可能在同一类声音上一起认错。

```bash
# 树莓派上：模型目录放 Perch v2 区域模型（huggingface.co/tphakala/Perch-v2-Models 的 regional/<区域>/）和 rest_logit 文件
sudo /opt/bird-world/station/deploy/install-second-opinion.sh --model-dir <目录> [--wheels <onnxruntime 安装包目录>]
```

之后每 5 分钟复听一批新记录（区域模型在树莓派 5 上单核约 2 秒一条，优先级低于实时识别）。

**自动体检**（`python -m reviewdesk.watch`，在中转电脑上用 cron 每 30 分钟跑）：经 SSH 取 `reviewdesk health` 的统计和系统状态，
检查白天是否长时间没有识别（麦克风掉了）、复听是否停了、是否有某种鸟被系统性认错（识别很多但 Perch 几乎不支持）、
服务 / 温度 / 降频 / 磁盘，以及网站是否停更。同一问题连续两次都在才提醒，恢复了再说一声；没问题就安静。
每周一另存一份周报。设置见 `reviewdesk/watch.py` 开头。

## 推荐硬件

| 物品 | 为什么 |
|---|---|
| 树莓派 5，4 GB | BirdNET+ 3.0 推理约占 460 MB；官方文档称 2 GB 够跑单个模型，4 GB 留出跑第二个模型交叉印证的余量 |
| 树莓派 5 官方外壳（自带风扇） | 放在窗边桌上，防灰防磕碰；温度过高时自检会报警，可换主动散热器 |
| 官方 27 W 电源（5.1 V 5 A） | 3 A 充电器会让树莓派 5 限制 USB 供电，麦克风可能不稳 |
| 高耐用 microSD 卡，64 GB 起 | 行车记录仪级别，适合全天写入；磁盘到 80% 时 BirdNET-Go 自动删旧片段 |
| USB 外置声卡（耳机、麦克风分开两个孔） | BirdNET-Go 官方文档推荐的做法之一：USB 声卡 + 3.5 mm 麦克风 |
| 全向领夹麦克风，3.5 mm、**无需电池**（如 BOYA BY-M1S） | 线长约 6 米，主机在室内也够得着窗外；不用电池，24 小时运行不会断电 |
| USB 读卡器 | 在电脑上把系统写进 microSD 卡 |
| 领夹麦防风毛套 | 按麦头直径选；户外风噪是误报和漏报的主要来源 |
| 防雨罩 | 自制即可：倒扣的小塑料盒或漏斗，开口朝下 |

未验证：领夹麦接 USB 声卡的供电与灵敏度。若声音太小，换 BirdNET-Go 文档点名的 USB 领夹麦 BOYA BY-LM40。

## 已知局限

- 演示录音是人凑近录的清晰鸟鸣，真实窗外录音会难得多，`demo/` 里的数字不代表真实站的表现。
- 模拟复核比真人死板：录音里真的混着别的鸟时，它也判「错」。
- BirdNET-Go 装的是 BirdNET+ **v3.0.1**（Hugging Face `tphakala/BirdNET-Plus-V3.0`），`eval/` 测的是 Zenodo 上的 3.0 原版文件，两者同属一个发布（DOI 10.5281/zenodo.24362980）但不是同一个文件，2026-11-29 已补测：3.0.1 第一答案正确率 83%，与 3.0 原版相同（见 eval/README.md）。
- 实时识别比离线评测低的原因与重测结果见 `docs/realtime-vs-offline.md`：主因是 BirdNET-Go 默认的人声过滤阈值（0.05）太敏感，已改为 0.1（取舍见该文）；`analysis/` 里是对照实验用的脚本。`demo/` 的演示数据是修正前跑的。

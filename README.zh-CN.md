# 鸟类世界 bird-world

[English](README.md) · **简体中文**

中国常见鸟中文图鉴，加上一座 24 小时窗外鸟鸣电台。AI 的识别**先经人工复核，再公开展示**。

**线上：https://bird-world.pages.dev**

![首页：78 种鸟的图鉴墙](docs/screenshots/home-desktop.jpg)

## 它解决什么问题

在窗外装一个麦克风，用 AI 一天 24 小时认鸟，这件事已经有成熟的开源方案（[BirdNET-Go](https://github.com/tphakala/birdnet-go) + [Birdsong](https://github.com/dopeytree/birdsong)）。bird-world 在这套方案之上，补中文用户最缺的几样东西：

- **能核对**：AI 的识别先进入复核队列，罕见鸟必须人工确认才上墙；公开页标出本站每种鸟的实测正确率，不让一声误报占据首页。
- **中文**：简体中文鸟名，并与中国观鸟年报名录、BirdNET 中文标签逐一比对（BirdNET 自带的中文名是繁体，且有一部分仍是英文），分歧见[比对报告](pipeline/reports/name_crosscheck.md)。
- **没有监测站也能用**：图鉴部分任何人都能看，包括 18–19 世纪古典插图、真实鸣声和一年中各月的观察记录。
- **插图不用 AI 画**：只用公有领域或 CC 许可的古典图谱（如 John Gould《亚洲鸟类》），找不到就写「暂无插图」。

## 网站里有什么

| | |
|---|---|
| 物种 | 78 种华东、华南常见鸟 |
| 插图 | 65 种有古典插图，逐张核对过图版上印的学名，完整署名 |
| 鸣声 | 221 段 iNaturalist 录音，**每段都经 BirdNET 3.0 核对确实是这只鸟** |
| 简介 | 每种 3–5 句，**每句都附读者能点开核对的出处** |
| 季节 | 中国境内研究级观察记录的月份分布 |
| 电台 | 复核台、自动放行规则，以及拒收坐标和录音的数据上传通道 |

![物种页：插图、带出处的简介、鸣声](docs/screenshots/species-desktop.jpg)

## AI 认中国鸟准不准

用 88 条中国境内、经社区鉴定的录音（19 种常见鸟）实测第一答案正确率（开启地理过滤）：

| 模型 | 正确率 |
|---|---|
| BirdNET 2.4（BirdNET-Go 默认） | 64% |
| BirdNET 3.0 | 82% |
| **BirdNET+ 3.0.1（电台实际使用）** | **83%** |

约三分之一的录音里会同时冒出另一种把握也在五成以上的鸟，所以人工复核是必需的。窗外的真实录音会比这些近距离录音更难认。方法、各物种明细和局限见 [eval/README.md](eval/README.md)。

## 电台怎么工作

```
窗外麦克风 → USB 声卡 → 树莓派 5（放在室内）
  → BirdNET-Go（BirdNET+ 3.0.1 + 地理过滤 + 人声过滤）
  → 复核台（把握高且本地常见 → 自动放行；其余 → 人工复核）
  → 复核过的记录上传到网站（不含录音，位置只到城市）
```

- 认鸟全程在树莓派本机完成，断网照常工作，网络恢复后补传。
- 录到人说话的片段直接丢弃；网站从不公开电台的录音。
- 电台已于 2026 年 12 月 3 日正式运行：电台页显示的是窗外麦克风真实听到的记录，每条要么经人工确认，要么符合上面的自动放行规则，并附各物种在本站的实测正确率。

![电台页](docs/screenshots/station-desktop.jpg)

## 目录

| 路径 | 内容 |
|---|---|
| `src/`、`functions/` | 网站（Vite + React + TypeScript）与 Cloudflare Pages Functions（电台数据上传与读取） |
| `pipeline/` | 数据管线：鸟名、插图、鸣声、季节、简介，见 [pipeline/README.md](pipeline/README.md) |
| `station/` | BirdNET-Go 配置、复核台、树莓派一键部署、推荐硬件，见 [station/README.md](station/README.md) |
| `eval/` | 准确率实测 |
| `docs/` | 设计说明与截图 |

## 本地运行

```bash
npm install
npm run dev      # http://localhost:5173
npm test
npm run build
```

数据管线（`pipeline/`）和复核台（`station/`）是用 [uv](https://github.com/astral-sh/uv) 管理的 Python 项目，见各自的 README。

## 致谢

- [BirdNET](https://birdnet.cornell.edu/)（康奈尔鸟类学实验室 K. Lisa Yang 保护生物声学中心与开姆尼茨工业大学）
- [BirdNET-Go](https://github.com/tphakala/birdnet-go)、[Birdsong](https://github.com/dopeytree/birdsong)、[Fugleramme](https://github.com/arnegiacomo/fugleramme)
- 「飞鸟电台 @ AI Hacker House」的实践给了本项目最初的启发
- 鸣声录音来自 [iNaturalist](https://www.inaturalist.org/) 的贡献者，简介取材自维基百科和 eBird，逐条署名见 [NOTICE-media.md](NOTICE-media.md) 或各物种页

简介由 AI 依据所列出处起草，未经鸟类学专家审核，欢迎在 issue 里指正。

## 许可

代码采用 MIT 许可。插图、录音等第三方素材各自沿用原许可，逐条注明。

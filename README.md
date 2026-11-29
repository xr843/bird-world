# 鸟类世界 bird-world

**简体中文**

中文鸟类图鉴 + 自建 24 小时鸟鸣电台。与 [昆虫世界 insect-world](https://github.com/xr843/insect-world) 是姊妹项目。

**线上：https://bird-world.pages.dev**

> 🚧 **第一版**。图鉴收录 60 种华东常见鸟（37 种有古典插图、170 段鸣声，每段都经 BirdNET 3.0 核对确为本种）。
> 电台页目前是**演示数据**：用公开录音模拟的监测站，复核也是模拟的；真实窗外监测站待硬件到位后接入。

| 目录 | 内容 |
|---|---|
| `src/` | 网站（Vite + React + TypeScript），`npm run dev` / `npm test` / `npm run build` |
| `pipeline/` | 数据管线：物种名表、插图、鸣声、月份统计，见 [pipeline/README.md](pipeline/README.md) |
| `station/` | 电台：本地 BirdNET-Go 与人工复核台、树莓派部署与硬件清单，见 [station/README.md](station/README.md) |
| `eval/` | 准确率实测 |

## 它解决什么问题

在窗外装一个麦克风，用 AI 一天 24 小时认鸟，这件事已经有成熟的开源方案
（[BirdNET-Go](https://github.com/tphakala/birdnet-go) + [Birdsong](https://github.com/dopeytree/birdsong)）。
bird-world 在这套方案之上，补中文用户最缺的几样东西：

- **能核对**：AI 的识别先进入人工复核队列，公开页只展示复核过的记录，并标出本站每种鸟的实测正确率。不让一声误报占据首页。
- **中文**：简体中文鸟名（目前取自 iNaturalist 简体中文名，并与中国观鸟年报名录、BirdNET 中文标签逐一比对，分歧见 [pipeline/reports/name_crosscheck.md](pipeline/reports/name_crosscheck.md)）。BirdNET 自带的中文名是繁体，且有一部分仍是英文。
- **没有监测站也能用**：图鉴部分任何人打开都能看，包括中国常见鸟的古典插图、真实鸣声和一年中几月最容易见到。
- **插图不用 AI 画**：只用 19 世纪公有领域图谱（如 John Gould《亚洲鸟类》），缺图就写「暂无插图」。

设计细节见 [docs/design.md](docs/design.md)。

## 第 0 步实测：AI 认中国常见鸟准不准

用 88 条中国境内、经社区鉴定的鸟鸣录音（19 种上海常见鸟），测 BirdNET 的第一答案正确率：

| 模型 | 开地理过滤 |
|---|---|
| BirdNET 2.4（BirdNET-Go 的默认模型） | 64% |
| **BirdNET 3.0** | **82%** |

结论：值得做，用 3.0；但约三分之一的录音里会同时冒出别的鸟，所以人工复核是必需的。
真实窗外录音会更难，要等硬件到位再测。方法、各物种明细和局限见 [eval/README.md](eval/README.md)。

## 致谢

- [BirdNET](https://birdnet.cornell.edu/)（康奈尔鸟类学实验室与开姆尼茨工业大学）
- [BirdNET-Go](https://github.com/tphakala/birdnet-go)、[Birdsong](https://github.com/dopeytree/birdsong)、[Fugleramme](https://github.com/arnegiacomo/fugleramme)
- 「飞鸟电台 @ AI Hacker House」的实践给了本项目最初的启发
- 鸣声录音来自 [iNaturalist](https://www.inaturalist.org/) 的贡献者，逐条署名

## 许可

代码采用 MIT 许可。插图、录音等第三方素材各自沿用原许可，逐条注明。

# 数据管线（pipeline）

本目录生成 bird-world 图鉴需要的全部数据和素材：物种表、插图、鸣声录音和频谱图、署名文件。
数据契约见 `../src/data/types.ts`，管线的产出必须符合它。

## 怎么跑

需要 [uv](https://docs.astral.sh/uv/) 和 ffmpeg（`/usr/bin/ffmpeg`、`/usr/bin/ffprobe`）。
birdnet 包（1.6.0）随 `uv sync` 安装，BirdNET 3.0 模型首次使用时由它下载到 `~/.local/share/birdnet/`。

```bash
cd pipeline
uv sync                               # 建虚拟环境、装依赖
uv run python -m pipeline.build       # 跑全流程（首次约 30–40 分钟，之后走缓存约 1–2 分钟）
uv run pytest                         # 测试
```

调试时可以只跑前几种：`uv run python -m pipeline.build --limit 3`。

产出：

| 文件 | 内容 |
|---|---|
| `../src/data/species.json` | 物种表 |
| `../public/media/plates/<id>.webp` | 插图，最宽 600 像素 |
| `../public/media/audio/<id>-N.mp3` | 鸣声，≤20 秒，单声道 64 kbps |
| `../public/media/spectro/<id>-N.webp` | 频谱图，600×120，0–10 kHz，旧纸张底色 |
| `../NOTICE-media.md` | 逐文件署名（插图画家/出处/许可，录音者/许可/原观察链接） |
| `reports/name_crosscheck.md` | 中文名多方核对，列出所有不一致 |

所有原始下载缓存在 `.cache/`（不进仓库）。重跑不会重复请求；删掉 `.cache/` 再跑，会按上游的最新数据重新生成。

BirdNET 标签表存了一份快照在 `data/birdnet/`，选种和测试读的是快照。
BirdNET 升级后重新导出：

```bash
uv run python scripts/dump_birdnet_labels.py
```

## 各步骤与数据来源

1. **选种**（`pipeline/select_species.py`）：取 iNaturalist 上海、江苏、浙江研究级鸟类观察数前 300 的物种，
   去掉 BirdNET 3.0 认不了的、雁鸭鹭鸥鹰隼这类「看得到、少听到」的类群（小䴙䴘、夜鹭例外）、
   全国开放许可录音不足 2 条的，按「华东观察数 × √(1 + 全国录音数)」排序，加上 `eval/species_shanghai20.tsv` 的 20 种必收，凑满 60 种。
   **华南补充**：在上面 60 种之外，再补 18 种华南城市常见、叫声常被录到的鸣禽，名单固定在 `data/extra_species.tsv`。
   需要重新选时，在本机设环境变量 `BW_EXTRA_LAT` / `BW_EXTRA_LNG`（可选 `BW_EXTRA_RADIUS`），按同样的规则过滤
   （白鹇另行排除：开放许可录音太少），按「当地观察数 × √(1 + 全国录音数)」取前 18 种并改写名单；坐标不进仓库。
   每次运行生成 `reports/species_selection.md`，「来源」一列标明哪些是华南补充的（数据契约里不加字段）。
2. **中文名**（`pipeline/names.py`）：见下一节。
3. **目、科**：iNaturalist 分类树的 zh-CN 名称。
4. **BirdNET 标签**（`pipeline/birdnet_labels.py`）：本名、手写的同义名表 `SYNONYMS`、以及 BirdNET 3.0 标签自带的 iNaturalist 编号，三路匹配，2.4 和 3.0 两版都查。
5. **季节与分布**：iNaturalist 研究级观察，地点为「中国」（place_id 6903）。月份用 `/observations/histogram`，省份逐省查 `/observations/species_counts`。
6. **插图**（`pipeline/plates.py`）：先找 [Fugleramme](https://github.com/arnegiacomo/fugleramme) 的 classic 切图（学名完全一致才用），
   再用人工核对过的补充清单 `data/plates_extra.yaml`（Commons 或 Internet Archive/BHL 的公有领域图版，逐条写明图版上印的学名、对应的现行种、出处和裁切框，由 `pipeline/plates_extra.py` 下载、核实许可、裁切），最后到 Wikimedia Commons 自动找 19 世纪、标为公有领域、作者是已知鸟类画家的图版。都没有就 `plate: null`。
7. **录音**（`pipeline/recordings.py`、`pipeline/detect.py`）：从 iNaturalist 中国境内研究级、开放许可的有声观察里找候选
   （沪苏浙优先，同一录音者只取一条），整段跑 BirdNET 3.0（onnx 后端），在 3 秒网格上挑出目标鸟（任一 `birdnetLabels`）
   置信度最高的 ≤20 秒窗口；最高置信度 < 0.3 的候选不要，继续试下一条（每种最多试 14 条）。
   剪好的 MP3 再单独跑一遍 BirdNET，这个分数写进 `modelConfidence`，复核仍 ≥ 0.3 的取前 3 条。
   一条合格的都没有时，保留分数最高的一条，低分照实写出。剪好后淡入淡出、响度归一化、画频谱图。地点只记到省。
   BirdNET 推理结果按文件内容缓存在 `.cache/birdnet3/`。

接口礼仪：所有请求带 User-Agent `bird-world-pipeline/0.1 (+https://github.com/xr843/bird-world)`，间隔 ≥1.05 秒。

## 中文名的来源（重要）

本站希望鸟名遵循郑光美《中国鸟类分类与分布名录（第四版）》。管线检索过，没有找到这本书可信的机器可读版本：
中国观鸟记录中心（birdreport.cn）采用第四版，但只能经加密接口获取，本项目不破解；检索到的 GitHub 整理版也都不是直接出自该书。

所以目前的做法是：

- **主来源**：iNaturalist 的 zh-CN 俗名，`zhSource` 如实写「iNaturalist zh-CN」。
- **例外**：iNaturalist 没有独立条目的种，名字写在 `data/name_overrides.json` 里并注明出处（目前只有大山雀 *Parus minor*，取自中国观鸟年报名录 v10.0）。
- **交叉核对**（只比对、不采用）：中国观鸟年报-中国鸟类名录 v10.0（社区转换的 CSV）、鸟有记 Chinese-bird-name-bridge（「郑四兼容」整理）、
  中国生物物种名录 2023 版、BirdNET 3.0 的 zh-CN 标签、BirdNET 2.4 的繁体标签。所有不一致写进 `reports/name_crosscheck.md`，由人决定是否改。

`zhSource` 里永远不会出现郑光美名录，除非名字真的取自该书（测试会检查）。

## 许可规则

- **录音**只收 `cc0`、`cc-by`、`cc-by-sa`、`cc-by-nc`、`cc-by-nc-sa`。带 ND（禁止演绎，剪辑转码即属演绎）的、
  「保留所有权利」（iNaturalist 里许可为空）的一律不收（`pipeline/licenses.py`，有测试）。
  多数录音是 NC（禁止商用），所以站点媒体只能用于非商业用途。
- **插图**：Fugleramme 的切图以 CC BY-SA 4.0 发布（原图为公有领域或 CC 许可），记 `cc-by-sa-4.0`、`via: Fugleramme`，
  `sourceUrl` 指向切图所依据的原始图版。分不清出自哪部书的切图不用。Commons 兜底只收标为公有领域、1900 年以前、作者是已知 19 世纪鸟类画家的图。
- **绝不使用 AI 生成的图。**
- 每个文件的署名由管线写进 `../NOTICE-media.md`。

## 测试

`uv run pytest` 检查：许可过滤拒收 ND 和空许可；`species.json` 每条都符合 `types.ts` 的字段（必填齐全、没有多余字段）；
引用的媒体文件都存在且没有孤儿文件；每张插图都有画家、出处、许可、原图链接且许可在允许范围内；补充插图清单格式正确；每条录音都有 `modelConfidence` 且 ≥90% 不低于 0.3；id 不重复；每种至少有一个标签在 BirdNET 3.0 里；评测表的 20 种都在；媒体总量 < 60 MB。

## 已知局限

- **中文名不是郑光美第四版**，见上。核对报告里的不一致需要人工裁定。
- **统计是观察记录的分布，不是鸟的分布**：记录多的省份往往只是观鸟的人多。iNaturalist 的「中国」不含港澳台（它们是单独的地点）。
- **大山雀 *Parus minor***：iNaturalist 把它并进 *Parus cinereus*，所以它的统计和录音来自合并类群，可能混有苍背山雀。
- **录音是否真是目标鸟，靠 BirdNET 3.0 判断**：0.3 的门槛不等于人工确认；BirdNET 的训练数据可能含有同一批 iNaturalist 录音，分数可能偏高。
  片段里仍可能同时有别的鸟叫。个别物种合格录音不足 3 条。
- **选种规则是经验规则**：排除了雁鸭鹭鸥鹰隼等类群，城市里偶尔也能听到它们。
- 部分 Fugleramme 切图来自 18 世纪作品或清宫《鸟谱》，不是严格意义的 19 世纪图谱，但都是公有领域或 CC 许可的手绘原作。
- 上游数据会变：删缓存重跑可能选出略有不同的物种或录音。

# 复核台用到的 BirdNET-Go 接口

版本：BirdNET-Go `20261122`（linux-amd64 发行包，sha256 与 `checksums.txt` 一致）。
接口前缀 `/api/v2`。源码引用均指该 tag 的源码树（`station/.runtime/src/`，未入库，可 `git clone --depth 1 --branch 20261122 https://github.com/tphakala/birdnet-go`）。
下面每个接口都在本机实测过，原始响应在 `samples/`。

复核台对 BirdNET-Go **只读**：不写回复核结果，不改它的数据库。这样 bird-world 不依赖它的内部表结构，
也和它的 CC BY-NC-SA 许可保持距离（只走 HTTP 接口）。

## 读识别记录

### `GET /api/v2/detections`

路由：`internal/api/v2/detections/handler.go:195`。无需登录（未开认证时）。

| 参数 | 说明 |
|---|---|
| `numResults`（别名 `limit`） | 每页条数，上限 1000（`detections.go:45 maxNumResults`） |
| `offset` | 翻页偏移 |
| `sortBy` | `date_asc` / `date_desc` / `species_asc` / `confidence_desc` 等 |
| `queryType=search` + `start_date=YYYY-MM-DD` | 只取某天及以后（复核台的增量拉取就用这个） |

响应：`{"data": [...], "total", "limit", "offset", "current_page", "total_pages"}`，样例 `samples/detections_list.json`。
每条记录里复核台用到的字段：`id`、`timestamp`（带时区的 ISO 时间）、`beginTime`/`endTime`、`scientificName`、
`commonName`（`birdnet.locale: zh` 时是 openfauna 的 zh_cn 名，如「八哥」）、`confidence`、`clipName`、`modelContributions`（哪个模型、几次命中）。

**实测到的坑：**

- `numResults=1` 时返回空列表、`total: 0`（`numResults=2` 起正常）。复核台固定用 1000。
- `sortBy=date_asc` 不是严格按 `id` 递增（实测顺序 3, 1, 2, 4…），所以复核台按 `id` 去重，不按「最大 id」做增量。
- 记录里的 `source.id` 是音源地址（如 `udp://127.0.0.1:5600`、真实站可能是带密码的 RTSP 地址），**不能**进公开数据；复核台不存它。

### `GET /api/v2/detections/:id`

单条，字段同上。样例 `samples/detection_by_id.json`。

### `GET /api/v2/detections/:id/predictions`

该条识别时模型给出的候选物种及置信度（「它还可能是什么」）。样例 `samples/detection_predictions.json`。
复核台暂未用，适合以后在复核页上显示「备选：xx 43%」。

## 取录音片段

### `GET /api/v2/audio/:id`

按识别 id 取片段（`internal/api/v2/media/media.go:404`，受 `PrivateModeAuth` 约束，默认公开）。
返回 `audio/wav`，48 kHz 单声道，长度由 `realtime.audio.export.length`（默认 15 秒，含 3 秒预录）决定；支持 `Range`。
响应头样例 `samples/audio_headers.txt`。复核台用 `/audio/<id>` 转发它，浏览器只需连复核台。

片段会被 BirdNET-Go 的保留策略删除（`realtime.audio.export.retention`，默认磁盘用量 80% 时清理）；删了以后这个接口返回错误，复核台会提示「片段可能已删除」。

## 物种信息

### `GET /api/v2/species?scientific_name=…`

样例 `samples/species_info.json`。含分类信息和 `rarity`（地理模型给出的当地出现概率，`status: common` 等）。

**注意：`rarity` 里带着站点的精确经纬度**，不能转发到公开数据。复核台不调用它做放行判断——放行只看
`config/release.toml` 里人工维护的本地常见种名单，理由是地理模型说「常见」不等于本站确认过它常见。

## 模型

### `GET /api/v2/models/installed`

已装模型及版本，样例 `samples/models_installed.json`。复核台据此生成 feed 里的 `station.model`。

### `POST /api/v2/models/install/:catalogId`

装模型（需 CSRF 令牌：先 `GET /api/v2/app/config` 取 `csrfToken` 和 cookie，再带 `X-CSRF-Token` 头）。请求体：

```json
{"variantId": "fp32-3.0.1", "acceptedDocuments": ["<该模型使用条款的 sha256>"]}
```

BirdNET+ v3.0 和 Geomodel v3 都要求先同意「BirdNET Acceptable Use Policy」（`GET /api/v2/models/documents/:sha256` 可读全文）。
要点：禁止用于盗猎、刻意定位濒危物种、军事、对人的隐蔽监控；公开敏感物种位置前要考虑生态影响；
衍生项目**不得用 BirdNET 的名字或品牌暗示官方背书**。本机安装时已读过并同意。

## 复核台没用、但以后可能用的

- `POST /api/v2/detections/:id/review`（需登录）：BirdNET-Go 自己的「已核实/误报」标记。若以后想在 BirdNET-Go 界面里也看到复核结果，可以写回这里。
- `GET /api/v2/detections/recent`、SSE 实时推送：现在复核台每 60 秒轮询一次，够用。

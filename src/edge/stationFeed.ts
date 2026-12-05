/**
 * 电台数据通道（Cloudflare Pages Functions 的实现部分）。
 *
 * 放在 src/ 而不是 functions/ 下：functions/ 里的每个文件都会变成一条路由（沿用 insect-world 的做法）。
 * Vite 不会把没有客户端引用的模块打进前端产物。
 *
 * - POST /api/station/feed：监测站推送 StationFeed（Bearer 令牌），存进 KV 的 feed:latest
 * - GET  /station/feed.json：有 KV 数据就返回它，否则回落到静态演示数据 /station/demo-feed.json
 *
 * 隐私底线：公开数据只到城市一级。请求体里只要出现像精确位置的键（lat/lon/坐标/地址…）一律拒收，
 * 录音片段字段 clip 一律丢弃（本站不公开发布录音）。
 */
import type { StationDetection, StationFeed } from '../data/types'

/** KV 的最小接口（手写，不引 @cloudflare/workers-types，避免和 DOM 类型打架） */
export interface KV {
  get(key: string): Promise<string | null>
  put(key: string, value: string): Promise<void>
}

export interface StationEnv {
  STATION?: KV
  FEED_TOKEN?: string
  ASSETS?: { fetch(req: Request | string): Promise<Response> }
}

export interface EdgeContext {
  request: Request
  env: StationEnv
}

export const KV_KEY = 'feed:latest'
export const MAX_BODY_BYTES = 512 * 1024
export const DEMO_PATH = '/station/demo-feed.json'
const MAX_DETECTIONS = 5000

const enc = new TextEncoder()

/** 定长比较：耗时只取决于较长的一方，不因第一个不同字节的位置而提前返回 */
export function constantTimeEqual(a: string, b: string): boolean {
  const x = enc.encode(a)
  const y = enc.encode(b)
  const n = Math.max(x.length, y.length)
  let diff = x.length ^ y.length
  for (let i = 0; i < n; i++) diff |= (x[i] ?? 0) ^ (y[i] ?? 0)
  return diff === 0
}

/** 看起来像精确位置的键名 */
const LOCATION_KEY = /(^|[_-])(lat|lon|lng)($|[_-])|latitude|longitude|coord|address|geo|gps|addr$/i

/** 递归找出第一个像精确位置的键（找不到返回 null） */
export function findLocationKey(x: unknown, depth = 0): string | null {
  if (depth > 20 || x === null || typeof x !== 'object') return null
  if (Array.isArray(x)) {
    for (const v of x) {
      const k = findLocationKey(v, depth + 1)
      if (k) return k
    }
    return null
  }
  for (const [k, v] of Object.entries(x)) {
    if (LOCATION_KEY.test(k)) return k
    const inner = findLocationKey(v, depth + 1)
    if (inner) return inner
  }
  return null
}

/** 城市一级：不含数字，不以区县乡镇街道门牌等结尾（与 station/deploy/install.sh 同一条规则） */
export function isCityLevel(city: unknown): city is string {
  if (typeof city !== 'string') return false
  const c = city.trim()
  if (!c || c.length > 20) return false
  if (/[0-9０-９]/.test(c)) return false
  return !/(区|县|镇|乡|街道|路|号|弄|村|小区|公园)$/.test(c)
}

const str = (v: unknown, max = 200): v is string => typeof v === 'string' && v.length > 0 && v.length <= max
const optStr = (v: unknown, max = 200) => v === undefined || str(v, max)
const isTime = (v: unknown) => str(v, 40) && !Number.isNaN(Date.parse(v))
const count = (v: unknown) => typeof v === 'number' && Number.isInteger(v) && v >= 0 && v < 1e9

export type Verdict = { ok: true; value: StationFeed } | { ok: false; field: string }

/**
 * 按契约校验并**重建**一份干净的 StationFeed：只拷贝已知字段，未知字段（含 clip）一律不带出去。
 */
export function validateFeed(raw: unknown): Verdict {
  const bad = (field: string): Verdict => ({ ok: false, field })
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return bad('body')
  const r = raw as Record<string, unknown>
  const st = r.station as Record<string, unknown> | undefined
  if (!st || typeof st !== 'object' || Array.isArray(st)) return bad('station')
  if (!str(st.name, 100)) return bad('station.name')
  if (!isCityLevel(st.city)) return bad('station.city')
  if (!str(st.since, 40)) return bad('station.since')
  if (!str(st.model, 200)) return bad('station.model')
  if (st.demo !== undefined && typeof st.demo !== 'boolean') return bad('station.demo')
  if (!isTime(r.generatedAt)) return bad('generatedAt')
  if (!Array.isArray(r.detections) || r.detections.length > MAX_DETECTIONS) return bad('detections')
  if (!Array.isArray(r.speciesAccuracy) || r.speciesAccuracy.length > 2000) return bad('speciesAccuracy')

  const detections: StationDetection[] = []
  for (const [i, d0] of r.detections.entries()) {
    const d = d0 as Record<string, unknown>
    if (!d || typeof d !== 'object') return bad(`detections[${i}]`)
    if (!str(d.speciesId, 100) || !/^[a-z0-9-]+$/.test(d.speciesId)) return bad(`detections[${i}].speciesId`)
    if (!str(d.sci, 100)) return bad(`detections[${i}].sci`)
    if (!optStr(d.zh, 50)) return bad(`detections[${i}].zh`)
    if (!isTime(d.time)) return bad(`detections[${i}].time`)
    if (typeof d.confidence !== 'number' || !(d.confidence >= 0 && d.confidence <= 1)) return bad(`detections[${i}].confidence`)
    if (d.review !== 'confirmed' && d.review !== 'auto' && d.review !== 'agree') return bad(`detections[${i}].review`)
    detections.push({
      speciesId: d.speciesId,
      sci: d.sci,
      ...(d.zh ? { zh: d.zh as string } : {}),
      time: d.time as string,
      confidence: d.confidence,
      review: d.review,
      // clip 故意不拷贝：本站不公开发布录音片段
    })
  }

  const speciesAccuracy: StationFeed['speciesAccuracy'] = []
  for (const [i, a0] of r.speciesAccuracy.entries()) {
    const a = a0 as Record<string, unknown>
    if (!a || typeof a !== 'object') return bad(`speciesAccuracy[${i}]`)
    if (!str(a.speciesId, 100) || !/^[a-z0-9-]+$/.test(a.speciesId)) return bad(`speciesAccuracy[${i}].speciesId`)
    if (!optStr(a.sci, 100) || !optStr(a.zh, 50)) return bad(`speciesAccuracy[${i}].name`)
    if (!count(a.confirmed) || !count(a.rejected)) return bad(`speciesAccuracy[${i}].counts`)
    if (a.autoAt !== undefined && !(typeof a.autoAt === 'number' && a.autoAt >= 0 && a.autoAt <= 1)) return bad(`speciesAccuracy[${i}].autoAt`)
    speciesAccuracy.push({
      speciesId: a.speciesId,
      ...(a.sci ? { sci: a.sci as string } : {}),
      ...(a.zh ? { zh: a.zh as string } : {}),
      confirmed: a.confirmed as number,
      rejected: a.rejected as number,
      ...(a.autoAt !== undefined ? { autoAt: a.autoAt as number } : {}),
    })
  }

  let dailyTally: StationFeed['dailyTally']
  if (r.dailyTally !== undefined) {
    if (!Array.isArray(r.dailyTally) || r.dailyTally.length > 60) return bad('dailyTally')
    dailyTally = []
    for (const [i, t0] of r.dailyTally.entries()) {
      const t = t0 as Record<string, unknown>
      if (!t || typeof t !== 'object') return bad(`dailyTally[${i}]`)
      if (typeof t.day !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(t.day)) return bad(`dailyTally[${i}].day`)
      if (!count(t.heard) || !count(t.published) || !count(t.pending)) return bad(`dailyTally[${i}].counts`)
      if ((t.published as number) + (t.pending as number) > (t.heard as number)) return bad(`dailyTally[${i}].counts`)
      dailyTally.push({ day: t.day, heard: t.heard as number, published: t.published as number, pending: t.pending as number })
    }
  }

  const DAY = /^\d{4}-\d{2}-\d{2}$/
  const SID = /^[a-z0-9-]+$/
  let dailySpecies: StationFeed['dailySpecies']
  if (r.dailySpecies !== undefined) {
    if (!Array.isArray(r.dailySpecies) || r.dailySpecies.length > 20000) return bad('dailySpecies')
    dailySpecies = []
    for (const [i, x0] of r.dailySpecies.entries()) {
      const x = x0 as Record<string, unknown>
      if (!x || typeof x !== 'object' || typeof x.day !== 'string' || !DAY.test(x.day)) return bad(`dailySpecies[${i}]`)
      if (!str(x.speciesId, 100) || !SID.test(x.speciesId) || !count(x.count)) return bad(`dailySpecies[${i}]`)
      dailySpecies.push({ day: x.day, speciesId: x.speciesId, count: x.count as number })
    }
  }
  let speciesStats: StationFeed['speciesStats']
  if (r.speciesStats !== undefined) {
    if (!Array.isArray(r.speciesStats) || r.speciesStats.length > 2000) return bad('speciesStats')
    speciesStats = []
    for (const [i, x0] of r.speciesStats.entries()) {
      const x = x0 as Record<string, unknown>
      if (!x || typeof x !== 'object' || !str(x.speciesId, 100) || !SID.test(x.speciesId as string)) return bad(`speciesStats[${i}]`)
      if (!optStr(x.sci, 100) || !optStr(x.zh, 50) || !isTime(x.first) || !isTime(x.last) || !count(x.total)) return bad(`speciesStats[${i}]`)
      if (!Array.isArray(x.hours) || x.hours.length !== 24 || !x.hours.every(count)) return bad(`speciesStats[${i}].hours`)
      speciesStats.push({
        speciesId: x.speciesId as string,
        ...(x.sci ? { sci: x.sci as string } : {}),
        ...(x.zh ? { zh: x.zh as string } : {}),
        first: x.first as string,
        last: x.last as string,
        total: x.total as number,
        hours: x.hours as number[],
      })
    }
  }

  return {
    ok: true,
    value: {
      station: {
        name: st.name as string,
        city: (st.city as string).trim(),
        since: st.since as string,
        model: st.model as string,
        ...(st.demo !== undefined ? { demo: st.demo as boolean } : {}),
      },
      generatedAt: r.generatedAt as string,
      detections,
      speciesAccuracy,
      ...(dailyTally ? { dailyTally } : {}),
      ...(dailySpecies ? { dailySpecies } : {}),
      ...(speciesStats ? { speciesStats } : {}),
    },
  }
}

function json(body: unknown, status: number, extra: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store', ...extra },
  })
}

/** POST /api/station/feed */
export async function handlePost({ request, env }: EdgeContext): Promise<Response> {
  if (!env.FEED_TOKEN || !env.STATION) return json({ error: 'unconfigured' }, 503)

  const auth = request.headers.get('authorization') ?? ''
  const m = /^Bearer (.+)$/.exec(auth)
  // 令牌错误与缺失回同一个 401，不透露是哪种
  if (!m || !constantTimeEqual(m[1], env.FEED_TOKEN)) return json({ error: 'unauthorized' }, 401)

  const declared = Number(request.headers.get('content-length') ?? '0')
  if (declared > MAX_BODY_BYTES) return json({ error: 'too-large' }, 413)
  const buf = await request.arrayBuffer()
  if (buf.byteLength > MAX_BODY_BYTES) return json({ error: 'too-large' }, 413)

  let raw: unknown
  try {
    raw = JSON.parse(new TextDecoder().decode(buf))
  } catch {
    return json({ error: 'bad-json' }, 400)
  }
  const loc = findLocationKey(raw)
  if (loc) return json({ error: 'location-not-allowed', field: loc }, 400)

  const v = validateFeed(raw)
  if (!v.ok) return json({ error: 'invalid', field: v.field }, 400)

  await env.STATION.put(KV_KEY, JSON.stringify({ storedAt: new Date().toISOString(), feed: v.value }))
  return new Response(null, { status: 204 })
}

const FEED_HEADERS = {
  'content-type': 'application/json; charset=utf-8',
  'cache-control': 'public, max-age=60',
}

/** GET /station/feed.json：KV 优先，空则回落静态演示数据 */
export async function handleGet({ request, env }: EdgeContext): Promise<Response> {
  const stored = env.STATION ? await env.STATION.get(KV_KEY) : null
  if (stored) {
    try {
      const { feed, storedAt } = JSON.parse(stored) as { feed: StationFeed; storedAt?: string }
      return new Response(JSON.stringify(feed), {
        headers: { ...FEED_HEADERS, ...(storedAt ? { 'x-stored-at': storedAt } : {}) },
      })
    } catch {
      // KV 内容坏了就当没有，回落演示数据
    }
  }
  if (env.ASSETS) {
    const res = await env.ASSETS.fetch(new Request(new URL(DEMO_PATH, request.url)))
    const ct = res.headers.get('content-type') ?? ''
    // ASSETS 对不存在的文件可能回 SPA 首页（200 + HTML）—— 那不是数据
    if (res.ok && ct.includes('json')) {
      return new Response(res.body, { headers: { ...FEED_HEADERS, 'x-feed-source': 'demo' } })
    }
  }
  return json({ error: 'no-feed' }, 404)
}

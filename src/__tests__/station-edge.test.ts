/**
 * 电台数据通道（Pages Functions）。node 环境，直接调用处理函数，KV 用内存假件。
 */
import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import {
  KV_KEY,
  MAX_BODY_BYTES,
  constantTimeEqual,
  findLocationKey,
  handleGet,
  handlePost,
  isCityLevel,
  validateFeed,
  type StationEnv,
} from '../edge/stationFeed'

const TOKEN = 'test-token-0123456789abcdef'

function memKV() {
  const m = new Map<string, string>()
  return { m, get: async (k: string) => m.get(k) ?? null, put: async (k: string, v: string) => void m.set(k, v) }
}

function feed(over: Record<string, unknown> = {}) {
  return {
    station: { name: '测试站', city: '示例市', since: '2026-12-01', model: 'BirdNET+ 3.0.1' },
    generatedAt: '2026-12-01T08:00:00+08:00',
    detections: [
      { speciesId: 'pycnonotus-sinensis', sci: 'Pycnonotus sinensis', zh: '白头鹎', time: '2026-12-01T07:59:00+08:00', confidence: 0.91, review: 'auto', clip: '/clips/x.mp3' },
    ],
    speciesAccuracy: [{ speciesId: 'pycnonotus-sinensis', confirmed: 3, rejected: 1 }],
    ...over,
  }
}

function post(body: unknown, auth: string | null = `Bearer ${TOKEN}`, raw?: string) {
  const headers: Record<string, string> = { 'content-type': 'application/json' }
  if (auth !== null) headers.authorization = auth
  return new Request('https://example.test/api/station/feed', { method: 'POST', headers, body: raw ?? JSON.stringify(body) })
}

function env(over: Partial<StationEnv> = {}) {
  const kv = memKV()
  return { kv, env: { STATION: kv, FEED_TOKEN: TOKEN, ...over } as StationEnv }
}

describe('POST /api/station/feed 鉴权', () => {
  it('没有令牌 → 401，且不写 KV', async () => {
    const { kv, env: e } = env()
    const res = await handlePost({ request: post(feed(), null), env: e })
    expect(res.status).toBe(401)
    expect(kv.m.size).toBe(0)
  })
  it('令牌错误 → 401（与缺失同样的回应，不泄露细节）', async () => {
    const { kv, env: e } = env()
    const a = await handlePost({ request: post(feed(), 'Bearer wrong'), env: e })
    const b = await handlePost({ request: post(feed(), null), env: e })
    expect(a.status).toBe(401)
    expect(await a.text()).toBe(await b.text())
    expect(kv.m.size).toBe(0)
  })
  it('令牌前缀相同但更长/更短 → 401', async () => {
    const { env: e } = env()
    expect((await handlePost({ request: post(feed(), `Bearer ${TOKEN}x`), env: e })).status).toBe(401)
    expect((await handlePost({ request: post(feed(), `Bearer ${TOKEN.slice(0, -1)}`), env: e })).status).toBe(401)
  })
  it('未配置令牌或 KV → 503，不会因为 undefined 比较放行', async () => {
    expect((await handlePost({ request: post(feed()), env: { STATION: memKV() } })).status).toBe(503)
  })
  it('constantTimeEqual', () => {
    expect(constantTimeEqual('abc', 'abc')).toBe(true)
    expect(constantTimeEqual('abc', 'abd')).toBe(false)
    expect(constantTimeEqual('abc', 'abcd')).toBe(false)
    expect(constantTimeEqual('', 'a')).toBe(false)
  })
})

describe('POST 校验', () => {
  it('合法 → 204，KV 存入带时间戳的数据，clip 被丢弃', async () => {
    const { kv, env: e } = env()
    const res = await handlePost({ request: post(feed()), env: e })
    expect(res.status).toBe(204)
    const stored = JSON.parse(kv.m.get(KV_KEY)!)
    expect(Date.parse(stored.storedAt)).not.toBeNaN()
    expect(stored.feed.detections[0].clip).toBeUndefined()
    expect(JSON.stringify(stored)).not.toContain('clip')
    expect(stored.feed.detections[0].zh).toBe('白头鹎')
  })

  it.each([
    ['station.lat', { station: { name: 's', city: '示例市', since: 'x', model: 'm', lat: 31.2 } }],
    ['顶层 longitude', { longitude: 121.4 }],
    ['detections 里的 coordinates', { detections: [{ speciesId: 'a', sci: 'A', time: '2026-12-01T00:00:00Z', confidence: 0.5, review: 'auto', coordinates: [1, 2] }] }],
    ['嵌套 geo', { extra: { deep: { geo: 'x' } } }],
    ['address', { station: { name: 's', city: '示例市', since: 'x', model: 'm', address: 'x' } }],
  ])('含精确位置字段（%s）→ 400', async (_l, over) => {
    const { kv, env: e } = env()
    const res = await handlePost({ request: post(feed(over)), env: e })
    expect(res.status).toBe(400)
    expect((await res.json()).error).toBe('location-not-allowed')
    expect(kv.m.size).toBe(0)
  })

  it.each(['某某区', '示例县', '幸福路', '12号', '示例市2', '示例小区', ''])('城市「%s」不是城市一级 → 400', async (city) => {
    const { env: e } = env()
    const res = await handlePost({ request: post(feed({ station: { name: 's', city, since: 'x', model: 'm' } })), env: e })
    expect(res.status).toBe(400)
  })

  it('超过 512 KB → 413', async () => {
    const { kv, env: e } = env()
    const big = JSON.stringify(feed({ padding: 'x'.repeat(MAX_BODY_BYTES) }))
    const res = await handlePost({ request: post(null, `Bearer ${TOKEN}`, big), env: e })
    expect(res.status).toBe(413)
    expect(kv.m.size).toBe(0)
  })

  it('坏 JSON / 结构不符 → 400', async () => {
    const { env: e } = env()
    expect((await handlePost({ request: post(null, `Bearer ${TOKEN}`, '{oops'), env: e })).status).toBe(400)
    expect((await handlePost({ request: post(feed({ detections: 'x' })), env: e })).status).toBe(400)
    const badReview = feed({ detections: [{ speciesId: 'a', sci: 'A', time: '2026-12-01T00:00:00Z', confidence: 0.5, review: 'maybe' }] })
    expect((await handlePost({ request: post(badReview), env: e })).status).toBe(400)
  })

  it('双模型一致（review=agree）是合法值', () => {
    const f = feed({ detections: [{ speciesId: 'a', sci: 'A', time: '2026-12-01T00:00:00Z', confidence: 0.65, review: 'agree' }] })
    expect(validateFeed(f).ok).toBe(true)
  })

  it('仓库里的演示数据本身能通过校验', () => {
    const demo = JSON.parse(readFileSync(fileURLToPath(new URL('../../public/station/demo-feed.json', import.meta.url)), 'utf8'))
    expect(findLocationKey(demo)).toBeNull()
    expect(validateFeed(demo).ok).toBe(true)
  })
})

describe('isCityLevel / findLocationKey', () => {
  it('城市一级', () => {
    expect(isCityLevel('示例市')).toBe(true)
    expect(isCityLevel('杭州')).toBe(true)
    expect(isCityLevel('示例区')).toBe(false)
  })
  it('不误伤正常字段', () => {
    expect(findLocationKey(feed())).toBeNull()
  })
})

describe('GET /station/feed.json', () => {
  const req = new Request('https://example.test/station/feed.json')
  const assets = (body: string, ct = 'application/json') => ({
    fetch: async () => new Response(body, { headers: { 'content-type': ct } }),
  })

  it('KV 有数据 → 返回它，短缓存', async () => {
    const kv = memKV()
    kv.m.set(KV_KEY, JSON.stringify({ storedAt: '2026-12-01T00:00:00Z', feed: feed() }))
    const res = await handleGet({ request: req, env: { STATION: kv, ASSETS: assets('{"demo":1}') } })
    expect(res.status).toBe(200)
    expect(res.headers.get('cache-control')).toContain('max-age=60')
    expect((await res.json()).station.name).toBe('测试站')
  })

  it('KV 为空 → 回落静态演示数据', async () => {
    const res = await handleGet({ request: req, env: { STATION: memKV(), ASSETS: assets('{"demo":1}') } })
    expect(res.status).toBe(200)
    expect(res.headers.get('x-feed-source')).toBe('demo')
    expect(await res.json()).toEqual({ demo: 1 })
  })

  it('演示文件也没有（ASSETS 回 SPA 首页 HTML）→ 404，前端走空状态', async () => {
    const res = await handleGet({ request: req, env: { STATION: memKV(), ASSETS: assets('<!doctype html>', 'text/html') } })
    expect(res.status).toBe(404)
  })

  it('KV 内容损坏 → 回落演示数据而不是 500', async () => {
    const kv = memKV()
    kv.m.set(KV_KEY, '{broken')
    const res = await handleGet({ request: req, env: { STATION: kv, ASSETS: assets('{"demo":1}') } })
    expect(res.status).toBe(200)
  })
})

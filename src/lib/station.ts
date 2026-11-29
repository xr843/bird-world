import type { StationDetection, StationFeed } from '../data/types'

export const FEED_URL = '/station/feed.json'

export type FeedState =
  | { status: 'loading' }
  | { status: 'empty' }
  | { status: 'ready'; feed: StationFeed }

/** 实测正确率 = 确认 / (确认 + 否决)；没有复核数据时返回 null（不能当 0% 显示） */
export function accuracy(confirmed: number, rejected: number): number | null {
  const n = confirmed + rejected
  return n > 0 ? confirmed / n : null
}

export function formatAccuracy(confirmed: number, rejected: number): string {
  const a = accuracy(confirmed, rejected)
  const n = confirmed + rejected
  return a === null ? '尚无复核数据' : `实测正确率 ${Math.round(a * 100)}%（n=${n}）`
}

function looksLikeFeed(x: unknown): x is StationFeed {
  if (!x || typeof x !== 'object') return false
  const f = x as Partial<StationFeed>
  return (
    !!f.station &&
    typeof f.station === 'object' &&
    Array.isArray(f.detections) &&
    Array.isArray(f.speciesAccuracy)
  )
}

/**
 * 取电台数据。任何「拿不到真数据」的情况都归为 empty，不抛错：
 * - 404；
 * - **200 但返回的是 HTML** —— Cloudflare Pages 没有 404.html 时会把未知路径一律
 *   回落到 index.html，Vite 开发服务器也一样。只看状态码会把首页当成电台数据；
 * - JSON 结构不对。
 */
export async function loadFeed(fetchImpl: typeof fetch = fetch): Promise<FeedState> {
  try {
    const res = await fetchImpl(FEED_URL, { headers: { accept: 'application/json' } })
    if (!res.ok) return { status: 'empty' }
    const text = await res.text()
    if (/^\s*</.test(text)) return { status: 'empty' }
    const data: unknown = JSON.parse(text)
    if (!looksLikeFeed(data)) return { status: 'empty' }
    return { status: 'ready', feed: data }
  } catch {
    return { status: 'empty' }
  }
}

/** 演示数据：契约字段 demo，或站名里带「演示」（老数据兜底） */
export function isDemoFeed(feed: StationFeed): boolean {
  return feed.station.demo === true || /演示/.test(feed.station.name ?? '')
}

/** 本地日历日期键（YYYY-MM-DD），用于区分「今天」与「近期」 */
export function dayKey(d: Date): string {
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

/** 同一物种同一天的检测合成一组 */
export interface DetectionGroup {
  key: string
  speciesId: string
  sci: string
  /** feed 里带的中文名（BirdNET 中文标签），图鉴收录的种以图鉴名为准 */
  feedZh?: string
  day: string
  items: StationDetection[]
  first: string
  last: string
  maxConfidence: number
  confirmed: number
  auto: number
}

/** 按「物种 × 本地日期」分组，组内按时间倒序，组间按最后一次听到倒序 */
export function groupDetections(detections: StationDetection[]): DetectionGroup[] {
  const m = new Map<string, DetectionGroup>()
  const sorted = [...detections].sort((a, b) => Date.parse(b.time) - Date.parse(a.time))
  for (const d of sorted) {
    const day = dayKey(new Date(d.time))
    const key = `${d.speciesId}|${day}`
    let g = m.get(key)
    if (!g) {
      g = { key, speciesId: d.speciesId, sci: d.sci, feedZh: d.zh, day, items: [], first: d.time, last: d.time, maxConfidence: 0, confirmed: 0, auto: 0 }
      m.set(key, g)
    }
    g.items.push(d)
    g.first = d.time
    g.feedZh ??= d.zh
    g.maxConfidence = Math.max(g.maxConfidence, d.confidence)
    if (d.review === 'confirmed') g.confirmed++
    else g.auto++
  }
  return [...m.values()].sort((a, b) => Date.parse(b.last) - Date.parse(a.last))
}

/** 显示名：图鉴名 > feed 中文名 > 学名 */
export function displayName(guideZh: string | undefined, feedZh: string | undefined, sci: string): string {
  return guideZh || feedZh || sci
}

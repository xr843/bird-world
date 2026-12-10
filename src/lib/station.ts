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
  /** 两个独立模型都听出这种鸟、自动放行的条数 */
  agree: number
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
      g = { key, speciesId: d.speciesId, sci: d.sci, feedZh: d.zh, day, items: [], first: d.time, last: d.time, maxConfidence: 0, confirmed: 0, auto: 0, agree: 0 }
      m.set(key, g)
    }
    g.items.push(d)
    g.first = d.time
    g.feedZh ??= d.zh
    g.maxConfidence = Math.max(g.maxConfidence, d.confidence)
    if (d.review === 'confirmed') g.confirmed++
    else if (d.review === 'agree') g.agree++
    else g.auto++
  }
  return [...m.values()].sort((a, b) => Date.parse(b.last) - Date.parse(a.last))
}

/** 显示名：图鉴名 > feed 中文名 > 学名 */
export function displayName(guideZh: string | undefined, feedZh: string | undefined, sci: string): string {
  return guideZh || feedZh || sci
}

/** 一天的分组 */
export interface DayBlock {
  day: string
  groups: DetectionGroup[]
  total: number
}

/**
 * 按天切分（新的在前），选出「要显示的那一天」：今天有记录就是今天，否则是最近有记录的一天。
 * 不产生空的「今天」块。
 */
export function daysOf(groups: DetectionGroup[]): DayBlock[] {
  const m = new Map<string, DetectionGroup[]>()
  for (const g of groups) {
    const list = m.get(g.day) ?? []
    list.push(g)
    m.set(g.day, list)
  }
  return [...m.entries()]
    .sort((a, b) => (a[0] < b[0] ? 1 : -1))
    .map(([day, gs]) => ({ day, groups: gs, total: gs.reduce((a, g) => a + g.items.length, 0) }))
}

/** 「2026-11-29」→「11 月 29 日」 */
export function dayLabel(day: string): string {
  const [, m, d] = day.split('-').map(Number)
  return `${m} 月 ${d} 日`
}

/** 显示那一天的标题：今天 / 演示日 · 11 月 29 日 / 11 月 29 日 */
export function dayTitle(day: string, today: string, demo: boolean): string {
  if (demo) return `演示日 · ${dayLabel(day)}`
  return day === today ? '今天' : dayLabel(day)
}

/** 总览墙的三档尺寸：按听到次数相对最多那种的比例 */
export function sizeTier(count: number, max: number): 'l' | 'm' | 's' {
  if (max <= 0) return 's'
  const r = count / max
  return r >= 0.67 ? 'l' : r >= 0.34 ? 'm' : 's'
}

/** 24 小时分布（本地时间）与峰值小时；并列时取最早的那个小时；没有记录时 peak 为 -1 */
export function hourHistogram(detections: { time: string }[]): { counts: number[]; peak: number } {
  const counts = Array(24).fill(0) as number[]
  for (const d of detections) {
    const t = new Date(d.time)
    if (!Number.isNaN(t.getTime())) counts[t.getHours()]++
  }
  const max = Math.max(...counts)
  return { counts, peak: max > 0 ? counts.indexOf(max) : -1 }
}

/** 复核结果的白话：「人工核对 3 条，3 条正确」；无复核返回 null（页面上什么都不显示） */
export function reviewText(confirmed: number, rejected: number, demo = false): string | null {
  const n = confirmed + rejected
  if (n <= 0) return null
  return `${demo ? '（模拟）' : ''}人工核对 ${n} 条，${confirmed} 条正确`
}

/** 复核表排序：核对条数多的在前，同数按正确率高的在前 */
export function sortAccuracy<T extends { confirmed: number; rejected: number }>(rows: T[]): T[] {
  const rate = (r: T) => (r.confirmed + r.rejected > 0 ? r.confirmed / (r.confirmed + r.rejected) : -1)
  return [...rows].sort((a, b) => b.confirmed + b.rejected - (a.confirmed + a.rejected) || rate(b) - rate(a))
}

/** 「BirdNET+ v3.0.1 + Geomodel v3.0.2 地理过滤（BirdNET-Go）」→「BirdNET+ v3.0.1」 */
export function shortModel(model: string): string {
  return model.split(/\s\+\s|（|\(/)[0].trim() || model
}


/** 首页入口用：今天听到几种几次；今天还没有就退到最近有记录的那天。演示数据不算 */
export function stationSummary(feed: StationFeed, now: Date): { day: string; isToday: boolean; species: number; total: number } | null {
  if (isDemoFeed(feed) || feed.detections.length === 0) return null
  const days = daysOf(groupDetections(feed.detections))
  const today = dayKey(now)
  const d = days.find((x) => x.day === today) ?? days[0]
  return d ? { day: d.day, isToday: d.day === today, species: d.groups.length, total: d.total } : null
}

/** 物种页用：本站电台听到这个物种几次、最近一次是什么时候。演示数据不算 */
export function speciesHeard(feed: StationFeed, speciesId: string): { count: number; last: string } | null {
  if (isDemoFeed(feed)) return null
  const items = feed.detections.filter((d) => d.speciesId === speciesId)
  if (items.length === 0) return null
  const last = items.reduce((a, b) => (Date.parse(b.time) > Date.parse(a.time) ? b : a)).time
  return { count: items.length, last }
}

/** 电台页用：某一天 AI 一共识别了多少，上墙多少、待复核多少、其余（判错或拿不准）多少 */
export function tallyFor(feed: StationFeed, day: string): { heard: number; published: number; pending: number; other: number } | null {
  const t = feed.dailyTally?.find((x) => x.day === day)
  if (!t || t.heard === 0) return null
  return { heard: t.heard, published: t.published, pending: t.pending, other: t.heard - t.published - t.pending }
}


export type Range = 'today' | '7' | '30' | 'all'

export interface RangeRow {
  speciesId: string
  sci?: string
  zh?: string
  count: number
  first?: string
  last?: string
}

/** 往前数 n-1 天的日期键（含今天共 n 天） */
function sinceKey(now: Date, n: number): string {
  const d = new Date(now)
  d.setDate(d.getDate() - (n - 1))
  return dayKey(d)
}

/**
 * 「7 天 / 30 天 / 全部」：每种鸟上墙几次。优先用汇总（dailySpecies / speciesStats，不受明细上限影响），
 * 旧数据没有汇总时退回用明细数。daily = 每天的总次数（给柱状图），全部时为 null。
 */
export function rangeSummary(feed: StationFeed, range: Exclude<Range, 'today'>, now: Date): { rows: RangeRow[]; total: number; daily: { day: string; count: number }[] | null } {
  const stats = new Map((feed.speciesStats ?? []).map((s) => [s.speciesId, s]))
  const names = new Map<string, { sci?: string; zh?: string }>()
  for (const d of feed.detections) if (!names.has(d.speciesId)) names.set(d.speciesId, { sci: d.sci, zh: d.zh })
  for (const s of feed.speciesStats ?? []) names.set(s.speciesId, { sci: s.sci, zh: s.zh })
  const counts = new Map<string, number>()
  let daily: { day: string; count: number }[] | null = null
  if (range === 'all') {
    if (feed.speciesStats) for (const s of feed.speciesStats) counts.set(s.speciesId, s.total)
    else for (const d of feed.detections) counts.set(d.speciesId, (counts.get(d.speciesId) ?? 0) + 1)
  } else {
    const n = Number(range)
    const from = sinceKey(now, n)
    const perDay = new Map<string, number>()
    const src = feed.dailySpecies ?? feed.detections.map((d) => ({ day: dayKey(new Date(d.time)), speciesId: d.speciesId, count: 1 }))
    for (const x of src) {
      if (x.day < from) continue
      counts.set(x.speciesId, (counts.get(x.speciesId) ?? 0) + x.count)
      perDay.set(x.day, (perDay.get(x.day) ?? 0) + x.count)
    }
    daily = []
    for (let i = n - 1; i >= 0; i--) {
      const d = new Date(now)
      d.setDate(d.getDate() - i)
      const k = dayKey(d)
      daily.push({ day: k, count: perDay.get(k) ?? 0 })
    }
  }
  const rows = [...counts.entries()]
    .filter(([, c]) => c > 0)
    .map(([id, c]) => ({ speciesId: id, ...names.get(id), count: c, first: stats.get(id)?.first, last: stats.get(id)?.last }))
    .sort((a, b) => b.count - a.count)
  return { rows, total: rows.reduce((t, r) => t + r.count, 0), daily }
}

/** 物种页的本站档案：累计、首次、最近、按小时（本站时间）、近 30 天每天次数 */
export function speciesArchive(feed: StationFeed, speciesId: string, now: Date): { total: number; first: string; last: string; hours: number[]; days: { day: string; count: number }[] } | null {
  if (isDemoFeed(feed)) return null
  const st = feed.speciesStats?.find((s) => s.speciesId === speciesId)
  const mine = feed.detections.filter((d) => d.speciesId === speciesId)
  if (!st && mine.length === 0) return null
  let total: number, first: string, last: string, hours: number[]
  if (st) ({ total, first, last, hours } = st)
  else {
    const ts = mine.map((d) => d.time).sort()
    total = mine.length
    first = ts[0]
    last = ts[ts.length - 1]
    hours = hourHistogram(mine).counts
  }
  const per = new Map<string, number>()
  const src = feed.dailySpecies ?? mine.map((d) => ({ day: dayKey(new Date(d.time)), speciesId, count: 1 }))
  for (const x of src) if (x.speciesId === speciesId) per.set(x.day, (per.get(x.day) ?? 0) + x.count)
  const days = []
  for (let i = 29; i >= 0; i--) {
    const d = new Date(now)
    d.setDate(d.getDate() - i)
    const k = dayKey(d)
    days.push({ day: k, count: per.get(k) ?? 0 })
  }
  return { total, first, last, hours, days }
}

/** 最近一次上墙的记录（给电台页「最近听到」） */
export function latestDetection(feed: StationFeed): StationDetection | null {
  let best: StationDetection | null = null
  for (const d of feed.detections) if (!best || Date.parse(d.time) > Date.parse(best.time)) best = d
  return best
}

/** 「3 分钟前」「2 小时前」「12月3日 13:05」 */
export function ago(iso: string, now: Date): string {
  const t = new Date(iso)
  const m = Math.floor((now.getTime() - t.getTime()) / 60000)
  if (m < 1) return '刚刚'
  if (m < 60) return `${m} 分钟前`
  if (m < 24 * 60) return `${Math.floor(m / 60)} 小时前`
  return `${t.getMonth() + 1}月${t.getDate()}日 ${String(t.getHours()).padStart(2, '0')}:${String(t.getMinutes()).padStart(2, '0')}`
}

/** 监测起止日（本站日期，含首尾）。恢复监测后收到新一天的记录，暂停提示会自动消失；再次暂停时改这里 */
export const STATION_PAUSE = { from: '2026-12-03', until: '2026-12-10' }

export interface Pause {
  from: string
  until: string
  /** 停录那天的中午：「最后 7 天」这类统计从这天往前数，免得时间一久全变成空的 */
  anchor: Date
}

/** 监测是否处于暂停：已到停录日、而且停录日之后没有新记录。演示数据不算 */
export function pauseOf(feed: StationFeed, now: Date, pause: { from: string; until: string } = STATION_PAUSE): Pause | null {
  if (isDemoFeed(feed) || dayKey(now) < pause.until) return null
  const last = latestDetection(feed)
  if (!last || dayKey(new Date(last.time)) > pause.until) return null
  const [y, m, d] = pause.until.split('-').map(Number)
  return { ...pause, anchor: new Date(y, m - 1, d, 12) }
}

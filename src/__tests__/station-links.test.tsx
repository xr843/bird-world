/**
 * @vitest-environment jsdom
 *
 * 电台与图鉴互通：首页电台入口、物种页「本站听到过」、电台页「AI 一共识别多少」。
 */
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { App } from '../App'
import { validateFeed } from '../edge/stationFeed'
import { ago, dayKey, rangeSummary, speciesArchive, speciesHeard, stationSummary, tallyFor, type FeedState } from '../lib/station'
import type { StationFeed } from '../data/types'
import { FIXTURE, sampleFeed } from './fixtures'

const NOW = new Date(2026, 11, 3, 13)
const TODAY = dayKey(NOW)
const withTally = (f: StationFeed): StationFeed => ({ ...f, dailyTally: [{ day: TODAY, heard: 10, published: 2, pending: 5 }] })
const ready = (f: StationFeed) => async (): Promise<FeedState> => ({ status: 'ready', feed: f })

function at(path: string, feed: StationFeed) {
  window.history.pushState(null, '', path)
  return render(<App species={FIXTURE} source="fixture" now={NOW} loadFeed={ready(feed)} />)
}

afterEach(() => {
  cleanup()
  window.history.pushState(null, '', '/')
})

describe('汇总函数', () => {
  it('stationSummary：今天有记录就说今天；今天没有退到最近一天；演示数据不算', () => {
    expect(stationSummary(sampleFeed(NOW), NOW)).toEqual({ day: TODAY, isToday: true, species: 1, total: 2 })
    const later = new Date(2026, 11, 10, 9)
    expect(stationSummary(sampleFeed(NOW), later)).toMatchObject({ day: TODAY, isToday: false })
    const demo = sampleFeed(NOW)
    demo.station.demo = true
    expect(stationSummary(demo, NOW)).toBeNull()
  })
  it('speciesHeard：次数与最近一次', () => {
    const f = sampleFeed(NOW)
    const h = speciesHeard(f, 'pycnonotus-sinensis')!
    expect(h.count).toBe(2)
    expect(new Date(h.last).getHours()).toBe(7)
    expect(new Date(h.last).getMinutes()).toBe(40)
    expect(speciesHeard(f, 'passer-montanus')).toBeNull()
  })
  it('tallyFor：其余 = 总数 − 上墙 − 待复核；没有数据返回 null', () => {
    expect(tallyFor(withTally(sampleFeed(NOW)), TODAY)).toEqual({ heard: 10, published: 2, pending: 5, other: 3 })
    expect(tallyFor(sampleFeed(NOW), TODAY)).toBeNull()
  })
})

describe('边缘校验：dailyTally', () => {
  it('合法的原样保留', () => {
    const v = validateFeed(withTally(sampleFeed(NOW)))
    expect(v.ok && v.value.dailyTally).toEqual([{ day: TODAY, heard: 10, published: 2, pending: 5 }])
  })
  it('上墙 + 待复核 超过总数、日期格式不对 → 拒收', () => {
    const f = sampleFeed(NOW)
    expect(validateFeed({ ...f, dailyTally: [{ day: TODAY, heard: 1, published: 1, pending: 1 }] }).ok).toBe(false)
    expect(validateFeed({ ...f, dailyTally: [{ day: '12/03', heard: 1, published: 0, pending: 0 }] }).ok).toBe(false)
  })
  it('旧数据没有这个字段也照收', () => {
    const v = validateFeed(sampleFeed(NOW))
    expect(v.ok && 'dailyTally' in v.value).toBe(false)
  })
})

describe('页面', () => {
  it('首页有电台入口，链到电台页', async () => {
    at('/', sampleFeed(NOW))
    const a = await screen.findByRole('link', { name: /窗外电台今天听到 1 种鸟 · 2 次/ })
    expect(a.getAttribute('href')).toBe('/station')
  })
  it('演示数据时首页不放入口', async () => {
    const demo = sampleFeed(NOW)
    demo.station.demo = true
    at('/', demo)
    await screen.findByText(/图鉴墙/)
    expect(screen.queryByText(/窗外电台今天听到/)).toBeNull()
  })
  it('物种页：听到过才出现本站档案，链到电台页对应卡片', async () => {
    at('/species/pycnonotus-sinensis', sampleFeed(NOW))
    expect(await screen.findByRole('heading', { name: /本站窗外电台听到过/ })).toBeTruthy()
    const a = screen.getByRole('link', { name: /累计 2 次 · 首次 12月3日 07:12 · 最近 12月3日 07:40/ })
    expect(a.getAttribute('href')).toBe('/station#det-pycnonotus-sinensis')
  })
  it('物种页：电台没听到过的鸟不显示本站档案', async () => {
    at('/species/passer-montanus', sampleFeed(NOW))
    await screen.findByRole('heading', { level: 1 })
    expect(screen.queryByText(/本站窗外电台听到过/)).toBeNull()
  })
  it('电台页说明 AI 一共识别多少、上墙多少', async () => {
    at('/station', withTally(sampleFeed(NOW)))
    expect(await screen.findByText(/AI 今天一共识别 10 条：上墙 2 条；其余 5 条没过关（把握不够，或第二个模型没听出来），不公开；3 条被判为误报或拿不准。/)).toBeTruthy()
  })
})


/** 带汇总字段的数据：汇总里的次数比明细多（明细被截断了），页面必须按汇总显示 */
function withAggregates(now: Date): StationFeed {
  const f = sampleFeed(now)
  const ago3 = new Date(now)
  ago3.setDate(ago3.getDate() - 3)
  const old = new Date(now)
  old.setDate(old.getDate() - 20)
  return {
    ...f,
    speciesAccuracy: [{ ...f.speciesAccuracy[0], autoAt: 0.7 }, ...f.speciesAccuracy.slice(1)],
    dailySpecies: [
      { day: dayKey(now), speciesId: 'pycnonotus-sinensis', count: 40 },
      { day: dayKey(ago3), speciesId: 'pycnonotus-sinensis', count: 10 },
      { day: dayKey(ago3), speciesId: 'turdus-mandarinus', count: 5 },
      { day: dayKey(old), speciesId: 'turdus-mandarinus', count: 7 },
    ],
    speciesStats: [
      { speciesId: 'pycnonotus-sinensis', first: ago3.toISOString(), last: now.toISOString(), total: 50, hours: [...new Array(6).fill(0), 30, 20, ...new Array(16).fill(0)] },
      { speciesId: 'turdus-mandarinus', first: old.toISOString(), last: ago3.toISOString(), total: 12, hours: [...new Array(17).fill(0), 12, ...new Array(6).fill(0)] },
    ],
  }
}

describe('时间范围（汇总优先，不受明细上限影响）', () => {
  it('7 天只算近 7 天；30 天包括 20 天前；全部用累计', () => {
    const f = withAggregates(NOW)
    const w = rangeSummary(f, '7', NOW)
    expect(w.rows.map((r) => [r.speciesId, r.count])).toEqual([['pycnonotus-sinensis', 50], ['turdus-mandarinus', 5]])
    expect(w.daily).toHaveLength(7)
    expect(w.daily!.at(-1)).toEqual({ day: TODAY, count: 40 })
    expect(rangeSummary(f, '30', NOW).rows.find((r) => r.speciesId === 'turdus-mandarinus')!.count).toBe(12)
    const all = rangeSummary(f, 'all', NOW)
    expect(all.total).toBe(62)
    expect(all.daily).toBeNull()
  })
  it('旧数据没有汇总时退回用明细', () => {
    const w = rangeSummary(sampleFeed(NOW), '7', NOW)
    expect(w.rows.find((r) => r.speciesId === 'pycnonotus-sinensis')!.count).toBe(2)
  })
  it('物种档案用汇总：累计 50 次、近 30 天今天 40 次', () => {
    const a = speciesArchive(withAggregates(NOW), 'pycnonotus-sinensis', NOW)!
    expect(a.total).toBe(50)
    expect(a.days).toHaveLength(30)
    expect(a.days.at(-1)!.count).toBe(40)
    expect(a.hours[6]).toBe(30)
  })
  it('ago：分钟、小时、跨天', () => {
    const n = new Date(2026, 11, 3, 13, 0)
    expect(ago(new Date(2026, 11, 3, 12, 57).toISOString(), n)).toBe('3 分钟前')
    expect(ago(new Date(2026, 11, 3, 10, 0).toISOString(), n)).toBe('3 小时前')
    expect(ago(new Date(2026, 11, 1, 8, 5).toISOString(), n)).toBe('12月1日 08:05')
  })
})

describe('电台页：范围切换、最近上墙、自动放行门槛', () => {
  it('切到 7 天显示汇总次数和每天柱状图；表格显示自动放行门槛', async () => {
    at('/station', withAggregates(NOW))
    expect(await screen.findByText(/最近上墙：/)).toBeTruthy()
    expect(screen.getByText('把握 ≥ 70%')).toBeTruthy()
    fireEvent.click(screen.getByRole('tab', { name: '7 天' }))
    expect(screen.getByText(/近 7 天 · 2 种 · 55 次/)).toBeTruthy()
    expect(screen.getByRole('heading', { name: '每天听到多少' })).toBeTruthy()
    const bars = screen.getByRole('img', { name: /最多，上墙/ })
    expect(bars.style.gridTemplateColumns).toBe('repeat(7, 1fr)')        // 7 根柱子铺满，今天在最右
    expect(bars.lastElementChild!.getAttribute('title')).toMatch(/: ?40 次|：40 次/)
    fireEvent.click(screen.getByRole('tab', { name: '全部' }))
    expect(screen.getByText(/全部记录 · 2 种 · 62 次/)).toBeTruthy()
  })
})

describe('边缘校验：汇总字段', () => {
  it('合法的原样保留；hours 不是 24 格、门槛越界 → 拒收', () => {
    const f = withAggregates(NOW)
    const v = validateFeed(f)
    expect(v.ok && v.value.speciesStats?.[0].total).toBe(50)
    expect(v.ok && v.value.dailySpecies?.length).toBe(4)
    expect(v.ok && v.value.speciesAccuracy[0].autoAt).toBe(0.7)
    const badHours = { ...f, speciesStats: [{ ...f.speciesStats![0], hours: [1, 2] }] }
    expect(validateFeed(badHours).ok).toBe(false)
    const badAuto = { ...f, speciesAccuracy: [{ ...f.speciesAccuracy[0], autoAt: 85 }] }
    expect(validateFeed(badAuto).ok).toBe(false)
    const badDay = { ...f, dailySpecies: [{ day: 'today', speciesId: 'pycnonotus-sinensis', count: 1 }] }
    expect(validateFeed(badDay).ok).toBe(false)
  })
})

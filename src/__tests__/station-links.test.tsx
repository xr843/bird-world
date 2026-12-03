/**
 * @vitest-environment jsdom
 *
 * 电台与图鉴互通：首页电台入口、物种页「本站听到过」、电台页「AI 一共识别多少」。
 */
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { App } from '../App'
import { validateFeed } from '../edge/stationFeed'
import { dayKey, speciesHeard, stationSummary, tallyFor, type FeedState } from '../lib/station'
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
  it('物种页：听到过才出现，链到电台页对应卡片', async () => {
    at('/species/pycnonotus-sinensis', sampleFeed(NOW))
    const a = await screen.findByRole('link', { name: /本站窗外电台听到过 2 次 · 最近一次 12月3日 07:40/ })
    expect(a.getAttribute('href')).toBe('/station#det-pycnonotus-sinensis')
  })
  it('电台页说明 AI 一共识别多少、上墙多少', async () => {
    at('/station', withTally(sampleFeed(NOW)))
    expect(await screen.findByText(/AI 今天一共识别 10 条：上墙 2 条，待人工复核 5 条，3 条被判为误报或拿不准/)).toBeTruthy()
  })
})

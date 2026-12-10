/**
 * @vitest-environment jsdom
 */
import { cleanup, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { App } from '../App'
import { dayKey, dayLabel, type FeedState } from '../lib/station'
import { FIXTURE, sampleFeed } from './fixtures'

const NOW = new Date(2026, 10, 29, 12)

afterEach(() => {
  cleanup()
  window.history.pushState(null, '', '/')
})

function renderStation(load: () => Promise<FeedState>) {
  window.history.pushState(null, '', '/station')
  render(<App species={FIXTURE} source="fixture" now={NOW} loadFeed={load} />)
}

describe('监测暂停', () => {
  const END = new Date(2026, 11, 10, 12)
  const LATER = new Date(2027, 0, 20, 12)
  const at = (feedDay: Date, now: Date) => {
    window.history.pushState(null, '', '/station')
    render(<App species={FIXTURE} source="fixture" now={now} loadFeed={async () => ({ status: 'ready', feed: sampleFeed(feedDay) })} />)
  }
  it('停录后：显示暂停与起止日期，默认看全部，不再说「最近上墙」「今天」', async () => {
    at(END, LATER)
    expect(await screen.findByText('监测暂停')).toBeTruthy()
    expect(screen.getByText(/没有录音。这里是 2026 年/).textContent).toMatch(/12\s*月\s*3\s*日至\s*12\s*月\s*10\s*日/)
    expect(screen.getByRole('tab', { name: '全部' }).getAttribute('aria-selected')).toBe('true')
    expect(screen.queryByText(/最近上墙|每分钟自动更新/)).toBeNull()
    screen.getByRole('tab', { name: '最后 7 天' }).click()
    expect(await screen.findByText(/最后 7 天 · \d+ 种/)).toBeTruthy()   // 一个月后也不会变空
    screen.getByRole('tab', { name: '最后一天' }).click()
    expect(await screen.findByRole('region', { name: new RegExp(`^${dayLabel(dayKey(END))}`) })).toBeTruthy()
    expect(screen.queryByText('今天还没有新记录')).toBeNull()
  })
  it('恢复监测、收到新一天的记录 → 暂停提示自动消失', async () => {
    at(LATER, LATER)
    expect(await screen.findByText(/最近上墙/)).toBeTruthy()
    expect(screen.queryByText('监测暂停')).toBeNull()
  })
  it('首页入口也说明暂停', async () => {
    render(<App species={FIXTURE} source="fixture" now={LATER} loadFeed={async () => ({ status: 'ready', feed: sampleFeed(END) })} />)
    expect(await screen.findByText(/窗外电台监测暂停/)).toBeTruthy()
  })
})

describe('电台页', () => {
  it('没有监测站数据 → 诚实的空状态，不显示任何检测卡片', async () => {
    renderStation(async () => ({ status: 'empty' }))
    expect(await screen.findByRole('heading', { name: '尚未接入监测站' })).toBeTruthy()
    expect(screen.queryByText('人工确认')).toBeNull()
    expect(screen.getByText(/为什么只展示复核过的记录/)).toBeTruthy()
  })

  it('真实 fetch 拿到 HTML 回落页时也走空状态', async () => {
    const orig = globalThis.fetch
    globalThis.fetch = (async () => new Response('<!doctype html>')) as typeof fetch
    try {
      window.history.pushState(null, '', '/station')
      render(<App species={FIXTURE} source="fixture" now={NOW} />)
      expect(await screen.findByRole('heading', { name: '尚未接入监测站' })).toBeTruthy()
    } finally {
      globalThis.fetch = orig
    }
  })

  it('有数据：按物种合并，计数、时间范围、徽章计数与白话复核结果', async () => {
    renderStation(async () => ({ status: 'ready', feed: sampleFeed(NOW) }))
    const today = await screen.findByRole('region', { name: /^今天/ })
    const card = within(today).getByRole('link', { name: /白头鹎，听到 2 次/ })
    expect(card.getAttribute('href')).toBe('/species/pycnonotus-sinensis')
    expect(card.textContent).toContain('听到 2 次 · 07:12–07:40')
    expect(card.textContent).toContain('AI 把握最高 93%')
    expect(within(card).getByText('人工确认 1')).toBeTruthy()
    expect(within(card).getByText('自动放行 1')).toBeTruthy()
    expect(within(card).getByText('人工核对 25 条，23 条正确')).toBeTruthy()
    // 逐条记录可展开
    const more = within(today).getByText('逐条记录')
    expect(more.closest('details')!.querySelectorAll('li')).toHaveLength(2)
    // 今天有记录：不出现「今天还没有新记录」
    expect(screen.queryByText('今天还没有新记录')).toBeNull()

    // 更早的一天用日期作标题
    const earlier = screen.getByRole('region', { name: new RegExp(`^${dayLabel(dayKey(new Date(NOW.getTime() - 2 * 864e5)))}`) })
    expect(within(earlier).getByText('红头穗鹛')).toBeTruthy()
    expect(within(earlier).getByText(/Cyanoderma ruficeps · 图鉴未收/)).toBeTruthy()
    expect(within(earlier).queryByRole('link', { name: /红头穗鹛/ })).toBeNull()
    // 乌鸫没有复核数据：什么都不显示（不再重复「尚无复核数据」）
    expect(screen.queryByText('尚无复核数据')).toBeNull()

    // 总览墙链接到下面的卡片
    const ov = screen.getByRole('region', { name: /^听见的鸟/ })
    expect(within(ov).getByRole('link', { name: /白头鹎/ }).getAttribute('href')).toBe('#det-pycnonotus-sinensis')
    expect(document.getElementById('det-pycnonotus-sinensis')).not.toBeNull()

    // 复核表：核对条数多的在前；图鉴外的行写中文名 + 学名 + 图鉴未收
    expect(screen.getByRole('heading', { name: '各物种复核结果' })).toBeTruthy()
    const rows = within(screen.getByRole('table')).getAllByRole('row').slice(1)
    expect(rows.map((r) => r.querySelector('th')!.textContent)).toEqual(['白头鹎', '红头穗鹛 Cyanoderma ruficeps · 图鉴未收', '乌鸫'])
    expect(screen.queryByText(/不代表模型的真实准确率/)).toBeNull()
    expect(document.querySelector('.station-meta')!.textContent).toContain('测试站 · 示例市 · 识别模型 BirdNET 3.0')
  })

  it('今天没有记录（真实数据）：不出现空的「今天」块，最近一天排在最前并提示', async () => {
    const feed = sampleFeed(NOW)
    const old = { ...feed, detections: feed.detections.filter((d) => dayKey(new Date(d.time)) !== dayKey(NOW)) }
    renderStation(async () => ({ status: 'ready', feed: old }))
    await screen.findByRole('region', { name: /^听见的鸟/ })
    expect(screen.queryByRole('region', { name: /^今天/ })).toBeNull()
    expect(screen.getByText('今天还没有新记录')).toBeTruthy()
    const label = dayLabel(dayKey(new Date(NOW.getTime() - 2 * 864e5)))
    expect(screen.getByRole('region', { name: new RegExp(`^${label}`) })).toBeTruthy()
  })

  it('演示数据：日期标题写「演示日」，不提示「今天还没有新记录」', async () => {
    const feed = sampleFeed(NOW)
    const old = { ...feed, station: { ...feed.station, demo: true }, detections: feed.detections.filter((d) => dayKey(new Date(d.time)) !== dayKey(NOW)) }
    renderStation(async () => ({ status: 'ready', feed: old }))
    const label = dayLabel(dayKey(new Date(NOW.getTime() - 2 * 864e5)))
    expect(await screen.findByRole('region', { name: new RegExp(`^演示日 · ${label}`) })).toBeTruthy()
    expect(screen.queryByText('今天还没有新记录')).toBeNull()
    expect(screen.getByText(/真实监测站正在搭建/)).toBeTruthy()
    expect(screen.getByText(/（模拟）人工核对 2 条，1 条正确/)).toBeTruthy()
  })

  it('演示模式：复核表标「模拟」并注明不代表真实准确率', async () => {
    const feed = sampleFeed(NOW)
    renderStation(async () => ({ status: 'ready', feed: { ...feed, station: { ...feed.station, demo: true } } }))
    expect(await screen.findByText(/不代表模型的真实准确率/)).toBeTruthy()
    expect(screen.getByRole('heading', { name: '各物种复核结果（模拟）' })).toBeTruthy()
  })

  it('「一天中什么时候最热闹」的文字说明与峰值一致', async () => {
    renderStation(async () => ({ status: 'ready', feed: sampleFeed(NOW) }))
    const chart = await screen.findByRole('img', { name: /最热闹/ })
    expect(chart.getAttribute('aria-label')).toBe('7 点到 8 点最热闹，听到 2 次（全天 2 次）。')
    expect(chart.querySelectorAll('.is-peak')).toHaveLength(1)
  })

  it('「为什么只展示复核过的记录」默认收起', async () => {
    renderStation(async () => ({ status: 'ready', feed: sampleFeed(NOW) }))
    const sum = await screen.findByText('为什么只展示复核过的记录？')
    expect(sum.closest('details')!.open).toBe(false)
    expect(sum.closest('details')!.textContent).toContain('83%')
  })

  it('演示数据：demo 字段或站名含「演示」都显示醒目提示', async () => {
    const feed = sampleFeed(NOW)
    renderStation(async () => ({ status: 'ready', feed: { ...feed, station: { ...feed.station, demo: true } } }))
    expect((await screen.findByText('演示数据')).closest('[role="note"]')!.textContent).toContain('不是真实窗外记录')
    cleanup()
    renderStation(async () => ({ status: 'ready', feed: { ...feed, station: { ...feed.station, name: 'bird-world 演示站' } } }))
    expect(await screen.findByText('演示数据')).toBeTruthy()
  })

  it('真实数据不显示演示提示', async () => {
    renderStation(async () => ({ status: 'ready', feed: sampleFeed(NOW) }))
    await screen.findByRole('region', { name: /^今天/ })
    expect(screen.queryByText('演示数据')).toBeNull()
  })

  it('加载中有状态提示', async () => {
    let resolve!: (s: FeedState) => void
    renderStation(() => new Promise((r) => (resolve = r)))
    expect(screen.getByText(/正在读取监测站数据/)).toBeTruthy()
    resolve({ status: 'empty' })
    await waitFor(() => expect(screen.getByRole('heading', { name: '尚未接入监测站' })).toBeTruthy())
  })
})

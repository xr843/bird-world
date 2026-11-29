/**
 * @vitest-environment jsdom
 */
import { cleanup, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { App } from '../App'
import type { FeedState } from '../lib/station'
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

  it('有数据：今天 / 近期分组，徽章与实测正确率', async () => {
    renderStation(async () => ({ status: 'ready', feed: sampleFeed(NOW) }))
    const today = await screen.findByRole('region', { name: /今天/ })
    const card = within(today).getByRole('link', { name: /白头鹎/ })
    expect(card.getAttribute('href')).toBe('/species/pycnonotus-sinensis')
    expect(within(card).getByText('高置信自动放行')).toBeTruthy()
    expect(within(card).getByText('实测正确率 92%（n=25）')).toBeTruthy()

    const recent = screen.getByRole('region', { name: /近期/ })
    expect(within(recent).getAllByText('人工确认')).toHaveLength(2)
    // 乌鸫 0/0、图鉴外物种无记录：都显示「尚无复核数据」而不是 0%
    expect(within(recent).getAllByText('尚无复核数据', { selector: '.det__acc' })).toHaveLength(2)
    // 图鉴里没有的物种：显示学名，不生成死链
    expect(within(recent).getByText('Avis ignota')).toBeTruthy()
    expect(within(recent).getByText('图鉴未收录的物种')).toBeTruthy()
    expect(screen.getByText(/测试站 · 上海/)).toBeTruthy()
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
    await screen.findByRole('region', { name: /今天/ })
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

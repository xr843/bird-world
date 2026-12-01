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

  it('有数据：按物种合并，计数、时间范围、徽章计数与实测正确率', async () => {
    renderStation(async () => ({ status: 'ready', feed: sampleFeed(NOW) }))
    const today = await screen.findByRole('region', { name: /今天/ })
    const card = within(today).getByRole('link', { name: /白头鹎，听到 2 次/ })
    expect(card.getAttribute('href')).toBe('/species/pycnonotus-sinensis')
    expect(card.textContent).toContain('听到 2 次 · 07:12–07:40 · 最高置信 93%')
    expect(within(card).getByText('人工确认 1')).toBeTruthy()
    expect(within(card).getByText('自动放行 1')).toBeTruthy()
    expect(within(card).getByText('实测正确率 92%（n=25）')).toBeTruthy()
    // 逐条记录可展开
    const more = within(today).getByText('逐条记录')
    expect(more.closest('details')!.querySelectorAll('li')).toHaveLength(2)

    const recent = screen.getByRole('region', { name: /近期/ })
    // 图鉴外物种：feed 中文名 + 学名 + 图鉴未收，不生成死链
    expect(within(recent).getByText('红头穗鹛')).toBeTruthy()
    expect(within(recent).getByText(/Cyanoderma ruficeps · 图鉴未收/)).toBeTruthy()
    expect(within(recent).queryByRole('link', { name: /红头穗鹛/ })).toBeNull()
    expect(screen.getByText(/测试站 · 示例市/)).toBeTruthy()

    // 正确率表：图鉴外的行显示中文名 + 学名 + 图鉴未收
    const table = screen.getByRole('table')
    expect(within(table).getByText('红头穗鹛')).toBeTruthy()
    expect(screen.queryByText(/不代表模型的真实准确率/)).toBeNull()
  })

  it('演示模式：正确率表注明是模拟复核', async () => {
    const feed = sampleFeed(NOW)
    renderStation(async () => ({ status: 'ready', feed: { ...feed, station: { ...feed.station, demo: true } } }))
    expect(await screen.findByText(/不代表模型的真实准确率/)).toBeTruthy()
    expect(screen.getByRole('columnheader', { name: '模拟正确率' })).toBeTruthy()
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

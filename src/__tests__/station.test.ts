import { describe, expect, it, vi } from 'vitest'
import { accuracy, dayKey, formatAccuracy, loadFeed } from '../lib/station'
import { sampleFeed } from './fixtures'

describe('实测正确率', () => {
  it('确认 / (确认 + 否决)', () => {
    expect(accuracy(23, 2)).toBeCloseTo(0.92)
    expect(formatAccuracy(23, 2)).toBe('实测正确率 92%（n=25）')
  })
  it('没有复核数据时不显示 0%', () => {
    expect(accuracy(0, 0)).toBeNull()
    expect(formatAccuracy(0, 0)).toBe('尚无复核数据')
  })
  it('全被否决是 0%，不是「无数据」', () => {
    expect(formatAccuracy(0, 4)).toBe('实测正确率 0%（n=4）')
  })
})

function res(body: string, status = 200) {
  return new Response(body, { status })
}

describe('loadFeed：拿不到真数据一律 empty', () => {
  it('404', async () => {
    expect(await loadFeed(vi.fn(async () => res('not found', 404)))).toEqual({ status: 'empty' })
  })
  it('200 但返回 index.html（Pages / Vite 的 SPA 回落）', async () => {
    const f = vi.fn(async () => res('<!doctype html><html></html>'))
    expect(await loadFeed(f)).toEqual({ status: 'empty' })
  })
  it('JSON 结构不对', async () => {
    expect(await loadFeed(vi.fn(async () => res('{"hello":1}')))).toEqual({ status: 'empty' })
  })
  it('JSON 损坏', async () => {
    expect(await loadFeed(vi.fn(async () => res('{"station":')))).toEqual({ status: 'empty' })
  })
  it('网络错误', async () => {
    expect(await loadFeed(vi.fn(async () => Promise.reject(new Error('offline'))))).toEqual({ status: 'empty' })
  })
  it('合法数据 → ready', async () => {
    const feed = sampleFeed(new Date())
    const r = await loadFeed(vi.fn(async () => res(JSON.stringify(feed))))
    expect(r.status).toBe('ready')
  })
})

describe('dayKey', () => {
  it('用本地日期', () => {
    expect(dayKey(new Date(2026, 0, 5, 23, 59))).toBe('2026-01-05')
  })
})

import { describe, expect, it, vi } from 'vitest'
import { accuracy, dayKey, dayTitle, daysOf, displayName, formatAccuracy, groupDetections, hourHistogram, loadFeed, reviewText, shortModel, sizeTier, sortAccuracy } from '../lib/station'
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

describe('groupDetections', () => {
  const d = (id: string, time: string, review: 'confirmed' | 'auto' | 'agree', c = 0.8) => ({ speciesId: id, sci: id, time, confidence: c, review })
  it('同种同日合并，组间按最后听到倒序，计数与最高置信正确', () => {
    const g = groupDetections([
      d('a', '2026-11-29T08:00:00+08:00', 'auto', 0.6),
      d('b', '2026-11-29T09:00:00+08:00', 'confirmed'),
      d('a', '2026-11-29T10:00:00+08:00', 'confirmed', 0.9),
      d('a', '2026-11-28T10:00:00+08:00', 'auto'),
      d('b', '2026-11-29T07:00:00+08:00', 'agree', 0.65),
    ])
    expect(g.map((x) => x.speciesId)).toEqual(['a', 'b', 'a'])
    expect(g[0].items).toHaveLength(2)
    expect(g[0]).toMatchObject({ confirmed: 1, auto: 1, agree: 0, maxConfidence: 0.9, first: '2026-11-29T08:00:00+08:00', last: '2026-11-29T10:00:00+08:00' })
    expect(g[1]).toMatchObject({ confirmed: 1, auto: 0, agree: 1 })
  })
  it('显示名：图鉴名 > feed 中文名 > 学名', () => {
    expect(displayName('白头鹎', '白头翁', 'P s')).toBe('白头鹎')
    expect(displayName(undefined, '红头穗鹛', 'C r')).toBe('红头穗鹛')
    expect(displayName(undefined, undefined, 'C r')).toBe('C r')
  })
})

describe('电台页的纯函数', () => {
  const g = (id: string, day: string, n: number) => ({ key: `${id}|${day}`, speciesId: id, sci: id, day, items: Array(n).fill({}), first: '', last: '', maxConfidence: 0, confirmed: 0, auto: n })
  it('daysOf：按天切分、新的在前、不产生空块', () => {
    const days = daysOf([g('a', '2026-11-28', 1), g('b', '2026-11-29', 2), g('c', '2026-11-29', 3)] as never)
    expect(days.map((d) => [d.day, d.groups.length, d.total])).toEqual([
      ['2026-11-29', 2, 5],
      ['2026-11-28', 1, 1],
    ])
    expect(daysOf([])).toEqual([])
  })
  it('dayTitle：今天 / 日期 / 演示日', () => {
    expect(dayTitle('2026-12-01', '2026-12-01', false)).toBe('今天')
    expect(dayTitle('2026-11-29', '2026-12-01', false)).toBe('11 月 29 日')
    expect(dayTitle('2026-11-29', '2026-12-01', true)).toBe('演示日 · 11 月 29 日')
  })
  it('sizeTier：三档', () => {
    expect([10, 7, 6, 4, 3, 1].map((c) => sizeTier(c, 10))).toEqual(['l', 'l', 'm', 'm', 's', 's'])
    expect(sizeTier(1, 1)).toBe('l')
    expect(sizeTier(0, 0)).toBe('s')
  })
  it('hourHistogram：按本地小时计数，峰值取最多（并列取最早）', () => {
    const at = (h: number, m = 0) => ({ time: new Date(2026, 10, 29, h, m).toISOString() })
    const { counts, peak } = hourHistogram([at(5), at(14), at(14, 30), at(14, 59), at(6), at(6, 1)])
    expect(counts).toHaveLength(24)
    expect(counts[14]).toBe(3)
    expect(counts[6]).toBe(2)
    expect(counts.reduce((a, b) => a + b)).toBe(6)
    expect(peak).toBe(14)
    expect(hourHistogram([at(8), at(7)]).peak).toBe(7)
    expect(hourHistogram([]).peak).toBe(-1)
  })
  it('reviewText：白话，没有复核就不显示，演示加「（模拟）」', () => {
    expect(reviewText(3, 0)).toBe('人工核对 3 条，3 条正确')
    expect(reviewText(1, 2, true)).toBe('（模拟）人工核对 3 条，1 条正确')
    expect(reviewText(0, 0)).toBeNull()
    expect(reviewText(3, 0)).not.toMatch(/n=/)
  })
  it('sortAccuracy：核对条数多的在前，同数按正确率', () => {
    const rows = [
      { id: 'a', confirmed: 1, rejected: 0 },
      { id: 'b', confirmed: 0, rejected: 3 },
      { id: 'c', confirmed: 3, rejected: 0 },
      { id: 'd', confirmed: 0, rejected: 0 },
    ]
    expect(sortAccuracy(rows).map((r) => r.id)).toEqual(['c', 'b', 'a', 'd'])
  })
  it('shortModel：去掉地理模型等细节', () => {
    expect(shortModel('BirdNET+ v3.0.1 + Geomodel v3.0.2 地理过滤（BirdNET-Go）')).toBe('BirdNET+ v3.0.1')
    expect(shortModel('BirdNET 3.0')).toBe('BirdNET 3.0')
  })
})

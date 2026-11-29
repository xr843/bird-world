/**
 * 数据加载与回退：species.json 不在 / 是空数组时必须落回样例，并如实标出来源。
 */
import { describe, expect, it } from 'vitest'
import { existsSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { formatPlateNo, pickSpecies, plateNumber, plateNumberIn, SPECIES, SPECIES_SOURCE } from '../data/load'
import { FIXTURE } from './fixtures'

describe('pickSpecies', () => {
  it('glob 为空（species.json 不存在）→ 样例', () => {
    const r = pickSpecies({}, FIXTURE)
    expect(r.source).toBe('fixture')
    expect(r.species).toBe(FIXTURE)
  })
  it('species.json 是空数组 → 仍用样例，不显示空墙', () => {
    expect(pickSpecies({ './species.json': { default: [] } }, FIXTURE).source).toBe('fixture')
  })
  it('species.json 有数据 → 用管线数据', () => {
    const real = [FIXTURE[0]]
    const r = pickSpecies({ './species.json': { default: real } }, FIXTURE)
    expect(r.source).toBe('pipeline')
    expect(r.species).toBe(real)
  })
  it('结构不对（不是数组）→ 样例', () => {
    expect(pickSpecies({ './species.json': { default: { foo: 1 } } }, FIXTURE).source).toBe('fixture')
  })
})

describe('实际加载结果与文件是否存在一致', () => {
  const realExists = existsSync(fileURLToPath(new URL('../data/species.json', import.meta.url)))
  it('来源标记与磁盘一致', () => {
    // 若 species.json 存在但为空数组，也会回落样例；这里只钉「不存在 ⇒ 一定是样例」
    if (!realExists) expect(SPECIES_SOURCE).toBe('fixture')
    expect(SPECIES.length).toBeGreaterThan(0)
  })
})

describe('数据形状（对当前加载的数据逐条检查）', () => {
  for (const s of [...SPECIES, ...FIXTURE]) {
    it(`${s.id}`, () => {
      expect(s.months).toHaveLength(12)
      expect(s.id).toMatch(/^[a-z0-9-]+$/)
      expect(s.zh.length).toBeGreaterThan(0)
      expect(s.provinces.length).toBeLessThanOrEqual(8)
    })
  }
})

describe('图版编号只给有图的种、连续不跳号', () => {
  it('样例', () => {
    const nos = FIXTURE.map((s) => plateNumberIn(FIXTURE, s.id))
    expect(nos.filter((n) => n !== null)).toEqual([1, 2])
    expect(plateNumberIn(FIXTURE, 'spilopelia-chinensis')).toBeNull()
    expect(formatPlateNo(3)).toBe('图版 03')
    expect(formatPlateNo(null)).toBe('')
  })
  it('当前数据', () => {
    const nos = SPECIES.filter((s) => s.plate).map((s) => plateNumber(s.id))
    expect(nos).toEqual(nos.map((_, i) => i + 1))
  })
})

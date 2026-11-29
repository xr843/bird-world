import { describe, expect, it } from 'vitest'
import { familiesOf, filterSpecies, isCommonInMonth, matchesQuery } from '../lib/filter'
import { FIXTURE } from './fixtures'

const byId = (id: string) => FIXTURE.find((s) => s.id === id)!
const NOV = 10
const JUN = 5

describe('本月常见', () => {
  it('冬候鸟黄腰柳莺：十一月常见、六月不常见', () => {
    expect(isCommonInMonth(byId('phylloscopus-proregulus'), NOV)).toBe(true)
    expect(isCommonInMonth(byId('phylloscopus-proregulus'), JUN)).toBe(false)
  })
  it('留鸟白头鹎全年常见', () => {
    for (let m = 0; m < 12; m++) expect(isCommonInMonth(byId('pycnonotus-sinensis'), m)).toBe(true)
  })
  it('全年零记录 → 不算常见', () => {
    expect(isCommonInMonth({ ...byId('pycnonotus-sinensis'), months: Array(12).fill(0) }, 0)).toBe(false)
  })
})

describe('搜索', () => {
  it('中文名子串', () => expect(matchesQuery(byId('pycnonotus-sinensis'), '头鹎')).toBe(true))
  it('学名不分大小写', () => expect(matchesQuery(byId('turdus-mandarinus'), 'TURDUS')).toBe(true))
  it('英文名', () => expect(matchesQuery(byId('spilopelia-chinensis'), 'spotted')).toBe(true))
  it('前后空格忽略', () => expect(matchesQuery(byId('turdus-mandarinus'), '  乌鸫 ')).toBe(true))
  it('不匹配', () => expect(matchesQuery(byId('turdus-mandarinus'), '麻雀')).toBe(false))
  it('空查询匹配全部', () => expect(matchesQuery(byId('turdus-mandarinus'), '')).toBe(true))
})

describe('组合筛选', () => {
  it('科 + 本月', () => {
    const r = filterSpecies(FIXTURE, { query: '', family: 'Phylloscopidae', thisMonth: true }, JUN)
    expect(r).toHaveLength(0)
    const r2 = filterSpecies(FIXTURE, { query: '', family: 'Phylloscopidae', thisMonth: true }, NOV)
    expect(r2.map((s) => s.id)).toEqual(['phylloscopus-proregulus'])
  })
  it('科列表带计数、保持出现顺序', () => {
    const f = familiesOf(FIXTURE)
    expect(f[0]).toEqual({ sci: 'Pycnonotidae', zh: '鹎科', count: 1 })
    expect(f).toHaveLength(4)
  })
})

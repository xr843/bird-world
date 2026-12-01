/**
 * @vitest-environment jsdom
 *
 * 关于页的来源声明必须和数据一致。曾经写成「名称与分类以《中国鸟类分类与分布名录》（郑光美）为准」，
 * 而实际中文名来自 iNaturalist zh-CN —— 页面文字凭印象写，数据里一条都对不上。
 */
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { AboutPage, zhSourceCounts } from '../pages/AboutPage'
import { SPECIES, SPECIES_SOURCE } from '../data/load'
import { FIXTURE } from './fixtures'

afterEach(cleanup)

describe.each([
  ['当前数据', SPECIES],
  ['样例', FIXTURE],
] as const)('%s', (_l, list) => {
  it('只有 species.json 的 zhSource 真提到郑光美 / 中国鸟类分类与分布名录 时，页面才可以这么说', () => {
    const { container } = render(<AboutPage source={SPECIES_SOURCE} species={list as never} />)
    const text = container.textContent ?? ''
    for (const claim of ['郑光美', '中国鸟类分类与分布名录']) {
      const inData = list.some((s) => s.zhSource.includes(claim))
      if (!inData) expect(text).not.toContain(claim)
    }
  })

  it('列出的来源与物种数来自数据本身', () => {
    const { container } = render(<AboutPage source={SPECIES_SOURCE} species={list as never} />)
    for (const [src, n] of zhSourceCounts(list as never)) {
      expect(container.textContent).toContain(`${src} ${n} 种`)
    }
  })
})

it('链到中文名交叉核对报告', () => {
  render(<AboutPage source="pipeline" species={FIXTURE} />)
  expect(screen.getByRole('link', { name: /比对报告/ }).getAttribute('href')).toMatch(
    /pipeline\/reports\/name_crosscheck\.md$/,
  )
})

describe('关于页的数字与来源', () => {
  it('统计数字都从数据里算，且不把 GBIF 写成季节数据的来源', async () => {
    const { aboutStats } = await import('../pages/AboutPage')
    const { render } = await import('@testing-library/react')
    const list = (await import('../data/species.json')).default as never
    const st = aboutStats(list)
    expect(st.total).toBeGreaterThan(0)
    expect(st.plates).toBeLessThanOrEqual(st.total)
    const { container } = render(<AboutPage source="pipeline" species={list} />)
    const text = container.textContent ?? ''
    expect(text).toContain(`${st.plates} 种配有`)
    expect(text).toContain(`${st.recordings} 段录音`)
    expect(text).not.toMatch(/GBIF/)
    expect(text).toContain('83%')
  })
})

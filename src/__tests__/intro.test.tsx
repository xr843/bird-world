/**
 * @vitest-environment jsdom
 */
import { cleanup, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { SpeciesPage } from '../pages/SpeciesPage'
import { INTRO_DISCLAIMER, numberSources } from '../components/Intro'
import { SPECIES } from '../data/load'
import { FIXTURE } from './fixtures'

afterEach(cleanup)

const withIntro = FIXTURE.find((s) => s.intro)!

describe('简介与出处', () => {
  it('出处按正文首次引用的顺序编号', () => {
    // 句1 引 sources[1]，句2 引 sources[0]、[1]，句3 引 [2] → [1] 是第 1 号，[0] 是第 2 号
    const { order, numberOf } = numberSources(withIntro.intro!)
    expect(order).toEqual([1, 0, 2])
    expect(numberOf.get(1)).toBe(1)
    expect(numberOf.get(0)).toBe(2)
  })

  it('正文上标链接到对应编号的出处条目', () => {
    render(<SpeciesPage species={withIntro} monthIndex={10} />)
    const sec = screen.getByRole('region', { name: '简介' })
    const cites = within(sec).getAllByRole('link', { name: /^出处 \d+$/ })
    expect(cites.map((a) => a.textContent)).toEqual(['[1]', '[1]', '[2]', '[3]'])
    for (const a of cites) {
      const target = document.getElementById(a.getAttribute('href')!.slice(1))
      expect(target).not.toBeNull()
      expect((target as HTMLLIElement).value).toBe(Number(a.textContent!.replace(/\D/g, '')))
    }
    expect(within(sec).getByText(INTRO_DISCLAIMER)).toBeTruthy()
    // 出处条目带标题链接和许可
    const first = document.getElementById(cites[0].getAttribute('href')!.slice(1))!
    expect(first.textContent).toContain('iNaturalist：Light-vented Bulbul')
    expect(document.getElementById(cites[1].getAttribute('href')!.slice(1))).toBe(first)
    expect(sec.textContent).toContain('CC BY-SA 4.0')
  })

  it('没有 intro → 不渲染简介区块', () => {
    render(<SpeciesPage species={FIXTURE.find((s) => !s.intro)!} monthIndex={10} />)
    expect(screen.queryByRole('region', { name: '简介' })).toBeNull()
    expect(screen.queryByText(INTRO_DISCLAIMER)).toBeNull()
  })

  it('当前数据：每个 sourceId 都能解析到出处', () => {
    for (const s of [...SPECIES, ...FIXTURE]) {
      if (!s.intro) continue
      for (const t of s.intro.sentences) {
        expect(t.sourceIds.length, `${s.id}: ${t.text}`).toBeGreaterThan(0)
        for (const id of t.sourceIds) expect(s.intro.sources[id], `${s.id} sourceId ${id}`).toBeDefined()
      }
    }
  })
})

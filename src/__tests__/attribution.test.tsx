/**
 * @vitest-environment jsdom
 *
 * 署名闸门：每一张插图、每一段录音都必须带完整署名与可点开的出处链接。
 * 对样例数据和当前实际加载的数据（管线产出后即为真数据）各跑一遍。
 */
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { SpeciesPage } from '../pages/SpeciesPage'
import { Home } from '../pages/Home'
import { SPECIES } from '../data/load'
import { licenseInfo } from '../lib/license'
import { MONTH_CAVEAT } from '../components/MonthChart'
import { FIXTURE } from './fixtures'

afterEach(cleanup)

const sets = [
  ['样例', FIXTURE],
  ['当前数据', SPECIES],
] as const

describe.each(sets)('%s', (_label, list) => {
  for (const s of list) {
    it(`${s.zh} 的插图与录音署名齐全`, () => {
      render(<SpeciesPage species={s} monthIndex={10} />)
      if (s.plate) {
        const credit = screen.getByTestId('plate-credit')
        expect(credit.textContent).toContain(s.plate.artist)
        expect(credit.textContent).toContain(s.plate.work)
        expect(credit.textContent).toContain(licenseInfo(s.plate.license).label)
        if (s.plate.via) expect(credit.textContent).toContain(s.plate.via)
        const src = within(credit).getByRole('link', { name: /查看原始出处/ })
        expect(src.getAttribute('href')).toBe(s.plate.sourceUrl)
      } else {
        expect(screen.getByRole('img', { name: `${s.zh}：暂无插图` })).toBeTruthy()
      }
      const credits = screen.queryAllByTestId('recording-credit')
      expect(credits).toHaveLength(s.recordings.length)
      s.recordings.forEach((r, i) => {
        expect(credits[i].textContent).toContain(r.author)
        expect(credits[i].textContent).toContain(licenseInfo(r.license).label)
        expect(within(credits[i]).getByRole('link', { name: /原观察/ }).getAttribute('href')).toBe(r.sourceUrl)
      })
      const ai = screen.queryAllByText(/^AI 核对：BirdNET 3\.0 认出本种 \d+%$/)
      expect(ai).toHaveLength(s.recordings.filter((r) => typeof r.modelConfidence === 'number').length)
      expect(screen.getByText(new RegExp(MONTH_CAVEAT))).toBeTruthy()
      expect(
        screen.getByRole('link', { name: /在 iNaturalist 查看本种/ }).getAttribute('href'),
      ).toBe(`https://www.inaturalist.org/taxa/${s.inatTaxonId}`)
    })
  }

  it('图鉴墙上每张插图旁都有简短署名', () => {
    render(
      <Home species={list as never} filters={{ query: '', family: '', thisMonth: false }} setFilters={() => {}} monthIndex={10} />,
    )
    expect(screen.queryAllByTestId('plate-credit')).toHaveLength(list.filter((s) => s.plate).length)
  })
})

describe('录音播放器', () => {
  it('不预加载音频；点播放后按钮切到「暂停」，播放头出现', async () => {
    const s = FIXTURE.find((x) => x.recordings.length > 0)!
    const play = vi
      .spyOn(HTMLMediaElement.prototype, 'play')
      .mockImplementation(function (this: HTMLMediaElement) {
        this.dispatchEvent(new Event('play'))
        return Promise.resolve()
      })
    vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
    const { container } = render(<SpeciesPage species={s} monthIndex={10} />)
    container.querySelectorAll('audio').forEach((a) => expect(a.getAttribute('preload')).toBe('none'))
    const btn = screen.getByRole('button', { name: `播放${s.zh}鸣声 1` })
    fireEvent.click(btn)
    await screen.findByRole('button', { name: `暂停${s.zh}鸣声 1` })
    expect(play).toHaveBeenCalled()
    expect(container.querySelector('.rec__head')?.hasAttribute('hidden')).toBe(false)
    vi.restoreAllMocks()
  })
})

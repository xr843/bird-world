/**
 * @vitest-environment jsdom
 *
 * 图鉴墙的筛选交互（真点按钮、真输入），以及无插图物种的排印卡。
 */
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { App } from '../App'
import { FIXTURE } from './fixtures'

afterEach(() => {
  cleanup()
  window.history.pushState(null, '', '/')
})

function renderAt(now: Date) {
  window.history.pushState(null, '', '/')
  render(<App species={FIXTURE} source="fixture" now={now} />)
  return document.querySelector('main') as HTMLElement
}

/** 图鉴墙上（两组合计）按显示顺序的物种名 */
const names = (_?: unknown) =>
  [...document.querySelectorAll('main .wall a')].map((a) => a.getAttribute('aria-label')!.split('，')[0])

describe('图鉴墙筛选', () => {
  it('默认展示全部', () => {
    expect(names(renderAt(new Date(2026, 5, 1)))).toHaveLength(FIXTURE.length)
  })

  it('「本月常见」在六月去掉冬候鸟黄腰柳莺', () => {
    renderAt(new Date(2026, 5, 1))
    const btn = screen.getByRole('button', { name: /本月常见/ })
    expect(btn.textContent).toContain('六月')
    fireEvent.click(btn)
    expect(btn.getAttribute('aria-pressed')).toBe('true')
    expect(names()).not.toContain('黄腰柳莺')
    expect(screen.getByRole('status').textContent).toBe(`筛出 ${FIXTURE.length - 1} 种`)
  })

  it('搜索学名', () => {
    renderAt(new Date(2026, 10, 1))
    fireEvent.change(screen.getByLabelText('搜索'), { target: { value: 'turdus' } })
    expect(names()).toEqual(['乌鸫'])
  })

  it('按科筛选 + 清除', () => {
    renderAt(new Date(2026, 10, 1))
    fireEvent.change(screen.getByLabelText('科'), { target: { value: 'Columbidae' } })
    expect(names()).toEqual(['珠颈斑鸠'])
    fireEvent.click(screen.getByRole('button', { name: '清除筛选' }))
    expect(names()).toHaveLength(FIXTURE.length)
  })

  it('无结果时给出提示', () => {
    renderAt(new Date(2026, 10, 1))
    fireEvent.change(screen.getByLabelText('搜索'), { target: { value: '不存在的鸟' } })
    expect(screen.getByText(/没有符合条件的鸟/)).toBeTruthy()
  })

  it('无插图物种显示「暂无插图」排印卡，不出现 <img>', () => {
    renderAt(new Date(2026, 10, 1))
    const card = screen.getByRole('link', { name: /珠颈斑鸠/ })
    expect(within(card).getByRole('img', { name: '珠颈斑鸠：暂无插图' })).toBeTruthy()
    expect(card.querySelector('img')).toBeNull()
  })

  it('插图文件载入失败 → 退回排印卡', () => {
    renderAt(new Date(2026, 10, 1))
    const card = screen.getByRole('link', { name: /白头鹎/ })
    fireEvent.error(card.querySelector('img')!)
    expect(within(card).getByRole('img', { name: '白头鹎：插图未能载入' })).toBeTruthy()
  })

  it('有图的在前，无图的集中在「暂无插图」组', () => {
    renderAt(new Date(2026, 10, 1))
    const plated = screen.getByRole('list', { name: '有插图的物种' })
    const unplated = screen.getByRole('list', { name: '暂无插图的物种' })
    expect(within(plated).getAllByRole('link')).toHaveLength(FIXTURE.filter((s) => s.plate).length)
    expect(within(unplated).getAllByRole('link')).toHaveLength(FIXTURE.filter((s) => !s.plate).length)
    expect(screen.getByRole('heading', { name: /暂无插图/ }).textContent).toContain(`${FIXTURE.filter((s) => !s.plate).length} 种`)
  })

  it('插图懒加载', () => {
    renderAt(new Date(2026, 10, 1))
    const imgs = document.querySelectorAll('main .wall img')
    expect(imgs.length).toBeGreaterThan(0)
    imgs.forEach((i) => expect(i.getAttribute('loading')).toBe('lazy'))
  })
})

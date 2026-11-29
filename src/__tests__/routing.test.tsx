/**
 * @vitest-environment jsdom
 *
 * 路由：深链直达、站内跳转、未知地址、焦点移到新页面标题。
 */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { App } from '../App'
import { parseRoute } from '../router'
import type { FeedState } from '../lib/station'
import { FIXTURE } from './fixtures'

const NOV = new Date(2026, 10, 15, 9)
const emptyFeed = async (): Promise<FeedState> => ({ status: 'empty' })

function at(path: string) {
  window.history.pushState(null, '', path)
  return render(<App species={FIXTURE} source="fixture" now={NOV} loadFeed={emptyFeed} />)
}

afterEach(() => {
  cleanup()
  window.history.pushState(null, '', '/')
})

describe('parseRoute', () => {
  it.each([
    ['/', 'home'],
    ['/station', 'station'],
    ['/station/', 'station'],
    ['/about', 'about'],
    ['/species/pycnonotus-sinensis', 'species'],
    ['/species/Bad_ID', 'notFound'],
    ['/nope', 'notFound'],
  ])('%s → %s', (p, name) => {
    expect(parseRoute(p).name).toBe(name)
  })
})

describe('App 路由', () => {
  it('深链直达物种页（刷新也一样：初始路径即渲染）', () => {
    at('/species/turdus-mandarinus')
    expect(screen.getByRole('heading', { level: 1, name: '乌鸫' })).toBeTruthy()
    expect(document.title).toContain('乌鸫')
  })

  it('从图鉴墙点进物种页，再用导航回到图鉴', () => {
    at('/')
    fireEvent.click(screen.getByRole('link', { name: /白头鹎/ }))
    expect(window.location.pathname).toBe('/species/pycnonotus-sinensis')
    const h1 = screen.getByRole('heading', { level: 1, name: '白头鹎' })
    expect(document.activeElement).toBe(h1)
    fireEvent.click(screen.getByRole('link', { name: '图鉴' }))
    expect(screen.getByRole('heading', { level: 1, name: '中国常见鸟' })).toBeTruthy()
  })

  it('浏览器后退（popstate）', () => {
    at('/')
    fireEvent.click(screen.getByRole('link', { name: '关于' }))
    expect(screen.getByRole('heading', { level: 1, name: '关于这座图鉴' })).toBeTruthy()
    act(() => {
      window.history.pushState(null, '', '/')
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    expect(screen.getByRole('heading', { level: 1, name: '中国常见鸟' })).toBeTruthy()
  })

  it('Ctrl+点击不拦截（留给浏览器开新标签）', () => {
    at('/')
    fireEvent.click(screen.getByRole('link', { name: /乌鸫/ }), { ctrlKey: true })
    expect(window.location.pathname).toBe('/')
  })

  it('未知物种 → 未找到', () => {
    at('/species/no-such-bird')
    expect(screen.getByRole('heading', { level: 1, name: /没找到这种鸟/ })).toBeTruthy()
  })

  it('当前页在导航里标 aria-current', () => {
    at('/about')
    expect(screen.getByRole('link', { name: '关于' }).getAttribute('aria-current')).toBe('page')
  })

  it('样例数据时显示提示条', () => {
    at('/')
    expect(screen.getByRole('note').textContent).toContain('样例数据')
  })
})

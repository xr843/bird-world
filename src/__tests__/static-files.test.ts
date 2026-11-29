/**
 * 静态文件的约束：CSP 友好（无内联脚本）、首屏不被外部字体阻塞、SPA 回落不吞掉数据文件。
 */
import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const read = (p: string) => readFileSync(fileURLToPath(new URL(`../../${p}`, import.meta.url)), 'utf8')
const html = read('index.html').replace(/<!--[\s\S]*?-->/g, '')

describe('index.html', () => {
  it('没有内联脚本', () => {
    const scripts = [...html.matchAll(/<script([^>]*)>([\s\S]*?)<\/script>/g)]
    expect(scripts.length).toBeGreaterThan(0)
    for (const [, attrs, body] of scripts) {
      expect(attrs).toMatch(/src=/)
      expect(body.trim()).toBe('')
    }
    expect(html).not.toMatch(/\son[a-z]+=/i)
  })
  it('不加载外部样式表或字体', () => {
    expect(html).not.toMatch(/fonts\.googleapis|fonts\.gstatic/)
    const links = [...html.matchAll(/<link[^>]*rel="stylesheet"[^>]*>/g)]
    expect(links).toHaveLength(0)
  })
})

describe('_headers', () => {
  const h = read('public/_headers')
  const csp = /Content-Security-Policy:\s*(.+)/.exec(h)![1]
  it('script-src 只允许同源', () => {
    expect(/script-src ([^;]+)/.exec(csp)![1].trim()).toBe("'self'")
  })
  it('媒体与数据只走同源', () => {
    expect(csp).toMatch(/media-src 'self'/)
    expect(csp).toMatch(/connect-src 'self'/)
  })
})

describe('_redirects', () => {
  const rules = read('public/_redirects')
    .split('\n')
    .map((l) => l.trim())
    .filter((l) => l && !l.startsWith('#'))
  it('没有 /* 通配回落（会把缺失的 /station/feed.json 改写成首页）', () => {
    expect(rules.some((r) => r.startsWith('/* '))).toBe(false)
  })
  it.each(['/species/*', '/station', '/about'])('%s 回落到首页（目标写 / 而非 /index.html）', (p) => {
    expect(rules.some((r) => r.split(/\s+/)[0] === p && r.split(/\s+/)[1] === '/' && r.endsWith('200'))).toBe(true)
  })
})

/**
 * 配色对比度闸门 —— 直接读 global.css 的 token 算 WCAG 比值（沿用昆虫世界的做法）。
 * 断言的是数字不是印象。改 token 时这里红了，先看是不是真的压线，别顺手调低期望。
 *
 * 小字（<18px）AA 需 4.5:1；非文字指示物（焦点环、柱状图本月柱）需 3:1。
 * 半透明 token 先叠到实际底色上再比。
 */
import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

// 先剥注释：头注释里可能出现 `:root` 字样，用 indexOf 会命中注释
const css = readFileSync(fileURLToPath(new URL('../global.css', import.meta.url)), 'utf8').replace(
  /\/\*[\s\S]*?\*\//g,
  '',
)
const ROOT = /:root\s*\{([^}]*)\}/.exec(css)![1]

function token(name: string): string {
  const m = new RegExp(`--${name}:\\s*(#[0-9a-fA-F]{6,8});`).exec(ROOT)
  if (!m) throw new Error(`token --${name} 不存在或不是十六进制色`)
  return m[1]
}

const rgb = (hex: string) =>
  [0, 2, 4].map((i) => parseInt(hex.slice(1 + i, 3 + i), 16)) as [number, number, number]
const alpha = (hex: string) => (hex.length === 9 ? parseInt(hex.slice(7, 9), 16) / 255 : 1)

function flatten(fg: string, bg: string): string {
  const a = alpha(fg)
  const f = rgb(fg)
  const b = rgb(bg)
  return '#' + f.map((v, i) => Math.round(a * v + (1 - a) * b[i]).toString(16).padStart(2, '0')).join('')
}

function lum(hex: string): number {
  return rgb(hex)
    .map((v) => v / 255)
    .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
    .reduce((acc, v, i) => acc + [0.2126, 0.7152, 0.0722][i] * v, 0)
}

export function contrast(fg: string, bg: string): number {
  const [a, b] = [lum(fg), lum(bg)]
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)
}

const canvas = token('canvas')
const raise = token('raise')
const tinted = flatten(token('tint'), raise)

const cases: { what: string; fg: string; bg: string; min: number }[] = [
  { what: '正文 --ink / 页面底', fg: token('ink'), bg: canvas, min: 4.5 },
  { what: '正文 --ink / 浮起面', fg: token('ink'), bg: raise, min: 4.5 },
  { what: '次级字 --muted / 页面底', fg: token('muted'), bg: canvas, min: 4.5 },
  { what: '次级字 --muted / 浮起面', fg: token('muted'), bg: raise, min: 4.5 },
  { what: '朱印小字 --seal / 页面底（图版号、导航当前项）', fg: token('seal'), bg: canvas, min: 4.5 },
  { what: '朱印小字 --seal / 浮起面（署名标签）', fg: token('seal'), bg: raise, min: 4.5 },
  { what: '印章字 --on-seal / --seal 实底（徽章「人工确认」）', fg: token('on-seal'), bg: token('seal'), min: 4.5 },
  { what: '徽章「高置信自动放行」--moss / 浮起面', fg: token('moss'), bg: raise, min: 4.5 },
  { what: '选中开关上的字 --ink / 叠了 --tint 的底', fg: token('ink'), bg: tinted, min: 4.5 },
  { what: '选中开关副字 --muted / 叠了 --tint 的底', fg: token('muted'), bg: tinted, min: 4.5 },
  { what: '焦点环 --focus / 页面底', fg: token('focus'), bg: canvas, min: 3 },
  { what: '焦点环 --focus / 浮起面', fg: token('focus'), bg: raise, min: 3 },
  { what: '本月柱 --bar-now / 页面底', fg: token('bar-now'), bg: canvas, min: 3 },
  { what: '其余月份柱 --bar / 柱槽', fg: token('bar'), bg: flatten(token('track'), canvas), min: 3 },
  { what: '跳到正文 --raise / --ink 实底', fg: raise, bg: token('ink'), min: 4.5 },
]

describe('WCAG AA 对比度', () => {
  it.each(cases)('$what ≥ $min', ({ fg, bg, min }) => {
    expect(contrast(fg, bg)).toBeGreaterThanOrEqual(min)
  })
})

describe('闸门自检（放坏值进去必须红）', () => {
  it('浅灰字在纸面上不达标', () => {
    expect(contrast('#a0a0a0', canvas)).toBeLessThan(4.5)
  })
  it('半透明前景按叠加后的实色计算', () => {
    expect(flatten('#00000000', '#ffffff')).toBe('#ffffff')
    expect(flatten('#000000ff', '#ffffff')).toBe('#000000')
  })
})

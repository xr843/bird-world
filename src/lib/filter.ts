import type { Species } from '../data/types'

/**
 * 「本月常见」的判定：本月观察记录数 ≥ 全年月均的一半，且大于 0。
 * 用相对值而不是绝对值 —— 冷门种全年记录少，绝对阈值会把它们一律刷掉；
 * 而柳莺这类冬候鸟，夏季月份远低于月均，会被正确排除。
 */
export function isCommonInMonth(s: Species, monthIndex: number): boolean {
  const total = s.months.reduce((a, b) => a + b, 0)
  if (total <= 0) return false
  const here = s.months[monthIndex] ?? 0
  return here > 0 && here >= total / 12 / 2
}

/** 去掉空白、统一小写；中文不受影响 */
function norm(q: string): string {
  return q.trim().toLowerCase().replace(/\s+/g, ' ')
}

/** 按中文名 / 学名 / 英文名做子串匹配（不做拼音） */
export function matchesQuery(s: Species, query: string): boolean {
  const q = norm(query)
  if (!q) return true
  return [s.zh, s.sci, s.en, s.family.zh, s.family.sci].some((f) => norm(f).includes(q))
}

export interface Filters {
  query: string
  /** 科的学名；空串表示全部 */
  family: string
  thisMonth: boolean
}

export function filterSpecies(list: Species[], f: Filters, monthIndex: number): Species[] {
  return list.filter(
    (s) =>
      matchesQuery(s, f.query) &&
      (!f.family || s.family.sci === f.family) &&
      (!f.thisMonth || isCommonInMonth(s, monthIndex)),
  )
}

/** 列表里出现过的科，按出现顺序，带物种数 */
export function familiesOf(list: Species[]): { sci: string; zh: string; count: number }[] {
  const m = new Map<string, { sci: string; zh: string; count: number }>()
  for (const s of list) {
    const e = m.get(s.family.sci)
    if (e) e.count++
    else m.set(s.family.sci, { sci: s.family.sci, zh: s.family.zh, count: 1 })
  }
  return [...m.values()]
}

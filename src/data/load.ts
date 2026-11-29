/**
 * 物种数据的唯一入口。组件一律从这里拿，不直接 import species.json。
 *
 * species.json 由数据管线（pipeline/）产出，可能还不存在 —— 用 import.meta.glob
 * 探测：文件在就打进包里，不在则 glob 结果为空，落回 __fixtures__ 里的样例数据，
 * 并通过 SPECIES_SOURCE 标明当前用的是样例（页面会显示一条提示，避免把假数据当真）。
 */
import type { Species } from './types'
import fixture from './__fixtures__/species.sample.json'

export type SpeciesSource = 'pipeline' | 'fixture'

/** 从 glob 结果里挑出数据；拆成纯函数便于测试回退逻辑 */
export function pickSpecies(
  globbed: Record<string, unknown>,
  fallback: Species[],
): { species: Species[]; source: SpeciesSource } {
  const mod = Object.values(globbed)[0] as { default?: unknown } | unknown[] | undefined
  const data = Array.isArray(mod) ? mod : (mod as { default?: unknown } | undefined)?.default
  if (Array.isArray(data) && data.length > 0) {
    return { species: data as Species[], source: 'pipeline' }
  }
  return { species: fallback, source: 'fixture' }
}

const globbed = import.meta.glob('./species.json', { eager: true })
const picked = pickSpecies(globbed, fixture as Species[])

/** 按中文名排序会打乱分类顺序；保持管线给出的顺序（通常即名录顺序） */
export const SPECIES: Species[] = picked.species
export const SPECIES_SOURCE: SpeciesSource = picked.source

const BY_ID = new Map(SPECIES.map((s) => [s.id, s]))
export function getSpecies(id: string): Species | undefined {
  return BY_ID.get(id)
}

/**
 * 「图版」编号：只给有插图的种按名录顺序连续编号（从 1 起），无插图返回 null。
 * 按全表下标编号的话，无图的种会在墙上留下 07、09、21… 这样的跳号。
 */
export function plateNumberIn(list: Species[], id: string): number | null {
  const plated = list.filter((s) => s.plate)
  const i = plated.findIndex((s) => s.id === id)
  return i < 0 ? null : i + 1
}
const PLATE_NO = new Map(SPECIES.filter((s) => s.plate).map((s, i) => [s.id, i + 1]))
export function plateNumber(id: string): number | null {
  return PLATE_NO.get(id) ?? null
}
export function formatPlateNo(n: number | null): string {
  return n === null ? '' : `图版 ${String(n).padStart(2, '0')}`
}

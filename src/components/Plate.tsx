import { useState } from 'react'
import type { Plate, Species } from '../data/types'
import { licenseInfo } from '../lib/license'

/** 没有插图（或插图文件载入失败）时的排印卡 —— 绝不用 AI 图顶替 */
export function NoPlate({ species, reason = 'none', large = false }: {
  species: Species
  reason?: 'none' | 'error'
  large?: boolean
}) {
  return (
    <div className={`noplate${large ? ' noplate--large' : ''}`} role="img" aria-label={`${species.zh}：${reason === 'none' ? '暂无插图' : '插图未能载入'}`}>
      <span className="noplate__zh" aria-hidden="true" style={{ ['--n' as string]: species.zh.length }}>
        {species.zh}
      </span>
      <span className="noplate__rule" aria-hidden="true" />
      <span className="noplate__sci" aria-hidden="true">{species.sci}</span>
      <span className="noplate__note" aria-hidden="true">{reason === 'none' ? '暂无插图' : '插图未能载入'}</span>
    </div>
  )
}

/**
 * 是否整页扫描图（白底矩形，带页边与图注），而不是透明切图。
 * 目前只有 Fugleramme 提供切图，其余来源（Wikimedia Commons 等）都是整页扫描。
 * 契约里没有直接的字段，这里按 via 推断 —— 已建议在 Plate 上加 kind 字段。
 */
export function isScan(plate: Plate): boolean {
  return plate.via !== 'Fugleramme'
}

/** 插图本体：懒加载；文件缺失时退回排印卡 */
export function PlateImage({ species, large = false }: { species: Species; large?: boolean }) {
  const [failed, setFailed] = useState(false)
  const plate = species.plate
  if (!plate) return <NoPlate species={species} large={large} />
  if (failed) return <NoPlate species={species} reason="error" large={large} />
  return (
    <img
      className={`plate${large ? ' plate--large' : ''}${isScan(plate) ? ' plate--scan' : ''}`}
      // loading 必须写在 src 前面：React 按属性顺序设置，先设 src 会让浏览器立刻发起请求，
      // 懒加载形同虚设（实测 60 种的墙首屏一次拉了 37 张图）
      loading={large ? 'eager' : 'lazy'}
      decoding="async"
      src={plate.file}
      alt={`${species.zh}（${species.sci}），${plate.artist}《${plate.work}》插图`}
      onError={() => setFailed(true)}
    />
  )
}

/** 简短署名（图鉴墙卡片用）：画家 · 许可 */
export function PlateCreditShort({ plate }: { plate: Plate }) {
  return (
    <span className="credit-short" data-testid="plate-credit">
      {plate.artist} · {licenseInfo(plate.license).label}
    </span>
  )
}

/** 完整署名（物种页用）：画家、书名、年份、经由、许可、原始出处 */
export function PlateCredit({ plate }: { plate: Plate }) {
  const lic = licenseInfo(plate.license)
  return (
    <p className="credit" data-testid="plate-credit">
      <span className="credit__k">插图</span>
      {plate.artist}，<cite>{plate.work}</cite>
      {plate.year ? `（${plate.year}）` : ''}
      {plate.via ? <> · 经由 {plate.via}</> : null}
      {' · '}
      {lic.url ? (
        <a href={lic.url} target="_blank" rel="noopener noreferrer license">{lic.label}</a>
      ) : (
        lic.label
      )}
      {' · '}
      <a href={plate.sourceUrl} target="_blank" rel="noopener noreferrer">
        查看原始出处<span className="sr-only">（新窗口）</span>
      </a>
    </p>
  )
}

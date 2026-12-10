import { useId, useMemo } from 'react'
import type { Species } from '../data/types'
import { formatPlateNo } from '../data/load'
import { familiesOf, filterSpecies, type Filters } from '../lib/filter'
import { monthName } from '../lib/format'
import { Link } from '../router'
import { NoPlate, PlateCreditShort, PlateImage } from '../components/Plate'
import { MonthStrip } from '../components/MonthStrip'
import { pauseOf, stationSummary, type FeedState } from '../lib/station'

export function Home({
  species,
  filters,
  setFilters,
  monthIndex,
  feed,
  now,
}: {
  species: Species[]
  filters: Filters
  setFilters: (f: Filters) => void
  monthIndex: number
  feed?: FeedState
  now?: Date
}) {
  const shown = useMemo(() => filterSpecies(species, filters, monthIndex), [species, filters, monthIndex])
  const families = useMemo(() => familiesOf(species), [species])
  const plateNo = useMemo(() => new Map(species.filter((s) => s.plate).map((s, i) => [s.id, i + 1])), [species])
  // 有图的在前、无图的集中成一组排在后面：排印卡混在图版里会把墙打碎
  const plated = shown.filter((s) => s.plate)
  const unplated = shown.filter((s) => !s.plate)
  const searchId = useId()
  const famId = useId()
  const active = filters.query || filters.family || filters.thisMonth

  return (
    <>
      <section className="hero" aria-labelledby="page-title">
        <p className="eyebrow">图鉴墙 · 共 {species.length} 种</p>
        <h1 id="page-title" className="hero__title">中国常见鸟</h1>
        <p className="hero__lede">
          看古典博物画，听真实鸣声，读带出处的简介。<span className="keep">插图全部取自 18–19 世纪的公有领域图谱。</span>
        </p>
        <StationTeaser feed={feed} now={now ?? new Date()} />
      </section>

      <form className="filters" role="search" onSubmit={(e) => e.preventDefault()}>
        <div className="filters__field">
          <label htmlFor={searchId}>搜索</label>
          <input
            id={searchId}
            type="search"
            placeholder="中文名、学名或英文名"
            value={filters.query}
            onChange={(e) => setFilters({ ...filters, query: e.target.value })}
            autoComplete="off"
          />
        </div>
        <div className="filters__field">
          <label htmlFor={famId}>科</label>
          <select id={famId} value={filters.family} onChange={(e) => setFilters({ ...filters, family: e.target.value })}>
            <option value="">全部科</option>
            {families.map((f) => (
              <option key={f.sci} value={f.sci}>
                {f.zh}（{f.count}）
              </option>
            ))}
          </select>
        </div>
        <button
          type="button"
          className="toggle"
          aria-pressed={filters.thisMonth}
          onClick={() => setFilters({ ...filters, thisMonth: !filters.thisMonth })}
        >
          <span className="toggle__dot" aria-hidden="true" />
          本月常见<span className="toggle__sub">（{monthName(monthIndex)}）</span>
        </button>
        {active ? (
          <button type="button" className="linkish" onClick={() => setFilters({ query: '', family: '', thisMonth: false })}>
            清除筛选
          </button>
        ) : null}
      </form>

      <p className="count" role="status" aria-live="polite">
        {active ? `筛出 ${shown.length} 种` : `全部 ${shown.length} 种`}
      </p>

      {shown.length === 0 ? (
        <p className="empty">没有符合条件的鸟。试试换个名字，或清除筛选。</p>
      ) : (
        <>
          {plated.length > 0 ? (
            <ul className="wall" aria-label="有插图的物种">
              {plated.map((s) => (
                <li key={s.id} className="wall__item">
                  <Link href={`/species/${s.id}`} className="card" aria-label={`${s.zh}，${s.sci}`}>
                    <span className="card__no" aria-hidden="true">
                      {formatPlateNo(plateNo.get(s.id) ?? null)}
                    </span>
                    <span className="card__img">
                      <PlateImage species={s} />
                    </span>
                    <span className="card__zh">{s.zh}</span>
                    <span className="card__sci">{s.sci}</span>
                    <MonthStrip months={s.months} current={monthIndex} />
                  </Link>
                  {s.plate ? <PlateCreditShort plate={s.plate} /> : null}
                </li>
              ))}
            </ul>
          ) : null}

          {unplated.length > 0 ? (
            <section className="unplated" aria-labelledby="unplated-title">
              <h2 id="unplated-title" className="unplated__title">
                暂无插图<span className="unplated__n">{unplated.length} 种</span>
              </h2>
              <p className="fine">还没找到这些鸟的公有领域古典图谱。宁可空着，也不用 AI 补画。</p>
              <ul className="wall wall--text" aria-label="暂无插图的物种">
                {unplated.map((s) => (
                  <li key={s.id} className="wall__item">
                    <Link href={`/species/${s.id}`} className="card card--text" aria-label={`${s.zh}，${s.sci}`}>
                      <NoPlate species={s} />
                      <MonthStrip months={s.months} current={monthIndex} />
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
        </>
      )}
    </>
  )
}

/** 首页上的电台入口：窗外电台在实时运行，图鉴墙上原本看不出来 */
function StationTeaser({ feed, now }: { feed?: FeedState; now: Date }) {
  if (feed?.status !== 'ready') return null
  if (pauseOf(feed.feed, now)) {
    const n = feed.feed.speciesStats?.length
    return (
      <p className="teaser">
        <Link href="/station" className="teaser__link">
          窗外电台监测暂停{n ? ` · 听到过 ${n} 种鸟` : ''}<span aria-hidden="true"> →</span>
        </Link>
      </p>
    )
  }
  const s = stationSummary(feed.feed, now)
  if (!s) return null
  const [, m, d] = s.day.split('-').map(Number)
  const when = s.isToday ? '今天' : `${m}月${d}日`
  return (
    <p className="teaser">
      <Link href="/station" className="teaser__link">
        <span className="teaser__dot" aria-hidden="true" />
        窗外电台{when}听到 {s.species} 种鸟 · {s.total} 次<span aria-hidden="true"> →</span>
      </Link>
    </p>
  )
}

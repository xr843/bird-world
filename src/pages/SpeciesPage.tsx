import { pauseOf, speciesArchive, type FeedState } from '../lib/station'
import type { Species } from '../data/types'
import { formatPlateNo, plateNumber } from '../data/load'
import { formatInt } from '../lib/format'
import { Link } from '../router'
import { PlateCredit, PlateImage } from '../components/Plate'
import { MonthChart } from '../components/MonthChart'
import { Intro } from '../components/Intro'
import { AI_CHECK_NOTE, RecordingItem } from '../components/RecordingItem'

export function SpeciesPage({ species, monthIndex, feed }: { species: Species; monthIndex: number; feed?: FeedState }) {
  const s = species
  const maxProv = Math.max(1, ...s.provinces.map((p) => p.count))
  return (
    <article className="sp">
      <nav className="crumbs" aria-label="面包屑">
        <Link href="/">图鉴墙</Link>
        <span aria-hidden="true"> / </span>
        <span>{s.family.zh}</span>
      </nav>

      <div className="sp__top">
        <figure className="sp__plate">
          <div className="sp__plate-frame">
            <PlateImage species={s} large />
          </div>
          <figcaption>
            {s.plate ? <PlateCredit plate={s.plate} /> : <p className="credit">本种暂无公有领域插图。本站不用 AI 生成图补缺。</p>}
          </figcaption>
        </figure>

        <div className="sp__info">
          <p className="eyebrow">{s.plate ? formatPlateNo(plateNumber(s.id)) : '暂无图版'}</p>
          <h1 id="page-title" className="sp__zh">{s.zh}</h1>
          <p className="sp__sci" lang="la">{s.sci}</p>
          <p className="sp__en" lang="en">{s.en}</p>

          <dl className="facts">
            <div>
              <dt>目</dt>
              <dd>{s.order.zh} <i lang="la">{s.order.sci}</i></dd>
            </div>
            <div>
              <dt>科</dt>
              <dd>{s.family.zh} <i lang="la">{s.family.sci}</i></dd>
            </div>
            <div>
              <dt>中文名出处</dt>
              <dd>{s.zhSource}</dd>
            </div>
            <div>
              <dt>中国境内记录</dt>
              <dd>{formatInt(s.chinaObs)} 条研究级观察</dd>
            </div>
          </dl>

          <StationArchive feed={feed} speciesId={s.id} />

          {s.nameNote ? (
            <aside className="note" aria-label="名称说明">
              <strong>名称说明</strong>
              {s.nameNote}
            </aside>
          ) : null}

          <p>
            <a className="extlink" href={`https://www.inaturalist.org/taxa/${s.inatTaxonId}`} target="_blank" rel="noopener noreferrer">
              在 iNaturalist 查看本种<span className="sr-only">（新窗口）</span> ↗
            </a>
          </p>
        </div>
      </div>

      {s.intro && s.intro.sentences.length > 0 ? <Intro intro={s.intro} speciesId={s.id} /> : null}

      <section className="sp__sec" aria-labelledby="sec-sound">
        <h2 id="sec-sound">鸣声</h2>
        {s.recordings.length === 0 ? (
          <p className="muted">暂无录音。</p>
        ) : (
          <ol className="recs">
            {s.recordings.map((r, i) => (
              <RecordingItem key={r.file} rec={r} index={i} speciesZh={s.zh} />
            ))}
          </ol>
        )}
        {s.recordings.some((r) => typeof r.modelConfidence === 'number') ? (
          <p className="fine">{AI_CHECK_NOTE}</p>
        ) : null}
      </section>

      <div className="sp__grid">
        <section className="sp__sec" aria-labelledby="sec-months">
          <h2 id="sec-months">一年中的记录</h2>
          <MonthChart months={s.months} current={monthIndex} />
        </section>

        <section className="sp__sec" aria-labelledby="sec-prov">
          <h2 id="sec-prov">记录最多的省份</h2>
          {s.provinces.length === 0 ? (
            <p className="muted">暂无数据。</p>
          ) : (
            <ol className="provs">
              {s.provinces.map((p) => (
                <li key={p.name}>
                  <span className="provs__name">{p.name}</span>
                  <span className="provs__bar" aria-hidden="true">
                    <span style={{ width: `${(p.count / maxProv) * 100}%` }} />
                  </span>
                  <span className="provs__n">{formatInt(p.count)}</span>
                </li>
              ))}
            </ol>
          )}
          <p className="fine">数据：iNaturalist 中国境内研究级观察。同样只反映记录多少。</p>
        </section>
      </div>
    </article>
  )
}

/** 本站档案：电台真的听到过这种鸟时才出现——累计、首次、最近、几点常听到、近 30 天 */
function StationArchive({ feed, speciesId }: { feed?: FeedState; speciesId: string }) {
  if (feed?.status !== 'ready') return null
  const pause = pauseOf(feed.feed, new Date())
  const a = speciesArchive(feed.feed, speciesId, pause ? pause.anchor : new Date())
  if (!a) return null
  const fmt = (iso: string) => {
    const t = new Date(iso)
    return `${t.getMonth() + 1}月${t.getDate()}日 ${String(t.getHours()).padStart(2, '0')}:${String(t.getMinutes()).padStart(2, '0')}`
  }
  const hMax = Math.max(1, ...a.hours)
  const dMax = Math.max(1, ...a.days.map((d) => d.count))
  return (
    <section className="archive" aria-labelledby="archive-title">
      <h2 id="archive-title" className="archive__title">
        {pause ? null : <span className="teaser__dot" aria-hidden="true" />}
        本站窗外电台听到过{pause ? '（监测暂停）' : ''}
      </h2>
      <p className="heard">
        <Link href={`/station#det-${speciesId}`} className="heard__link">
          累计 {a.total} 次 · 首次 {fmt(a.first)} · 最近 {fmt(a.last)}<span aria-hidden="true"> →</span>
        </Link>
      </p>
      <div className="archive__charts">
        <figure className="mini">
          <div className="mini__bars" role="img" aria-label="按小时分布">
            {a.hours.map((c, h) => (
              <span key={h} className="mini__bar" title={`${h} 点：${c} 次`} style={{ height: c ? `${Math.max(8, (c / hMax) * 100)}%` : '0' }} />
            ))}
          </div>
          <figcaption className="fine">一天中几点听到（0–24 点，本站时间）</figcaption>
        </figure>
        <figure className="mini">
          <div className="mini__bars" role="img" aria-label={`${pause ? '停录前' : '近'} 30 天每天次数`}>
            {a.days.map((d) => (
              <span key={d.day} className="mini__bar" title={`${d.day}：${d.count} 次`} style={{ height: d.count ? `${Math.max(8, (d.count / dMax) * 100)}%` : '0' }} />
            ))}
          </div>
          <figcaption className="fine">{pause ? '停录前' : '近'} 30 天每天听到几次</figcaption>
        </figure>
      </div>
    </section>
  )
}

import { useEffect, useState } from 'react'
import type { Species, StationFeed } from '../data/types'
import {
  dayKey,
  daysOf,
  dayTitle,
  displayName,
  groupDetections,
  hourHistogram,
  isDemoFeed,
  loadFeed,
  reviewText,
  shortModel,
  sizeTier,
  sortAccuracy,
  tallyFor,
  type DayBlock,
  type DetectionGroup,
  type FeedState,
} from '../lib/station'
import { formatTime } from '../lib/format'
import { Link } from '../router'
import { PlateImage } from '../components/Plate'

const REPO = 'https://github.com/xr843/bird-world'
const EVAL = `${REPO}/blob/main/eval/README.md`

export function useFeed(loader: () => Promise<FeedState> = () => loadFeed()): FeedState {
  const [state, setState] = useState<FeedState>({ status: 'loading' })
  useEffect(() => {
    let alive = true
    loader().then((s) => alive && setState(s))
    return () => {
      alive = false
    }
  }, [])
  return state
}

/** 「为什么只展示复核过的记录？」—— 默认收起，放在鸟的后面 */
function Why({ model }: { model?: string }) {
  return (
    <details className="why">
      <summary>为什么只展示复核过的记录？</summary>
      <p>
        {'监测站用的识别模型是 BirdNET+ 3.0.1，在 88 段中国常见鸟录音上，它第一个答案认对了 83%（'}
        <a href={EVAL} target="_blank" rel="noopener noreferrer">
          实测记录<span className="sr-only">（新窗口）</span>
        </a>
        {'）。它也会时不时多报几种没叫的鸟。所以识别结果先经人工核对，罕见的鸟必须有人听过确认才会出现在这里。'}
      </p>
      {model ? <p className="fine">完整模型配置：{model}</p> : null}
    </details>
  )
}

export function StationPage({ species, state, now }: { species: Species[]; state: FeedState; now: Date }) {
  return (
    <>
      <section className="hero hero--station" aria-labelledby="page-title">
        <p className="eyebrow">窗外电台</p>
        <h1 id="page-title" className="hero__title">听见了谁</h1>
        {state.status === 'ready' ? <StationMeta feed={state.feed} /> : null}
      </section>
      {state.status === 'loading' ? (
        <p className="muted" role="status">正在读取监测站数据…</p>
      ) : state.status === 'empty' ? (
        <>
          <div className="emptystate" role="status">
            <h2>尚未接入监测站</h2>
            <p>{'这里会显示窗外麦克风听到、并经过复核的鸟鸣。目前还没有监测站把数据推送到本站，所以这一栏是空的——不拿示例数据充数。'}</p>
            <p>
              图鉴部分不受影响，<Link href="/">回到图鉴墙</Link>。想自己搭一座监测站，见{' '}
              <a href={`${REPO}#readme`} target="_blank" rel="noopener noreferrer">
                项目说明<span className="sr-only">（新窗口）</span>
              </a>
              。
            </p>
          </div>
          <Why />
        </>
      ) : (
        <StationBody feed={state.feed} species={species} now={now} />
      )}
    </>
  )
}

function StationMeta({ feed }: { feed: StationFeed }) {
  const s = feed.station
  const demo = isDemoFeed(feed)
  return (
    <p className="hero__lede station-meta">
      <span>{demo ? '演示站' : s.name}</span>
      {' · '}
      <span>{s.city}</span>
      {' · '}
      <span title={s.model}>识别模型 {shortModel(s.model)}</span>
      <br />
      <span className="fine">数据更新于 {formatTime(feed.generatedAt)}</span>
    </p>
  )
}

function StationBody({ feed, species, now }: { feed: StationFeed; species: Species[]; now: Date }) {
  const byId = new Map(species.map((s) => [s.id, s]))
  const acc = new Map(feed.speciesAccuracy.map((a) => [a.speciesId, a]))
  const demo = isDemoFeed(feed)
  const today = dayKey(now)
  const days = daysOf(groupDetections(feed.detections))
  const shown = days.find((d) => d.day === today) ?? days[0]
  const older = days.filter((d) => d !== shown).slice(0, 6)

  return (
    <>
      {demo ? (
        <p className="demo-banner" role="note">
          <strong>演示数据</strong>
          用公开录音模拟的监测站，复核也是模拟的，不是真实窗外记录。
          <span className="demo-banner__next">真实监测站正在搭建，装好后这里会自动换成真实记录。</span>
        </p>
      ) : null}

      {!shown ? (
        <p className="muted">监测站还没有推送任何复核过的记录。</p>
      ) : (
        <>
          {!demo && shown.day !== today ? <p className="fine today-note">今天还没有新记录</p> : null}
          <Overview block={shown} title={dayTitle(shown.day, today, demo)} byId={byId} />
          {demo ? null : <Tally feed={feed} day={shown.day} title={dayTitle(shown.day, today, demo)} />}
          <Why model={feed.station.model} />
          <HourChart block={shown} />
          <DaySection block={shown} title={dayTitle(shown.day, today, demo)} byId={byId} acc={acc} demo={demo} anchors />
          {older.map((d) => (
            <DaySection key={d.day} block={d} title={dayTitle(d.day, today, demo)} byId={byId} acc={acc} demo={demo} />
          ))}
        </>
      )}

      {feed.speciesAccuracy.length > 0 ? <AccuracyTable feed={feed} byId={byId} demo={demo} /> : null}
    </>
  )
}

/** 这一天 AI 一共识别了多少：上墙的只是把过关的那部分，其余的也说清楚去哪了 */
function Tally({ feed, day, title }: { feed: StationFeed; day: string; title: string }) {
  const t = tallyFor(feed, day)
  if (!t) return null
  return (
    <p className="tally fine">
      AI {title}一共识别 {t.heard} 条：上墙 {t.published} 条，待人工复核 {t.pending} 条
      {t.other > 0 ? `，${t.other} 条被判为误报或拿不准、不公开` : ''}。
    </p>
  )
}

/** 「听见的鸟」总览墙：按听到次数分三档大小，点一下跳到下面对应的卡片 */
function Overview({ block, title, byId }: { block: DayBlock; title: string; byId: Map<string, Species> }) {
  const max = Math.max(...block.groups.map((g) => g.items.length))
  // 听到次数多的在前，同次数按最后听到排
  const list = [...block.groups].sort((a, b) => b.items.length - a.items.length)
  return (
    <section className="ov-sec" aria-labelledby="ov-title">
      <h2 id="ov-title">
        听见的鸟
        <span className="det-sec__n">
          {title} · {block.groups.length} 种 · {block.total} 次
        </span>
      </h2>
      <ul className="ov">
        {list.map((g) => {
          const sp = byId.get(g.speciesId)
          const name = displayName(sp?.zh, g.feedZh, g.sci)
          const tier = sizeTier(g.items.length, max)
          return (
            <li key={g.key} className={`ov__item ov--${tier}`} data-tier={tier}>
              <a href={`#det-${g.speciesId}`} aria-label={`${name}，听到 ${g.items.length} 次`}>
                <span className="ov__img">
                  {sp ? <PlateImage species={sp} /> : <span className="ov__text">{name}</span>}
                </span>
                <span className="ov__name">{name}</span>
                <span className="ov__n">{g.items.length} 次</span>
              </a>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

/** 「一天中什么时候最热闹」：24 小时柱状，峰值小时高亮 */
function HourChart({ block }: { block: DayBlock }) {
  const items = block.groups.flatMap((g) => g.items)
  const { counts, peak } = hourHistogram(items)
  const max = Math.max(1, ...counts)
  const caption =
    peak < 0
      ? '这一天没有记录。'
      : `${peak} 点到 ${peak + 1} 点最热闹，听到 ${counts[peak]} 次（全天 ${items.length} 次）。`
  return (
    <section className="hours-sec" aria-labelledby="hours-title">
      <h2 id="hours-title">一天中什么时候最热闹</h2>
      <figure className="hours">
        <div className="hours__bars" role="img" aria-label={caption}>
          {counts.map((c, h) => (
            <span key={h} className={`hours__col${h === peak ? ' is-peak' : ''}`} title={`${h} 点：${c} 次`}>
              <span className="hours__bar" style={{ height: c ? `${Math.max(6, (c / max) * 100)}%` : '0' }} />
            </span>
          ))}
        </div>
        <div className="hours__axis" aria-hidden="true">
          <span>0 点</span>
          <span>6 点</span>
          <span>12 点</span>
          <span>18 点</span>
          <span>24 点</span>
        </div>
        <figcaption className="fine">{caption}时间按你的设备时区显示。</figcaption>
      </figure>
    </section>
  )
}

function DaySection({
  block,
  title,
  byId,
  acc,
  demo,
  anchors = false,
}: {
  block: DayBlock
  title: string
  byId: Map<string, Species>
  acc: Map<string, { confirmed: number; rejected: number }>
  demo: boolean
  anchors?: boolean
}) {
  const id = `day-${block.day}`
  return (
    <section className="det-sec" aria-labelledby={id}>
      <h2 id={id}>
        {title}
        <span className="det-sec__n">
          {block.groups.length} 种 · {block.total} 次
        </span>
      </h2>
      <ul className="dets">
        {block.groups.map((g) => (
          <GroupCard key={g.key} g={g} sp={byId.get(g.speciesId)} acc={acc.get(g.speciesId)} demo={demo} anchor={anchors} />
        ))}
      </ul>
    </section>
  )
}

function AccuracyTable({ feed, byId, demo }: { feed: StationFeed; byId: Map<string, Species>; demo: boolean }) {
  const rows = sortAccuracy(feed.speciesAccuracy)
  return (
    <section className={`det-sec${demo ? ' is-demo' : ''}`} aria-labelledby="acc-title">
      <h2 id="acc-title">各物种复核结果{demo ? '（模拟）' : ''}</h2>
      {demo ? (
        <p className="demo-note" role="note">
          <strong>演示模式：这些数字不代表模型的真实准确率。</strong>
          {'复核是脚本模拟的——拿识别结果去比对录音自带的物种标签，录音里同时出现的其他鸟也会被判「错」，所以会出现 0% 这样的数字。'}
        </p>
      ) : (
        <p className="fine">只统计人工核对过的识别。核对条数少时，正确率不稳。</p>
      )}
      <table className="acc">
        <thead>
          <tr>
            <th scope="col">物种</th>
            <th scope="col">核对</th>
            <th scope="col">正确</th>
            <th scope="col">正确率</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((a) => {
            const sp = byId.get(a.speciesId)
            const n = a.confirmed + a.rejected
            return (
              <tr key={a.speciesId}>
                <th scope="row">
                  {sp ? (
                    <Link href={`/species/${sp.id}`}>{sp.zh}</Link>
                  ) : (
                    <NotInGuide zh={a.zh} sci={a.sci ?? idToSci(a.speciesId)} />
                  )}
                </th>
                <td>{n} 条</td>
                <td>{a.confirmed} 条</td>
                <td>{n > 0 ? `${Math.round((a.confirmed / n) * 100)}%` : '—'}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </section>
  )
}

/** 图鉴未收的物种：「红头穗鹛 Cyanoderma ruficeps · 图鉴未收」 */
function NotInGuide({ zh, sci }: { zh?: string; sci: string }) {
  return (
    <span className="notin">
      {zh ? <span className="notin__zh">{zh} </span> : null}
      <i lang="la">{sci}</i>
      <span className="muted"> · 图鉴未收</span>
    </span>
  )
}

/** 图鉴外物种只有 id（学名转小写连字符），还原成可读学名 */
function idToSci(id: string): string {
  const s = id.replace(/-/g, ' ')
  return s.charAt(0).toUpperCase() + s.slice(1)
}

function hm(iso: string): string {
  const d = new Date(iso)
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

function GroupCard({
  g,
  sp,
  acc,
  demo,
  anchor,
}: {
  g: DetectionGroup
  sp?: Species
  acc?: { confirmed: number; rejected: number }
  demo: boolean
  anchor: boolean
}) {
  const name = displayName(sp?.zh, g.feedZh, g.sci)
  const span = g.items.length === 1 ? hm(g.last) : `${hm(g.first)}–${hm(g.last)}`
  const review = acc ? reviewText(acc.confirmed, acc.rejected, demo) : null
  const head = (
    <>
      <span className="det__img">{sp ? <PlateImage species={sp} /> : <span className="det__none">图鉴未收</span>}</span>
      <span className="det__body">
        <span className="det__zh">{name}</span>
        <span className="det__sci">
          {g.sci}
          {sp ? null : ' · 图鉴未收'}
        </span>
        <span className="det__time">
          <span>听到 {g.items.length} 次 · {span}</span>
          <span className="det__conf">AI 把握最高 {Math.round(g.maxConfidence * 100)}%</span>
        </span>
        <span className="det__badges">
          {g.confirmed > 0 ? <span className="badge badge--confirmed">人工确认 {g.confirmed}</span> : null}
          {g.auto > 0 ? <span className="badge badge--auto">自动放行 {g.auto}</span> : null}
          {review ? <span className={`det__acc${demo ? ' is-demo' : ''}`}>{review}</span> : null}
        </span>
      </span>
    </>
  )
  return (
    <li className={`det${sp ? '' : ' det--notin'}`} id={anchor ? `det-${g.speciesId}` : undefined}>
      {sp ? (
        <Link href={`/species/${sp.id}`} className="det__link" aria-label={`${name}，听到 ${g.items.length} 次`}>
          {head}
        </Link>
      ) : (
        <div className="det__link">{head}</div>
      )}
      {g.items.length > 1 ? (
        <details className="det__more">
          <summary>逐条记录</summary>
          <ul>
            {g.items.map((d, i) => (
              <li key={`${d.time}-${i}`}>
                <time dateTime={d.time}>{hm(d.time)}</time>
                <span>AI 把握 {Math.round(d.confidence * 100)}%</span>
                <span>{d.review === 'confirmed' ? '人工确认' : '自动放行'}</span>
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </li>
  )
}

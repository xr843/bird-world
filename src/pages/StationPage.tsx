import { useEffect, useState } from 'react'
import type { Species, StationFeed } from '../data/types'
import { dayKey, displayName, formatAccuracy, groupDetections, isDemoFeed, loadFeed, type DetectionGroup, type FeedState } from '../lib/station'
import { formatTime } from '../lib/format'
import { Link } from '../router'
import { PlateImage } from '../components/Plate'

const REPO = 'https://github.com/xr843/bird-world'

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

function Why() {
  return (
    <p className="why">
      <strong>为什么只展示复核过的记录？</strong>
      {'AI 认鸟会出错：本项目实测 BirdNET 3.0 在中国常见鸟录音上的第一答案正确率约 82%，且约三分之一的录音里会同时冒出别的鸟。' +
        '所以识别结果先进复核队列——公开页只放人工听过确认的记录，以及「高置信且本地常见」的自动放行记录；罕见种一律要人工确认才上墙。'}
    </p>
  )
}

export function StationPage({
  species,
  state,
  now,
}: {
  species: Species[]
  state: FeedState
  now: Date
}) {
  return (
    <>
      <section className="hero hero--station" aria-labelledby="page-title">
        <p className="eyebrow">窗外电台</p>
        <h1 id="page-title" className="hero__title">听见了谁</h1>
        {state.status === 'ready' ? <StationMeta feed={state.feed} /> : null}
      </section>
      {state.status === 'ready' && isDemoFeed(state.feed) ? (
        <p className="demo-banner" role="note">
          <strong>演示数据</strong>
          用公开录音模拟的监测站，复核也是模拟的，不是真实窗外记录。
        </p>
      ) : null}
      <Why />
      {state.status === 'loading' ? (
        <p className="muted" role="status">正在读取监测站数据…</p>
      ) : state.status === 'empty' ? (
        <div className="emptystate" role="status">
          <h2>尚未接入监测站</h2>
          <p>
            {'这里会显示窗外麦克风听到、并经过复核的鸟鸣。目前还没有监测站把数据推送到本站，所以这一栏是空的——不拿示例数据充数。'}
          </p>
          <p>
            图鉴部分不受影响，<Link href="/">回到图鉴墙</Link>。想自己搭一座监测站，见{' '}
            <a href={`${REPO}#readme`} target="_blank" rel="noopener noreferrer">项目说明<span className="sr-only">（新窗口）</span></a>。
          </p>
        </div>
      ) : (
        <Detections feed={state.feed} species={species} now={now} />
      )}
    </>
  )
}

function StationMeta({ feed }: { feed: StationFeed }) {
  const s = feed.station
  return (
    <p className="hero__lede">
      {s.name} · {s.city} · 自 {s.since} 起 · 模型 {s.model}
      <br />
      <span className="fine">数据更新于 {formatTime(feed.generatedAt)}</span>
    </p>
  )
}

function Detections({ feed, species, now }: { feed: StationFeed; species: Species[]; now: Date }) {
  const byId = new Map(species.map((s) => [s.id, s]))
  const acc = new Map(feed.speciesAccuracy.map((a) => [a.speciesId, a]))
  const demo = isDemoFeed(feed)
  const groups = groupDetections(feed.detections)
  const today = dayKey(now)
  const todays = groups.filter((g) => g.day === today)
  const recent = groups.filter((g) => g.day !== today).slice(0, 30)
  const sections: [string, DetectionGroup[]][] = [
    ['今天', todays],
    ['近期', recent],
  ]
  return (
    <>
      {sections.map(([title, list]) => (
        <section key={title} className="det-sec" aria-labelledby={`det-${title}`}>
          <h2 id={`det-${title}`}>
            {title}
            <span className="det-sec__n">
              {list.length} 种 · {list.reduce((a, g) => a + g.items.length, 0)} 次
            </span>
          </h2>
          {list.length === 0 ? (
            <p className="muted">{title === '今天' ? '今天还没有复核过的记录。' : '没有更早的记录。'}</p>
          ) : (
            <ul className="dets">
              {list.map((g) => (
                <GroupCard key={g.key} g={g} sp={byId.get(g.speciesId)} acc={acc.get(g.speciesId)} showDate={title !== '今天'} demo={demo} />
              ))}
            </ul>
          )}
        </section>
      ))}

      {feed.speciesAccuracy.length > 0 ? (
        <section className={`det-sec${demo ? ' is-demo' : ''}`} aria-labelledby="acc-title">
          <h2 id="acc-title">本站各物种实测正确率</h2>
          {demo ? (
            <p className="demo-note" role="note">
              <strong>演示模式：这些百分比不代表模型的真实准确率。</strong>
              {'复核是脚本模拟的——拿识别结果去比对录音自带的物种标签，录音里同时出现的其他鸟也会被判「错」。所以像某种鸟 0% 这样的数字只是模拟的产物。'}
            </p>
          ) : null}
          <p className="fine">正确率 = 人工确认 ÷（确认 + 否决），只统计复核过的识别。n 是复核条数，n 小时这个数字不稳。</p>
          <table className="acc">
            <thead>
              <tr>
                <th scope="col">物种</th>
                <th scope="col">确认</th>
                <th scope="col">否决</th>
                <th scope="col">{demo ? '模拟正确率' : '实测正确率'}</th>
              </tr>
            </thead>
            <tbody>
              {feed.speciesAccuracy.map((a) => {
                const sp = byId.get(a.speciesId)
                const sci = sp?.sci ?? a.sci ?? idToSci(a.speciesId)
                return (
                  <tr key={a.speciesId}>
                    <th scope="row">
                      {sp ? (
                        <Link href={`/species/${sp.id}`}>{sp.zh}</Link>
                      ) : (
                        <NotInGuide zh={a.zh} sci={sci} />
                      )}
                    </th>
                    <td>{a.confirmed}</td>
                    <td>{a.rejected}</td>
                    <td>{formatAccuracy(a.confirmed, a.rejected).replace('实测正确率 ', '')}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </section>
      ) : null}
    </>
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
  showDate,
  demo,
}: {
  g: DetectionGroup
  sp?: Species
  acc?: { confirmed: number; rejected: number }
  showDate: boolean
  demo: boolean
}) {
  const name = displayName(sp?.zh, g.feedZh, g.sci)
  const span =
    g.items.length === 1 ? hm(g.last) : `${hm(g.first)}–${hm(g.last)}`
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
          {showDate ? `${formatTime(g.last).split(' ')[0]} ` : ''}
          听到 {g.items.length} 次 · {span} · 最高置信 {Math.round(g.maxConfidence * 100)}%
        </span>
        <span className="det__badges">
          {g.confirmed > 0 ? <span className="badge badge--confirmed">人工确认 {g.confirmed}</span> : null}
          {g.auto > 0 ? <span className="badge badge--auto">自动放行 {g.auto}</span> : null}
        </span>
        <span className={`det__acc${demo ? ' is-demo' : ''}`}>
          {acc ? formatAccuracy(acc.confirmed, acc.rejected).replace('实测正确率', demo ? '模拟正确率' : '实测正确率') : '尚无复核数据'}
        </span>
      </span>
    </>
  )
  return (
    <li className="det">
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
                <span>置信 {Math.round(d.confidence * 100)}%</span>
                <span>{d.review === 'confirmed' ? '人工确认' : '自动放行'}</span>
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </li>
  )
}

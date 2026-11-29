import { useEffect, useState } from 'react'
import type { Species, StationDetection, StationFeed } from '../data/types'
import { dayKey, formatAccuracy, isDemoFeed, loadFeed, type FeedState } from '../lib/station'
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
  const sorted = [...feed.detections].sort((a, b) => b.time.localeCompare(a.time))
  const today = dayKey(now)
  const todays = sorted.filter((d) => dayKey(new Date(d.time)) === today)
  const recent = sorted.filter((d) => dayKey(new Date(d.time)) !== today).slice(0, 48)

  const groups: [string, StationDetection[]][] = [
    ['今天', todays],
    ['近期', recent],
  ]
  return (
    <>
      {groups.map(([title, list]) => (
        <section key={title} className="det-sec" aria-labelledby={`det-${title}`}>
          <h2 id={`det-${title}`}>{title}<span className="det-sec__n">{list.length} 条</span></h2>
          {list.length === 0 ? (
            <p className="muted">{title === '今天' ? '今天还没有复核过的记录。' : '没有更早的记录。'}</p>
          ) : (
            <ul className="dets">
              {list.map((d, i) => (
                <DetectionCard key={`${d.time}-${d.speciesId}-${i}`} d={d} sp={byId.get(d.speciesId)} acc={acc.get(d.speciesId)} />
              ))}
            </ul>
          )}
        </section>
      ))}

      {feed.speciesAccuracy.length > 0 ? (
        <section className="det-sec" aria-labelledby="acc-title">
          <h2 id="acc-title">本站各物种实测正确率</h2>
          <p className="fine">正确率 = 人工确认 ÷（确认 + 否决），只统计复核过的识别。n 是复核条数，n 小时这个数字不稳。</p>
          <table className="acc">
            <thead>
              <tr>
                <th scope="col">物种</th>
                <th scope="col">确认</th>
                <th scope="col">否决</th>
                <th scope="col">实测正确率</th>
              </tr>
            </thead>
            <tbody>
              {feed.speciesAccuracy.map((a) => {
                const sp = byId.get(a.speciesId)
                return (
                  <tr key={a.speciesId}>
                    <th scope="row">
                      {sp ? (
                        <Link href={`/species/${sp.id}`}>{sp.zh}</Link>
                      ) : (
                        <span className="muted">
                          图鉴未收 <i lang="la">{idToSci(a.speciesId)}</i>
                        </span>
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

/** 图鉴外物种只有 id（学名转小写连字符），还原成可读学名 */
function idToSci(id: string): string {
  const s = id.replace(/-/g, ' ')
  return s.charAt(0).toUpperCase() + s.slice(1)
}

function DetectionCard({
  d,
  sp,
  acc,
}: {
  d: StationDetection
  sp?: Species
  acc?: { confirmed: number; rejected: number }
}) {
  const body = (
    <>
      <span className="det__img">{sp ? <PlateImage species={sp} /> : <span className="det__none">图鉴未收</span>}</span>
      <span className="det__body">
        <span className="det__zh">{sp ? sp.zh : '图鉴未收录的物种'}</span>
        <span className="det__sci">{d.sci}</span>
        <span className="det__time">
          <time dateTime={d.time}>{formatTime(d.time)}</time> · 置信 {Math.round(d.confidence * 100)}%
        </span>
        <span className={`badge badge--${d.review}`}>{d.review === 'confirmed' ? '人工确认' : '高置信自动放行'}</span>
        <span className="det__acc">{acc ? formatAccuracy(acc.confirmed, acc.rejected) : '尚无复核数据'}</span>
      </span>
    </>
  )
  return (
    <li className="det">
      {sp ? (
        <Link href={`/species/${sp.id}`} className="det__link">
          {body}
        </Link>
      ) : (
        <div className="det__link">{body}</div>
      )}
    </li>
  )
}

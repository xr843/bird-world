import { useEffect, useRef, useState } from 'react'
import { BrandMark } from './components/BrandMark'
import { StarButton } from './components/StarButton'
import { SPECIES, SPECIES_SOURCE, getSpecies, type SpeciesSource } from './data/load'
import type { Species } from './data/types'
import type { Filters } from './lib/filter'
import type { FeedState } from './lib/station'
import { Link, parseRoute, usePathname, type Route } from './router'
import { Home } from './pages/Home'
import { SpeciesPage } from './pages/SpeciesPage'
import { StationPage, useFeed } from './pages/StationPage'
import { AboutPage } from './pages/AboutPage'

const SITE = '鸟类世界'

function titleFor(route: Route, sp?: Species): string {
  switch (route.name) {
    case 'home':
      return `${SITE} — 中国常见鸟图鉴与窗外鸟鸣电台`
    case 'species':
      return sp ? `${sp.zh} ${sp.sci} — ${SITE}` : `未找到 — ${SITE}`
    case 'station':
      return `窗外电台 — ${SITE}`
    case 'about':
      return `关于 — ${SITE}`
    default:
      return `未找到 — ${SITE}`
  }
}

export interface AppProps {
  species?: Species[]
  source?: SpeciesSource
  /** 测试注入「现在」；默认取真实时间 */
  now?: Date
  /** 测试注入电台数据读取 */
  loadFeed?: () => Promise<FeedState>
}

export function App({ species = SPECIES, source = SPECIES_SOURCE, now, loadFeed }: AppProps) {
  const path = usePathname()
  const route = parseRoute(path)
  const [today] = useState(() => now ?? new Date())
  const monthIndex = today.getMonth()
  // 筛选状态放在 App：从物种页返回图鉴墙时保留
  const [filters, setFilters] = useState<Filters>({ query: '', family: '', thisMonth: false })
  const find = (id: string) => (species === SPECIES ? getSpecies(id) : species.find((s) => s.id === id))
  const sp = route.name === 'species' ? find(route.id) : undefined

  // 路由切换：更新标题、回到顶部、把焦点移到新页面标题（屏幕阅读器能感知换页）
  const first = useRef(true)
  useEffect(() => {
    document.title = titleFor(route, sp)
    if (first.current) {
      first.current = false
      return
    }
    window.scrollTo?.(0, 0)
    const h = document.getElementById('page-title')
    if (h) {
      h.setAttribute('tabindex', '-1')
      h.focus({ preventScroll: true })
    }
  }, [path])

  return (
    <div className="app">
      <a className="skip" href="#main">跳到正文</a>
      <header className="masthead">
        <Link href="/" className="brand" aria-label={`${SITE} 首页`}>
          <BrandMark />
          <span className="brand__text">
            <span className="brand__name">{SITE}</span>
            <span className="brand__tag" lang="en">Bird World</span>
          </span>
        </Link>
        <div className="masthead__right">
        <nav className="nav" aria-label="主导航">
          <NavLink href="/" current={route.name === 'home' || route.name === 'species'}>图鉴</NavLink>
          <NavLink href="/station" current={route.name === 'station'}>电台</NavLink>
          <NavLink href="/about" current={route.name === 'about'}>关于</NavLink>
        </nav>
        <StarButton />
        </div>
      </header>

      {source === 'fixture' ? (
        <p className="banner" role="note">
          样例数据：正式物种数据尚未生成，以下数字与署名均为占位，不可引用。
        </p>
      ) : null}

      <main id="main" className="main">
        {route.name === 'home' ? (
          <Home species={species} filters={filters} setFilters={setFilters} monthIndex={monthIndex} />
        ) : route.name === 'species' ? (
          sp ? (
            <SpeciesPage key={sp.id} species={sp} monthIndex={monthIndex} />
          ) : (
            <NotFound what="这种鸟" />
          )
        ) : route.name === 'station' ? (
          <StationRoute species={species} now={today} loadFeed={loadFeed} />
        ) : route.name === 'about' ? (
          <AboutPage source={source} species={species} />
        ) : (
          <NotFound what="这个页面" />
        )}
      </main>

      <footer className="footer">
        <p>
          代码 MIT 许可 · 插图与录音各自沿用原许可，逐条署名 · 文字未经专家核校 ·{' '}
          <a href="https://github.com/xr843/bird-world" target="_blank" rel="noopener noreferrer">
            GitHub<span className="sr-only">（新窗口）</span>
          </a>
        </p>
      </footer>
    </div>
  )
}

function NavLink({ href, current, children }: { href: string; current: boolean; children: React.ReactNode }) {
  return (
    <Link href={href} className="nav__link" aria-current={current ? 'page' : undefined}>
      {children}
    </Link>
  )
}

function StationRoute({ species, now, loadFeed }: { species: Species[]; now: Date; loadFeed?: () => Promise<FeedState> }) {
  const state = useFeed(loadFeed)
  return <StationPage species={species} state={state} now={now} />
}

function NotFound({ what }: { what: string }) {
  return (
    <section className="emptystate">
      <h1 id="page-title" className="hero__title">没找到{what}</h1>
      <p>
        链接可能写错了，或者这个物种还没收进图鉴。<Link href="/">回到图鉴墙</Link>
      </p>
    </section>
  )
}

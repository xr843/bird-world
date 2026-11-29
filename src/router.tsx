/**
 * 极简路由（History API）。四个页面用不着引一整个路由库。
 * 深链与刷新靠 Cloudflare Pages 的 public/_redirects 回落到 index.html。
 */
import { useEffect, useState, type AnchorHTMLAttributes, type MouseEvent } from 'react'

export type Route =
  | { name: 'home' }
  | { name: 'species'; id: string }
  | { name: 'station' }
  | { name: 'about' }
  | { name: 'notFound' }

export function parseRoute(pathname: string): Route {
  const p = pathname.replace(/\/+$/, '') || '/'
  if (p === '/') return { name: 'home' }
  if (p === '/station') return { name: 'station' }
  if (p === '/about') return { name: 'about' }
  const m = /^\/species\/([a-z0-9-]+)$/.exec(p)
  if (m) return { name: 'species', id: m[1] }
  return { name: 'notFound' }
}

const EVENT = 'bw:navigate'

export function navigate(to: string) {
  if (to === window.location.pathname + window.location.search) return
  window.history.pushState(null, '', to)
  window.dispatchEvent(new Event(EVENT))
}

export function usePathname(): string {
  const [path, setPath] = useState(() => window.location.pathname)
  useEffect(() => {
    const on = () => setPath(window.location.pathname)
    window.addEventListener('popstate', on)
    window.addEventListener(EVENT, on)
    return () => {
      window.removeEventListener('popstate', on)
      window.removeEventListener(EVENT, on)
    }
  }, [])
  return path
}

/** 站内链接：普通左键走前端路由；中键 / Ctrl / Cmd / Shift 保留浏览器默认（新标签页等） */
export function Link({ href, onClick, ...rest }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) {
  function handle(e: MouseEvent<HTMLAnchorElement>) {
    onClick?.(e)
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
    e.preventDefault()
    navigate(href)
  }
  return <a href={href} onClick={handle} {...rest} />
}

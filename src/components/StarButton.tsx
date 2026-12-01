import stats from '../data/repoStats.json'

export const REPO_URL = 'https://github.com/xr843/bird-world'
/** 星标数到这个门槛才显示数字：个位数的「1」「2」显得冷清，不如只写 Star */
export const SHOW_COUNT_FROM = 10

export function starCountLabel(stars: number | null | undefined): string | null {
  return typeof stars === 'number' && stars >= SHOW_COUNT_FROM ? stars.toLocaleString('en-US') : null
}

export function StarButton({ stars = (stats as { stars: number | null }).stars }: { stars?: number | null }) {
  const count = starCountLabel(stars)
  return (
    <a
      className="star"
      href={REPO_URL}
      target="_blank"
      rel="noopener noreferrer"
      aria-label={`在 GitHub 上给 bird-world 加星${count ? `（已有 ${count} 个星标）` : ''}，新窗口打开`}
    >
      <svg className="star__gh" width="15" height="15" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
        <path d="M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12Z" />
      </svg>
      <span className="star__glyph" aria-hidden="true">★</span>
      <span className="star__label" aria-hidden="true">Star</span>
      {count ? <span className="star__count" aria-hidden="true">{count}</span> : null}
    </a>
  )
}

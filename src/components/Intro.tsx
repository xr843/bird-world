import type { Species } from '../data/types'

export const INTRO_DISCLAIMER = '文字由 AI 依据所列出处起草，未经鸟类学专家审核'

type IntroData = NonNullable<Species['intro']>

/**
 * 出处编号：按在正文中第一次被引用的顺序编 1、2、3…（像维基百科），
 * 而不是直接用 sources 的下标 —— 否则正文里可能先出现 [3] 再出现 [1]。
 * 越界的 sourceId 不编号（数据管线的测试会拦住它，这里只是不让页面崩）。
 */
export function numberSources(intro: IntroData): { order: number[]; numberOf: Map<number, number> } {
  const numberOf = new Map<number, number>()
  const order: number[] = []
  for (const s of intro.sentences) {
    for (const id of s.sourceIds) {
      if (id < 0 || id >= intro.sources.length || numberOf.has(id)) continue
      order.push(id)
      numberOf.set(id, order.length)
    }
  }
  // 没被任何句子引用的出处也列出来（排在最后），不悄悄丢掉
  intro.sources.forEach((_, id) => {
    if (!numberOf.has(id)) {
      order.push(id)
      numberOf.set(id, order.length)
    }
  })
  return { order, numberOf }
}

export function Intro({ intro, speciesId }: { intro: IntroData; speciesId: string }) {
  const { order, numberOf } = numberSources(intro)
  const ref = (n: number) => `ref-${speciesId}-${n}`
  return (
    <section className="sp__sec intro" aria-labelledby="sec-intro">
      <h2 id="sec-intro">简介</h2>
      <p className="intro__text">
        {intro.sentences.map((s, i) => {
          const nums = [...new Set(s.sourceIds.map((id) => numberOf.get(id)).filter((n): n is number => n !== undefined))].sort((a, b) => a - b)
          return (
            <span key={i}>
              {s.text}
              {nums.length > 0 ? (
                <sup className="cite">
                  {nums.map((n) => (
                    <a key={n} href={`#${ref(n)}`} aria-label={`出处 ${n}`}>
                      [{n}]
                    </a>
                  ))}
                </sup>
              ) : null}
            </span>
          )
        })}
      </p>
      <h3 className="intro__h">出处</h3>
      <ol className="intro__sources">
        {order.map((id) => {
          const src = intro.sources[id]
          const n = numberOf.get(id)!
          return (
            <li key={id} id={ref(n)} value={n}>
              <a href={src.url} target="_blank" rel="noopener noreferrer">
                {src.title}
                <span className="sr-only">（新窗口）</span>
              </a>
              {src.license ? <span className="intro__lic"> · {src.license}</span> : null}
            </li>
          )
        })}
      </ol>
      <p className="fine">{INTRO_DISCLAIMER}</p>
    </section>
  )
}

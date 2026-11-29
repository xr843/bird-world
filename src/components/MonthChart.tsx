import { MONTHS_ZH, formatInt, monthName } from '../lib/format'

export const MONTH_CAVEAT = '这是观察记录的分布，记录多不代表鸟多'

/** 12 个月的中国境内观察记录柱状图；附一张屏幕阅读器可读的数据表 */
export function MonthChart({ months, current }: { months: number[]; current: number }) {
  const max = Math.max(1, ...months)
  return (
    <figure className="mchart">
      <div className="mchart__bars" aria-hidden="true">
        {months.map((v, i) => (
          <div key={i} className={`mchart__col${i === current ? ' is-now' : ''}`} title={`${monthName(i)}：${formatInt(v)} 条`}>
            <div className="mchart__track">
              <div className="mchart__bar" style={{ height: `${(v / max) * 100}%` }} />
            </div>
            <span className="mchart__label">{i + 1}</span>
          </div>
        ))}
      </div>
      {/* sr-only 包在 div 上：表格元素不吃 width/height/overflow，直接加会把页面撑高 */}
      <div className="sr-only">
      <table>
        <caption>中国境内各月观察记录数</caption>
        <tbody>
          {months.map((v, i) => (
            <tr key={i}>
              <th scope="row">{MONTHS_ZH[i]}月</th>
              <td>{v}</td>
            </tr>
          ))}
        </tbody>
      </table>
      </div>
      <figcaption className="mchart__caveat">
        {MONTH_CAVEAT}。朱红色柱为本月（{current + 1} 月）。
      </figcaption>
    </figure>
  )
}

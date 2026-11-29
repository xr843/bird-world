/** 图鉴墙卡片上的 12 格迷你季节条（装饰性冗余：完整数据在物种页） */
export function MonthStrip({ months, current }: { months: number[]; current: number }) {
  const max = Math.max(1, ...months)
  return (
    <span className="strip" aria-hidden="true">
      {months.map((v, i) => (
        <span
          key={i}
          className={`strip__bar${i === current ? ' is-now' : ''}`}
          style={{ height: `${Math.max(8, Math.round((v / max) * 100))}%` }}
        />
      ))}
    </span>
  )
}

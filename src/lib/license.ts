/** 许可证代码 → 人能读的名字与链接。未知代码原样显示，不猜。 */
export function licenseInfo(code: string): { label: string; url?: string } {
  const c = code.trim().toLowerCase()
  if (c === 'public-domain' || c === 'pd' || c === 'cc0' || c === 'cc0-1.0') {
    return c.startsWith('cc0')
      ? { label: 'CC0（公有领域贡献）', url: 'https://creativecommons.org/publicdomain/zero/1.0/' }
      : { label: '公有领域' }
  }
  const m = /^cc-(by(?:-nc)?(?:-sa|-nd)?)(?:-(\d\.\d))?$/.exec(c)
  if (m) {
    const kind = m[1]
    const ver = m[2] ?? '4.0'
    return {
      label: `CC ${kind.toUpperCase()}${m[2] ? ' ' + m[2] : ''}`,
      url: `https://creativecommons.org/licenses/${kind}/${ver}/deed.zh-hans`,
    }
  }
  return { label: code }
}

// 构建前从 GitHub 读一次星标数，写进 src/data/repoStats.json。
// 访客的浏览器不直连 GitHub（国内可能连不上、也不想让访客把请求发给第三方）。
// 读不到就保留上一次的文件；连文件都没有就写 stars: null，按钮照常显示、只是不带数字。
import { readFile, writeFile } from 'node:fs/promises'
import { execFileSync } from 'node:child_process'

const OUT = new URL('../src/data/repoStats.json', import.meta.url)
const REPO = 'xr843/bird-world'

let prev = { stars: null, fetchedAt: null }
try { prev = JSON.parse(await readFile(OUT, 'utf8')) } catch {}

async function viaHttp() {
  const res = await fetch(`https://api.github.com/repos/${REPO}`, {
    headers: { 'User-Agent': 'bird-world-build', Accept: 'application/vnd.github+json' },
    signal: AbortSignal.timeout(6000),
  })
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  return (await res.json()).stargazers_count
}
// 匿名请求常因共用出口 IP 被限流（403）；本机装了并登录了 gh 时改用它读
function viaGh() {
  return Number(execFileSync('gh', ['api', `repos/${REPO}`, '--jq', '.stargazers_count'], { timeout: 10000 }).toString().trim())
}

try {
  let stargazers_count
  try { stargazers_count = await viaHttp() } catch (e) { stargazers_count = viaGh() }
  if (typeof stargazers_count !== 'number' || Number.isNaN(stargazers_count)) throw new Error('no stargazers_count')
  await writeFile(OUT, JSON.stringify({ stars: stargazers_count, fetchedAt: new Date().toISOString() }, null, 2) + '\n')
  console.log(`repoStats: ${stargazers_count} stars`)
} catch (e) {
  await writeFile(OUT, JSON.stringify(prev, null, 2) + '\n')
  console.warn(`repoStats: 读取失败（${e.message}），沿用上次的值 ${prev.stars}`)
}

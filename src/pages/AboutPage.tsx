import type { SpeciesSource } from '../data/load'
import type { Species } from '../data/types'
import { Link } from '../router'

const REPO = 'https://github.com/xr843/bird-world'
const NAME_REPORT = `${REPO}/blob/main/pipeline/reports/name_crosscheck.md`
const EVAL = `${REPO}/blob/main/eval/README.md`
const NOTICE = `${REPO}/blob/main/NOTICE-media.md`
const ISSUES = `${REPO}/issues`

function Ext({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer">
      {children}
      <span className="sr-only">（新窗口）</span>
    </a>
  )
}

/** 各中文名来源及其物种数，直接从数据里数，免得页面文字和数据对不上 */
export function zhSourceCounts(species: Species[]): [string, number][] {
  const m = new Map<string, number>()
  for (const s of species) m.set(s.zhSource, (m.get(s.zhSource) ?? 0) + 1)
  return [...m.entries()].sort((a, b) => b[1] - a[1])
}

/** 页面上出现的所有统计数字，一律从数据里算 */
export function aboutStats(species: Species[]) {
  const host = (u: string) => {
    try {
      return new URL(u).hostname
    } catch {
      return ''
    }
  }
  const introSpecies = species.filter((s) => s.intro && s.intro.sentences.length > 0)
  const introSourceHosts = new Set(introSpecies.flatMap((s) => s.intro!.sources.map((x) => host(x.url))))
  return {
    total: species.length,
    plates: species.filter((s) => s.plate).length,
    recordings: species.reduce((n, s) => n + s.recordings.length, 0),
    intros: introSpecies.length,
    ebirdIntros: introSpecies.filter((s) => s.intro!.sources.some((x) => host(x.url).endsWith('ebird.org'))).length,
    introUsesWikipedia: [...introSourceHosts].some((h) => h.endsWith('wikipedia.org')),
  }
}

export function AboutPage({ source, species }: { source: SpeciesSource; species: Species[] }) {
  const zhSources = zhSourceCounts(species)
  const st = aboutStats(species)
  return (
    <article className="prose">
      <p className="eyebrow">关于</p>
      <h1 id="page-title" className="hero__title">关于鸟类世界</h1>
      <p>
        鸟类世界由两部分组成：一份中国常见鸟的中文图鉴，收录 {st.total} 种；一座窗外鸟鸣电台，用 AI 认鸟，识别结果过关后才公开展示。电台运行过一轮，是否正在监测以<Link href="/station">电台页</Link>为准。
      </p>

      <aside className="note" aria-label="免责声明">
        <strong>未经专家审核</strong>
        物种简介由 AI 依据所列出处起草，每句都可点开出处核对，但尚未经鸟类学专家审读。发现错误，欢迎<Ext href={ISSUES}>在 GitHub 提 issue</Ext>。
      </aside>

      {source === 'fixture' ? (
        <aside className="note note--warn" aria-label="样例数据提示">
          <strong>当前为样例数据</strong>
          数据管线还没有产出正式的物种数据，页面上的数字和录音署名都是占位样例，不可引用。
        </aside>
      ) : null}

      <h2>数据从哪里来</h2>
      <dl className="sources">
        <div className="sources__item">
          <dt>中文名与分类</dt>
          <dd>
            中文名、目名、科名取自 <Ext href="https://www.inaturalist.org/">iNaturalist</Ext> 简体中文名，并与《中国观鸟年报-中国鸟类名录》v10.0、BirdNET 中文标签逐一核对。唯一的物种名分歧是环颈雉（年报作「雉鸡」）。核对明细见{' '}
            <Ext href={NAME_REPORT}>比对报告</Ext>。
            <span className="fine sources__meta">
              各来源物种数：{zhSources.map(([src, n]) => `${src} ${n} 种`).join('；')}。只取名称与学名对照，属事实性信息。
            </span>
          </dd>
        </div>
        <div className="sources__item">
          <dt>插图</dt>
          <dd>
            {st.total} 种里有 {st.plates} 种配有 18–19 世纪的古典博物画，来自{' '}
            <Ext href="https://github.com/arnegiacomo/fugleramme">Fugleramme</Ext> 的切图、
            <Ext href="https://commons.wikimedia.org/">Wikimedia Commons</Ext> 和{' '}
            <Ext href="https://archive.org/">Internet Archive</Ext>（<Ext href="https://www.biodiversitylibrary.org/">BHL</Ext>{' '}
            扫描），包括 John Gould《亚洲鸟类》《欧洲鸟类》、《日本动物志》、清宫《鸟谱》等。每张都核对过图版上印的学名。
            <span className="fine sources__meta">CC BY-SA 4.0 或公有领域，逐张署名。缺图写「暂无插图」，不用 AI 生成。</span>
          </dd>
        </div>
        <div className="sources__item">
          <dt>鸣声录音与频谱</dt>
          <dd>
            {st.recordings} 段录音来自 <Ext href="https://www.inaturalist.org/">iNaturalist</Ext>{' '}
            研究级观察，每段都用 BirdNET 3.0 核对过，确认录到的是这只鸟。
            <span className="fine sources__meta">多为 CC BY-NC，逐条署名并链回原观察。</span>
          </dd>
        </div>
        <div className="sources__item">
          <dt>物种简介</dt>
          <dd>
            {st.intros} 种鸟各有 3–5 句简介，取材自
            {st.introUsesWikipedia ? '维基百科中英文条目' : ''}
            {st.ebirdIntros > 0 ? `，其中 ${st.ebirdIntros} 种另参考了 ` : ''}
            {st.ebirdIntros > 0 ? <Ext href="https://ebird.org/">eBird</Ext> : null}
            {st.ebirdIntros > 0 ? ' 物种页' : ''}。每句后面的编号都能点开原文。
            <span className="fine sources__meta">转述事实、不照抄原文；维基百科内容为 CC BY-SA 4.0。</span>
          </dd>
        </div>
        <div className="sources__item">
          <dt>季节与省份分布</dt>
          <dd>
            <Ext href="https://www.inaturalist.org/">iNaturalist</Ext> 中国境内研究级观察的统计。
            <span className="fine sources__meta">这是观察记录的分布，记录多不代表鸟多。</span>
          </dd>
        </div>
      </dl>
      <p className="fine">
        所有插图、录音和频谱都在构建时下载到本站，访客的浏览器不直连 iNaturalist。全部素材的逐条署名见{' '}
        <Ext href={NOTICE}>素材署名清单</Ext>。
      </p>

      <h2>电台怎么工作</h2>
      <p>
        窗外的麦克风把声音传给室内的树莓派，树莓派上的{' '}
        <Ext href="https://github.com/tphakala/birdnet-go">BirdNET-Go</Ext> 用{' '}
        <Ext href="https://birdnet.cornell.edu/">BirdNET</Ext>+ 3.0.1 模型认鸟，只在当地可能出现的鸟里找答案。把握高、又是本地常见的鸟自动放行；其余的要么人工听过确认，要么由第二个模型（Google Perch v2）独立听出同一种鸟，才会出现在<Link href="/station">电台页</Link>上。
      </p>

      <h2>AI 认鸟准不准</h2>
      <p>
        建站前先做了实测：88 条中国境内、经社区鉴定的鸟鸣录音（19 种常见鸟），开启地理过滤后的第一答案正确率：
      </p>
      <ul className="stats">
        <li>
          BirdNET 2.4（BirdNET-Go 默认模型）：<strong>64%</strong>
        </li>
        <li>
          BirdNET 3.0：<strong>82%</strong>
        </li>
        <li>
          BirdNET+ 3.0.1（电台实际使用）：<strong>83%</strong>
        </li>
      </ul>
      <p>
        约三分之一的录音里还会同时冒出另一种鸟，所以电台的识别结果要过关才公开。窗外的真实录音比这些近距离录音更难认。方法与局限见{' '}
        <Ext href={EVAL}>实测报告</Ext>。电台上线后，每种鸟在本站窗外的实测正确率见<Link href="/station">电台页</Link>底部，随人工复核持续更新。
      </p>

      <h2>隐私</h2>
      <p>
        访问统计使用 Cloudflare Web Analytics，不使用 cookie、不收集个人信息。电台公开的位置只到省份一级，不公开任何录音片段；录到人声的片段会直接丢弃。
      </p>

      <h2>致谢</h2>
      <p>
        <Ext href="https://birdnet.cornell.edu/">BirdNET</Ext>（康奈尔鸟类学实验室与开姆尼茨工业大学）、
        <Ext href="https://github.com/tphakala/birdnet-go">BirdNET-Go</Ext>、
        <Ext href="https://github.com/dopeytree/birdsong">Birdsong</Ext>、
        <Ext href="https://github.com/arnegiacomo/fugleramme">Fugleramme</Ext>；iNaturalist 的录音贡献者，维基百科与 eBird 的编者，Wikimedia Commons、Internet Archive 与生物多样性遗产图书馆（BHL）的数字化工作；以及「飞鸟电台 @ AI Hacker House」最初的启发。
      </p>
    </article>
  )
}

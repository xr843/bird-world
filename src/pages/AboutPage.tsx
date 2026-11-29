import type { SpeciesSource } from '../data/load'
import type { Species } from '../data/types'

const REPO = 'https://github.com/xr843/bird-world'

function Ext({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer">
      {children}
      <span className="sr-only">（新窗口）</span>
    </a>
  )
}

const NAME_REPORT = `${REPO}/blob/main/pipeline/reports/name_crosscheck.md`

/** 各中文名来源及其物种数，直接从数据里数，免得页面文字和数据对不上 */
export function zhSourceCounts(species: Species[]): [string, number][] {
  const m = new Map<string, number>()
  for (const s of species) m.set(s.zhSource, (m.get(s.zhSource) ?? 0) + 1)
  return [...m.entries()].sort((a, b) => b[1] - a[1])
}

export function AboutPage({ source, species }: { source: SpeciesSource; species: Species[] }) {
  const zhSources = zhSourceCounts(species)
  return (
    <article className="prose">
      <p className="eyebrow">关于</p>
      <h1 id="page-title" className="hero__title">关于这座图鉴</h1>
      <p>
        鸟类世界是一份开源的中国常见鸟中文图鉴，外加一座自建的窗外鸟鸣电台。它是{' '}
        <Ext href="https://insect-world.pages.dev">昆虫世界</Ext> 的姊妹项目，代码在{' '}
        <Ext href={REPO}>GitHub</Ext>，以 MIT 许可开源。
      </p>

      <aside className="note" aria-label="免责声明">
        <strong>未经专家核校</strong>
        站内文字由 AI 协助起草，尚未经鸟类学专家审读。中文名取自 iNaturalist 简体中文名，并与中国观鸟年报名录、BirdNET 中文标签交叉核对过（见下）；如发现错误，欢迎在 GitHub 提 issue。
      </aside>

      {source === 'fixture' ? (
        <aside className="note note--warn" aria-label="样例数据提示">
          <strong>当前为样例数据</strong>
          数据管线还没有产出正式的物种数据，页面上的数字和录音署名都是占位样例，不可引用。
        </aside>
      ) : null}

      <h2>数据来源与许可</h2>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">数据</th>
              <th scope="col">来源</th>
              <th scope="col">许可</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">中文名、分类</th>
              <td>
                中文名、目名、科名取自 <Ext href="https://www.inaturalist.org/">iNaturalist</Ext>
                {' 简体中文名（zh-CN），并与《中国观鸟年报-中国鸟类名录》v10.0 和 BirdNET 中文标签交叉核对。唯一的物种名分歧是环颈雉（年报作「雉鸡」）；大山雀一名取自中国观鸟年报名录。核对明细见 '}
                <Ext href={NAME_REPORT}>name_crosscheck.md</Ext>。
                <br />
                <span className="fine">
                  本站各来源物种数：{zhSources.map(([src, n]) => `${src} ${n} 种`).join('；')}
                </span>
              </td>
              <td>事实性名称，只取名称与学名对照</td>
            </tr>
            <tr>
              <th scope="row">插图</th>
              <td>
                <Ext href="https://github.com/arnegiacomo/fugleramme">Fugleramme</Ext> 的切图与 Wikimedia Commons：John Gould《亚洲鸟类》《欧洲鸟类》、《日本动物志》、清宫《鸟谱》、George Edwards 等 18–19 世纪图谱（
                <Ext href="https://www.biodiversitylibrary.org/">BHL</Ext> 数字化）
              </td>
              <td>CC BY-SA 4.0 或公有领域，逐张署名；缺图写「暂无插图」，不用 AI 生成</td>
            </tr>
            <tr>
              <th scope="row">鸣声录音与频谱</th>
              <td><Ext href="https://www.inaturalist.org/">iNaturalist</Ext> 研究级观察</td>
              <td>多为 CC BY-NC，逐条署名并链回原观察；构建时下载、本站自托管</td>
            </tr>
            <tr>
              <th scope="row">季节与省份分布</th>
              <td>iNaturalist、GBIF 统计接口</td>
              <td>汇总数字。这是观察记录的分布，记录多不代表鸟多</td>
            </tr>
            <tr>
              <th scope="row">识别模型</th>
              <td>
                监测站运行 <Ext href="https://birdnet.cornell.edu/">BirdNET</Ext>+ 3.0.1（经{' '}
                <Ext href="https://github.com/tphakala/birdnet-go">BirdNET-Go</Ext>
                {'）；下文 82% 的准确率实测用的是 BirdNET 3.0（经 birdnet Python 包）'}
              </td>
              <td>只在监测站本机运行，不随本站分发</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p className="fine">
        所有插图、录音和频谱都在构建时下载到本站，访客的浏览器不直连 iNaturalist 或 GBIF。
      </p>

      <h2>AI 认鸟准不准</h2>
      <p>
        {'建站前先做了一次实测：用 88 条中国境内、经社区鉴定的鸟鸣录音（19 种上海常见鸟），BirdNET 2.4（BirdNET-Go 默认模型）的第一答案正确率是 64%，BirdNET 3.0 是 82%（均开地理过滤，经 birdnet Python 包运行）。约三分之一的录音里还会同时冒出别的鸟。所以电台的识别结果必须经人工复核才公开。'}
        方法、各物种明细与局限见 <Ext href={`${REPO}/blob/main/eval/README.md`}>eval/README.md</Ext>。
      </p>

      <h2>致谢</h2>
      <p>
        <Ext href="https://birdnet.cornell.edu/">BirdNET</Ext>（康奈尔鸟类学实验室与开姆尼茨工业大学）、
        <Ext href="https://github.com/tphakala/birdnet-go">BirdNET-Go</Ext>、
        <Ext href="https://github.com/dopeytree/birdsong">Birdsong</Ext>、
        <Ext href="https://github.com/arnegiacomo/fugleramme">Fugleramme</Ext>，
        以及「飞鸟电台 @ AI Hacker House」最初的启发。鸣声录音来自 iNaturalist 的贡献者，逐条署名。
      </p>
    </article>
  )
}

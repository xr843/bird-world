/**
 * bird-world 的数据契约 —— 数据管线（pipeline/）产出、网站（src/）消费、电台（station/）引用。
 * 改这里的字段 = 三边一起改。
 */

/** 一张插图。只收公有领域或 CC 许可的 18–19 世纪图谱，不收 AI 生成图。 */
export interface Plate {
  /** 站内路径，如 /media/plates/pycnonotus-sinensis.webp */
  file: string
  /** 画家，如 "John Gould" */
  artist: string
  /** 出处书名，如 "The Birds of Asia" */
  work: string
  year?: string
  /** 许可证代码，如 "public-domain" / "cc-by-sa-4.0" */
  license: string
  /** 可点开核对的原始出处 */
  sourceUrl: string
  /** 经由哪个项目取得，如 "Fugleramme"（其切图另有许可） */
  via?: string
}

/** 一段鸣声录音（构建时下载、自托管）。 */
export interface Recording {
  /** 站内路径，如 /media/audio/pycnonotus-sinensis-1.mp3 */
  file: string
  /** 频谱图，站内路径 */
  spectrogram: string
  durationS: number
  /** iNaturalist 许可证代码，如 "cc-by-nc" */
  license: string
  /** 录音者署名（iNaturalist 用户名） */
  author: string
  /** 原观察页面，如 https://www.inaturalist.org/observations/123 */
  sourceUrl: string
  /** 录音地点（只到省/市一级） */
  place?: string
  /** 录音月份 1-12 */
  month?: number
  /** BirdNET 3.0 在这段剪辑里对目标鸟的最高置信度（0-1）；用来证明剪下的这段里确实是这只鸟 */
  modelConfidence?: number
}

export interface Taxon {
  sci: string
  zh: string
}

export interface Species {
  /** 学名转小写连字符，如 "pycnonotus-sinensis"，也是 URL 片段 */
  id: string
  /** 学名，以中文名录为准 */
  sci: string
  /** 简体中文名 */
  zh: string
  en: string
  /** 中文名的实际来源，如 "iNaturalist zh-CN"；只写真正取自的那份名录 */
  zhSource: string
  order: Taxon
  family: Taxon
  /** BirdNET 标签里指向本种的学名（含旧名/同义词），电台识别结果靠它对上本种 */
  birdnetLabels: string[]
  inatTaxonId: number
  /** 中国境内研究级观察记录的月份分布，下标 0 = 1 月 */
  months: number[]
  /** 中国境内记录最多的省份（最多 8 个） */
  provinces: { name: string; count: number }[]
  /** 中国境内研究级观察记录总数 */
  chinaObs: number
  plate: Plate | null
  recordings: Recording[]
  /** 名称或分类上需要说明的地方，如「BirdNET 仍用旧属名 Streptopelia」 */
  nameNote?: string
  /** 物种介绍：每一句都必须能在 sources 里找到依据（sourceIds 指向 sources 的下标）。AI 起草，未经专家审核 */
  intro?: {
    sentences: { text: string; sourceIds: number[] }[]
    sources: Source[]
  }
}

/** 介绍文字的出处。只收可公开访问、读者能点开核对的页面 */
export interface Source {
  /** 显示名，如「维基百科：白头鹎」 */
  title: string
  url: string
  /** 出处的许可（如 "CC BY-SA 4.0"），不知道就不填 */
  license?: string
}

/** 电台对外发布的数据（station/ 产出，网站读取 /station/feed.json）。只含复核过或高可信的记录。 */
export interface StationFeed {
  station: {
    name: string
    /** 只到城市一级 */
    city: string
    since: string
    model: string
    /** 演示数据（录音模拟的站、模拟的复核）。为 true 时网站必须显示演示横幅 */
    demo?: boolean
  }
  generatedAt: string
  detections: StationDetection[]
  /** 本站每个物种的人工复核结果，用来算实测正确率。sci/zh 供图鉴未收的物种显示名称；autoAt = 这种鸟当前的自动放行门槛（没有 = 只能人工确认） */
  speciesAccuracy: { speciesId: string; sci?: string; zh?: string; confirmed: number; rejected: number; autoAt?: number }[]
  /** 最近 14 天每天 AI 一共识别了多少条（本站时区日期，新的在前），含没公开的：让读者知道上墙的只是其中把过关的一部分。旧数据可无 */
  dailyTally?: { day: string; heard: number; published: number; pending: number }[]
  /** 最近 60 天每天每种鸟上墙的次数（只汇总次数；明细 detections 有上限会被截断，这里不会）。旧数据可无 */
  dailySpecies?: { day: string; speciesId: string; count: number }[]
  /** 每种上墙过的鸟：首次 / 最近一次、累计次数、按小时（本站时间，24 格）分布。旧数据可无 */
  speciesStats?: { speciesId: string; sci?: string; zh?: string; first: string; last: string; total: number; hours: number[] }[]
}

export interface StationDetection {
  speciesId: string
  sci: string
  /** 简体中文名（取自 BirdNET 3.0 中文标签；图鉴收录的物种以图鉴名为准） */
  zh?: string
  /** ISO 时间 */
  time: string
  confidence: number
  /** confirmed = 人工确认；auto = 高置信且当地常见，自动放行；agree = 两个独立模型（BirdNET + Perch）都听出这种鸟 */
  review: 'confirmed' | 'auto' | 'agree'
  /** 录音片段，站内路径（可无） */
  clip?: string
}

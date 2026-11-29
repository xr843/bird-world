import { useEffect, useRef, useState } from 'react'
import type { Recording } from '../data/types'
import { formatDuration, monthName } from '../lib/format'
import { licenseInfo } from '../lib/license'

export const AI_CHECK_NOTE =
  '「AI 核对」是把这段录音交给 BirdNET 3.0 跑一遍，它对本种给出的最高置信度。用来确认录音里确实有这种鸟，不代表录音质量，也不是专家鉴定。'

/** 同一时刻只放一段：开始播放时通知其他播放器停下 */
const STOP_OTHERS = 'bw:audio-start'

export function RecordingItem({ rec, index, speciesZh }: { rec: Recording; index: number; speciesZh: string }) {
  const audio = useRef<HTMLAudioElement>(null)
  const raf = useRef(0)
  const [playing, setPlaying] = useState(false)
  const [progress, setProgress] = useState(0)
  const [specFailed, setSpecFailed] = useState(false)
  const [error, setError] = useState(false)
  const lic = licenseInfo(rec.license)

  useEffect(() => {
    const onOther = (e: Event) => {
      if ((e as CustomEvent).detail !== audio.current) audio.current?.pause()
    }
    window.addEventListener(STOP_OTHERS, onOther)
    return () => {
      window.removeEventListener(STOP_OTHERS, onOther)
      cancelAnimationFrame(raf.current)
    }
  }, [])

  function tick() {
    const a = audio.current
    if (!a) return
    const d = Number.isFinite(a.duration) && a.duration > 0 ? a.duration : rec.durationS
    setProgress(d > 0 ? Math.min(1, a.currentTime / d) : 0)
    if (!a.paused) raf.current = requestAnimationFrame(tick)
  }

  async function toggle() {
    const a = audio.current
    if (!a) return
    if (a.paused) {
      window.dispatchEvent(new CustomEvent(STOP_OTHERS, { detail: a }))
      try {
        setError(false)
        await a.play()
      } catch {
        setError(true)
      }
    } else {
      a.pause()
    }
  }

  const label = `${playing ? '暂停' : '播放'}${speciesZh}鸣声 ${index + 1}`
  return (
    <li className="rec">
      <div className="rec__row">
        <button type="button" className={`play${playing ? ' is-playing' : ''}`} onClick={toggle} aria-label={label} aria-pressed={playing}>
          <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
            {playing ? <path d="M7 5h3.5v14H7zM13.5 5H17v14h-3.5z" /> : <path d="M8 5.5v13l10.5-6.5z" />}
          </svg>
        </button>
        <div className="rec__spec">
          {specFailed ? (
            <div className="rec__spec-fallback" aria-hidden="true" />
          ) : (
            <img
              loading="lazy"
              decoding="async"
              src={rec.spectrogram}
              alt={`鸣声 ${index + 1} 的频谱图`}
              onError={() => setSpecFailed(true)}
            />
          )}
          <span className="rec__head" style={{ left: `${progress * 100}%` }} hidden={progress === 0 && !playing} aria-hidden="true" />
        </div>
      </div>
      <p className="rec__meta">
        <span className="rec__num">鸣声 {index + 1}</span>
        <span>{formatDuration(rec.durationS)}</span>
        {rec.place ? <span>{rec.place}</span> : null}
        {rec.month ? <span>{monthName(rec.month - 1)}</span> : null}
        {typeof rec.modelConfidence === 'number' ? (
          <span className="rec__ai" title={AI_CHECK_NOTE}>
            AI 核对：BirdNET 3.0 认出本种 {Math.round(rec.modelConfidence * 100)}%
          </span>
        ) : null}
        {error ? <span className="rec__err" role="status">音频未能播放</span> : null}
      </p>
      <p className="credit" data-testid="recording-credit">
        <span className="credit__k">录音</span>
        {rec.author} · {lic.url ? (
          <a href={lic.url} target="_blank" rel="noopener noreferrer license">{lic.label}</a>
        ) : (
          lic.label
        )}
        {' · '}
        <a href={rec.sourceUrl} target="_blank" rel="noopener noreferrer">
          iNaturalist 原观察<span className="sr-only">（新窗口）</span>
        </a>
      </p>
      <audio
        ref={audio}
        src={rec.file}
        preload="none"
        onPlay={() => {
          setPlaying(true)
          raf.current = requestAnimationFrame(tick)
        }}
        onPause={() => {
          setPlaying(false)
          cancelAnimationFrame(raf.current)
        }}
        onEnded={() => {
          setPlaying(false)
          setProgress(0)
        }}
        onError={() => setError(true)}
      />
    </li>
  )
}

import { Headphones, Loader2, Trash2, VolumeX, ZoomIn, ZoomOut } from 'lucide-react'
import clsx from 'clsx'
import { memo, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import WaveSurfer from 'wavesurfer.js'
import { useT } from '../lib/i18n'
import type { TrackInfo } from '../lib/types'
import { useStudio } from '../store/useStudio'
import { SECTION_COLORS } from '../lib/sections'
import { usePlayhead } from '../lib/usePlayhead'

const HEADER_W = 190
const LANE_H = 76

const Waveform = memo(function Waveform({ peaks, duration, color, width }: { peaks: Float32Array; duration: number; color: string; width: number }) {
  const ref = useRef<HTMLDivElement>(null)
  const ws = useRef<WaveSurfer | null>(null)
  useEffect(() => {
    if (!ref.current) return
    ws.current = WaveSurfer.create({
      container: ref.current,
      height: LANE_H - 14,
      waveColor: color,
      progressColor: color,
      cursorWidth: 0,
      interact: false,
      normalize: false,
      barWidth: 2,
      barGap: 1,
      barRadius: 2,
      fillParent: true,
      peaks: [peaks],
      duration,
    })
    return () => {
      ws.current?.destroy()
      ws.current = null
    }
  }, [peaks, duration, color])
  return <div ref={ref} style={{ width }} className="pointer-events-none" />
})

function TrackHeader({ t }: { t: TrackInfo }) {
  const { setChannel, removeTrack } = useStudio()
  const tr = useT()
  return (
    <div className="flex h-full items-center gap-2 border-b border-edge px-2" style={{ height: LANE_H }}>
      <span className="h-12 w-1.5 rounded-full" style={{ background: t.color, boxShadow: `0 0 10px ${t.color}` }} />
      <div className="min-w-0 flex-1">
        <div className="truncate text-xs font-semibold text-slate-100">{t.name}</div>
        <div className="font-mono text-[9.5px] uppercase text-mist">{t.source.replace('_', ' ')} · {t.duration.toFixed(1)}s</div>
        <div className="mt-1 flex gap-1">
          <button
            className={clsx('rounded px-1.5 py-0.5 text-[10px] font-bold', t.mixer.mute ? 'bg-rose-500/80 text-white' : 'bg-panel3 text-mist hover:text-white')}
            onClick={() => setChannel(t.id, { mute: !t.mixer.mute })}
            title="Mute"
          >
            M
          </button>
          <button
            className={clsx('rounded px-1.5 py-0.5 text-[10px] font-bold', t.mixer.solo ? 'bg-amber-400 text-black' : 'bg-panel3 text-mist hover:text-white')}
            onClick={() => setChannel(t.id, { solo: !t.mixer.solo })}
            title="Solo"
          >
            S
          </button>
          {t.mixer.mute && <VolumeX size={12} className="mt-0.5 text-rose-400" />}
          {t.mixer.solo && <Headphones size={12} className="mt-0.5 text-amber-300" />}
        </div>
      </div>
      <button className="text-mist/50 hover:text-rose-400" onClick={() => removeTrack(t.id)} title={tr('Rimuovi traccia')}>
        <Trash2 size={12} />
      </button>
    </div>
  )
}

function Ruler({ duration, pxPerSec, bpm }: { duration: number; pxPerSec: number; bpm: number }) {
  const barS = (4 * 60) / bpm
  const bars = Math.ceil(duration / barS)
  const step = pxPerSec * barS < 28 ? 4 : pxPerSec * barS < 56 ? 2 : 1
  return (
    <div className="relative h-5 border-b border-edge bg-abyss">
      {Array.from({ length: bars + 1 }, (_, i) => (
        <div key={i} className="absolute top-0 h-full" style={{ left: i * barS * pxPerSec }}>
          <div className={clsx('h-full w-px', i % step === 0 ? 'bg-edge2' : 'bg-edge/40')} />
          {i % step === 0 && <span className="absolute left-1 top-0.5 font-mono text-[9px] text-mist">{i + 1}</span>}
        </div>
      ))}
    </div>
  )
}

function Playhead({ pxPerSec, follow, scroller }: { pxPerSec: number; follow: boolean; scroller: React.RefObject<HTMLDivElement | null> }) {
  const pos = usePlayhead()
  const x = pos * pxPerSec
  useEffect(() => {
    const el = scroller.current
    if (!follow || !el) return
    const view = el.clientWidth - HEADER_W
    const left = el.scrollLeft
    if (x < left || x > left + view - 40) el.scrollTo({ left: Math.max(0, x - 60) })
  }, [x, follow, scroller])
  return (
    <>
      <div className="pointer-events-none absolute inset-y-0 left-0 bg-white/[0.035]" style={{ width: x }} />
      <div className="pointer-events-none absolute inset-y-0 z-10 w-px bg-cyber shadow-cyber" style={{ left: x }}>
        <div className="absolute -left-[5px] -top-0 h-0 w-0 border-x-[5px] border-t-[7px] border-x-transparent border-t-cyber" />
      </div>
    </>
  )
}

export function Timeline() {
  const { tracks, peaks, settings, loadingAudio, isPlaying, seek, pxPerSec, setPxPerSec, activeJob } = useStudio()
  const tr = useT()
  const scroller = useRef<HTMLDivElement>(null)
  const [viewW, setViewW] = useState(800)
  const duration = Math.max(1, ...tracks.map((t) => t.duration))
  const fitPx = Math.max(4, (viewW - HEADER_W - 24) / duration)
  const px = pxPerSec || fitPx
  const width = Math.ceil(duration * px)

  useLayoutEffect(() => {
    const el = scroller.current
    if (!el) return
    const ro = new ResizeObserver(() => setViewW(el.clientWidth))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  const sections = useMemo(() => {
    const barS = (4 * 60) / settings.bpm
    const starts = settings.structure.map((_, i) => settings.structure.slice(0, i).reduce((a, x) => a + x.bars, 0))
    return settings.structure.map((s, i) => ({ ...s, start: starts[i] * barS, end: (starts[i] + s.bars) * barS }))
  }, [settings.structure, settings.bpm])

  const onSeek = (e: React.MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect()
    seek((e.clientX - rect.left) / px)
  }

  return (
    <section className="panel flex min-h-0 flex-1 flex-col overflow-hidden">
      <div className="flex items-center gap-3 border-b border-edge px-4 py-2">
        <span className="panel-title">{tr('Timeline multitraccia')}</span>
        <span className="chip">{tracks.length} {tr('tracce')}</span>
        {(loadingAudio || (activeJob && activeJob.kind === 'generate')) && (
          <span className="flex items-center gap-1 text-[11px] text-cyber-soft">
            <Loader2 size={12} className="animate-spin" /> {loadingAudio ? tr('decodifica audio…') : activeJob?.message}
          </span>
        )}
        <div className="ml-auto flex items-center gap-1">
          <button className="btn h-7 w-7 p-0" onClick={() => setPxPerSec(Math.max(4, px / 1.4))} title="Zoom out"><ZoomOut size={13} /></button>
          <button className="btn h-7 px-2 text-[10px]" onClick={() => setPxPerSec(0)} title={tr('Adatta')}>FIT</button>
          <button className="btn h-7 w-7 p-0" onClick={() => setPxPerSec(Math.min(400, px * 1.4))} title="Zoom in"><ZoomIn size={13} /></button>
        </div>
      </div>
      <div ref={scroller} className="relative min-h-0 flex-1 overflow-auto">
        {tracks.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center gap-2 text-mist">
            <div className="text-sm">{tr('Nessuna traccia.')}</div>
            <div className="text-xs">{tr('Scegli uno stile e premi')} <span className="text-neon-soft">GENERA</span>{tr(', oppure importa un file audio.')}</div>
          </div>
        ) : (
          <div className="flex" style={{ width: width + HEADER_W }}>
            <div className="sticky left-0 z-20 shrink-0 border-r border-edge bg-panel" style={{ width: HEADER_W }}>
              <div className="h-5 border-b border-edge bg-abyss" />
              <div className="flex h-6 items-center border-b border-edge px-2 text-[9.5px] uppercase tracking-widest text-mist">{tr('Sezioni')}</div>
              {tracks.map((t) => (
                <TrackHeader key={t.id} t={t} />
              ))}
            </div>
            <div className="relative grid-bg cursor-text" style={{ width }} onMouseDown={onSeek}>
              <Ruler duration={duration} pxPerSec={px} bpm={settings.bpm} />
              <div className="relative h-6 border-b border-edge">
                {sections.map((s, i) => (
                  <div
                    key={i}
                    className="absolute top-0.5 flex h-5 items-center overflow-hidden rounded px-1.5 text-[10px] font-semibold text-white/90"
                    style={{ left: s.start * px, width: Math.max(0, (s.end - s.start) * px - 2), background: `${SECTION_COLORS[s.type]}55`, borderLeft: `2px solid ${SECTION_COLORS[s.type]}` }}
                  >
                    <span className="truncate">{s.name}</span>
                  </div>
                ))}
              </div>
              {tracks.map((t) => (
                <div
                  key={t.id}
                  className={clsx('relative border-b border-edge py-[7px]', (t.mixer.mute || (tracks.some((x) => x.mixer.solo) && !t.mixer.solo)) && 'opacity-30')}
                  style={{ height: LANE_H, background: `linear-gradient(90deg, ${t.color}10, transparent 40%)` }}
                >
                  {peaks[t.id] ? (
                    <Waveform peaks={peaks[t.id]} duration={t.duration} color={t.color} width={Math.ceil(t.duration * px)} />
                  ) : (
                    <div className="h-full animate-pulse rounded bg-panel3/50" />
                  )}
                </div>
              ))}
              <Playhead pxPerSec={px} follow={isPlaying} scroller={scroller} />
            </div>
          </div>
        )}
      </div>
    </section>
  )
}

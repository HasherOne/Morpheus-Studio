import { Download, FileAudio } from 'lucide-react'
import clsx from 'clsx'
import { useEffect, useRef } from 'react'
import { engine } from '../lib/audioEngine'
import { faderToGain, formatDb, gainToDb } from '../lib/gain'
import { useT } from '../lib/i18n'
import type { TrackInfo } from '../lib/types'
import { useStudio } from '../store/useStudio'

/** Peak meters drawn straight to the DOM every frame (no React re-render). */
function useMeters() {
  const refs = useRef<Record<string, HTMLDivElement | null>>({})
  const holds = useRef<Record<string, number>>({})
  useEffect(() => {
    let raf = 0
    const loop = () => {
      const { tracks, master } = engine.levels()
      const all: Record<string, number> = { ...tracks, __master: master }
      for (const [id, el] of Object.entries(refs.current)) {
        if (!el) continue
        const db = gainToDb(all[id] ?? 0)
        const pct = Math.max(0, Math.min(1, (db + 48) / 51))
        const held = Math.max(pct, (holds.current[id] ?? 0) - 0.012)
        holds.current[id] = held
        el.style.height = `${(1 - held) * 100}%`
      }
      raf = requestAnimationFrame(loop)
    }
    raf = requestAnimationFrame(loop)
    return () => cancelAnimationFrame(raf)
  }, [])
  return refs
}

function Meter({ setRef }: { setRef: (el: HTMLDivElement | null) => void }) {
  return (
    <div className="relative h-full w-2 overflow-hidden rounded-sm bg-gradient-to-t from-emerald-400 via-amber-300 via-80% to-rose-500">
      <div ref={setRef} className="absolute inset-x-0 top-0 bg-[#07060c]" style={{ height: '100%' }} />
    </div>
  )
}

function Fader({ value, onChange, color }: { value: number; onChange: (v: number) => void; color: string }) {
  const tr = useT()
  return (
    <div className="relative flex h-full w-8 justify-center">
      <div className="absolute inset-y-1 w-1 rounded-full bg-black/80" />
      <div className="absolute w-3 border-t border-dashed border-edge2" style={{ bottom: `${(0.8 / 1.25) * 100}%` }} />
      <input
        type="range"
        min={0}
        max={1.25}
        step={0.005}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        onDoubleClick={() => onChange(0.8)}
        className="fader absolute h-full"
        style={{ '--thumb': color } as React.CSSProperties}
        aria-label="Volume"
        title={tr('Doppio click: 0 dB')}
      />
    </div>
  )
}

function PanKnob({ value, onChange }: { value: number; onChange: (v: number) => void }) {
  const tr = useT()
  const start = useRef<{ y: number; v: number } | null>(null)
  const angle = value * 135
  const label = Math.abs(value) < 0.02 ? 'C' : `${value < 0 ? 'L' : 'R'}${Math.round(Math.abs(value) * 100)}`
  return (
    <div className="flex flex-col items-center gap-0.5">
      <div
        className="relative h-8 w-8 cursor-ns-resize rounded-full border border-edge2 bg-gradient-to-b from-panel3 to-black shadow-inner"
        onPointerDown={(e) => {
          start.current = { y: e.clientY, v: value }
          e.currentTarget.setPointerCapture(e.pointerId)
        }}
        onPointerMove={(e) => {
          if (!start.current) return
          const v = Math.max(-1, Math.min(1, start.current.v + (start.current.y - e.clientY) / 80))
          onChange(Math.abs(v) < 0.03 ? 0 : v)
        }}
        onPointerUp={() => (start.current = null)}
        onDoubleClick={() => onChange(0)}
        title={tr('Pan (trascina / doppio click = centro)')}
      >
        <div className="absolute inset-0" style={{ transform: `rotate(${angle}deg)` }}>
          <div className="mx-auto mt-0.5 h-3 w-0.5 rounded-full bg-cyber shadow-cyber" />
        </div>
      </div>
      <span className="font-mono text-[9px] text-mist">{label}</span>
    </div>
  )
}

function Strip({ t, meterRef }: { t: TrackInfo; meterRef: (el: HTMLDivElement | null) => void }) {
  const setChannel = useStudio((s) => s.setChannel)
  const anySolo = useStudio((s) => s.tracks.some((x) => x.mixer.solo))
  const silent = t.mixer.mute || (anySolo && !t.mixer.solo)
  return (
    <div className={clsx('flex w-[86px] shrink-0 flex-col items-center gap-2 rounded-xl border border-edge bg-panel2 px-1.5 py-2', silent && 'opacity-60')}>
      <div className="h-1 w-full rounded-full" style={{ background: t.color, boxShadow: `0 0 8px ${t.color}` }} />
      <div className="w-full truncate text-center text-[11px] font-semibold text-slate-100" title={t.name}>{t.name}</div>
      <PanKnob value={t.mixer.pan} onChange={(pan) => setChannel(t.id, { pan })} />
      <div className="flex gap-1">
        <button
          className={clsx('h-5 w-6 rounded text-[10px] font-bold', t.mixer.mute ? 'bg-rose-500 text-white' : 'bg-panel3 text-mist hover:text-white')}
          onClick={() => setChannel(t.id, { mute: !t.mixer.mute })}
        >
          M
        </button>
        <button
          className={clsx('h-5 w-6 rounded text-[10px] font-bold', t.mixer.solo ? 'bg-amber-400 text-black' : 'bg-panel3 text-mist hover:text-white')}
          onClick={() => setChannel(t.id, { solo: !t.mixer.solo })}
        >
          S
        </button>
      </div>
      <div className="flex min-h-0 flex-1 items-stretch gap-1.5 py-1">
        <Fader value={t.mixer.volume} onChange={(volume) => setChannel(t.id, { volume })} color={t.color} />
        <Meter setRef={meterRef} />
      </div>
      <div className="lcd w-full py-0.5 text-center text-[10px]">{formatDb(gainToDb(faderToGain(t.mixer.volume)))} dB</div>
    </div>
  )
}

export function Mixer() {
  const { tracks, master, setMaster, exportMix } = useStudio()
  const tr = useT()
  const meters = useMeters()
  const bindMeter = (id: string) => (el: HTMLDivElement | null) => {
    meters.current[id] = el
  }
  return (
    <div className="flex h-full gap-2 overflow-x-auto p-3">
      {tracks.length === 0 && <div className="flex flex-1 items-center justify-center text-xs text-mist">{tr('Il mixer si popola quando generi o importi tracce.')}</div>}
      {tracks.map((t) => (
        <Strip key={t.id} t={t} meterRef={bindMeter(t.id)} />
      ))}
      <div className="ml-auto flex shrink-0 gap-2 pl-2">
        <div className="flex w-[96px] flex-col items-center gap-2 rounded-xl border border-neon/40 bg-gradient-to-b from-neon/10 to-panel2 px-2 py-2 shadow-neon">
          <div className="h-1 w-full rounded-full bg-gradient-to-r from-neon to-cyber" />
          <div className="text-[11px] font-bold tracking-widest text-neon-soft">MASTER</div>
          <div className="text-[9px] text-mist">limiter -1 dBFS</div>
          <div className="flex min-h-0 flex-1 items-stretch gap-1.5 py-1">
            <Fader value={master} onChange={setMaster} color="#b14bff" />
            <Meter setRef={bindMeter('__master')} />
          </div>
          <div className="lcd w-full py-0.5 text-center text-[10px]">{formatDb(gainToDb(faderToGain(master)))} dB</div>
        </div>
        <div className="flex w-[150px] flex-col gap-2 rounded-xl border border-edge bg-panel2 p-3">
          <span className="panel-title"><Download size={12} className="text-cyber" /> Export</span>
          <button className="btn btn-neon w-full justify-start" disabled={!tracks.length} onClick={() => void exportMix('wav')}>
            <FileAudio size={14} /> WAV 24-bit
          </button>
          <button className="btn btn-cyber w-full justify-start" disabled={!tracks.length} onClick={() => void exportMix('mp3')}>
            <FileAudio size={14} /> MP3 320k
          </button>
          <p className="mt-auto text-[10px] leading-snug text-mist">{tr('Il mixdown applica volume, pan, mute e solo correnti + master limiter.')}</p>
        </div>
      </div>
    </div>
  )
}

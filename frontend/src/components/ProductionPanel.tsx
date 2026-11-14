import { AudioWaveform, Drum, Loader2, Mic2, Scissors, Upload, Wand2 } from 'lucide-react'
import clsx from 'clsx'
import { useRef } from 'react'
import { useStudio, type Engine } from '../store/useStudio'

const ENGINES: { id: Engine; label: string; desc: string; step: number; modes: ('beat' | 'full')[] }[] = [
  { id: 'test_synth', label: 'Test Synth', desc: 'DSP procedurale · CPU · stems di test', step: 1, modes: ['beat', 'full'] },
  { id: 'musicgen', label: 'MusicGen-Large', desc: 'AudioCraft · fp16 · strumentali', step: 3, modes: ['beat'] },
  { id: 'ace_step', label: 'ACE-Step', desc: 'Beat + voce rappata · bf16', step: 3, modes: ['full'] },
  { id: 'yue', label: 'YuE', desc: 'Song completa lyrics-to-song · int8', step: 3, modes: ['full'] },
]

const JOB_LABELS: Record<string, string> = { generate: 'Generazione', lyrics: 'AI Lyricist', lyricist_pull: 'Download modello' }

export function ProductionPanel() {
  const { engineChoice, setEngineChoice, mode, setMode, separateStems, setSeparateStems, generate, activeJob, importFile, project } =
    useStudio()
  const fileRef = useRef<HTMLInputElement>(null)
  const busy = !!activeJob && activeJob.status !== 'done' && activeJob.status !== 'error'
  const generating = busy && activeJob?.kind === 'generate'

  return (
    <aside className="panel flex w-[290px] shrink-0 flex-col overflow-hidden">
      <div className="border-b border-edge px-4 py-3">
        <span className="panel-title"><AudioWaveform size={13} className="text-cyber" /> Beatmaker & Production</span>
      </div>
      <div className="flex-1 space-y-4 overflow-y-auto px-4 py-4">
        <div>
          <span className="panel-title">Output</span>
          <div className="mt-1.5 grid grid-cols-2 gap-1.5">
            {([
              ['beat', 'Solo Beat', <Drum key="d" size={15} />],
              ['full', 'Beat + Voce', <Mic2 key="m" size={15} />],
            ] as const).map(([m, label, icon]) => (
              <button
                key={m}
                onClick={() => setMode(m)}
                className={clsx(
                  'flex flex-col items-center gap-1 rounded-xl border py-2.5 text-xs font-semibold transition',
                  mode === m ? 'border-neon/70 bg-neon/15 text-white shadow-neon' : 'border-edge bg-abyss text-mist hover:text-white',
                )}
              >
                {icon}
                {label}
              </button>
            ))}
          </div>
        </div>

        <div>
          <span className="panel-title">Motore audio</span>
          <div className="mt-1.5 space-y-1">
            {ENGINES.map((e) => {
              const locked = e.step > 1
              return (
                <button
                  key={e.id}
                  disabled={locked}
                  onClick={() => setEngineChoice(e.id)}
                  className={clsx(
                    'w-full rounded-lg border px-2.5 py-1.5 text-left transition',
                    engineChoice === e.id ? 'border-cyber/60 bg-cyber/10' : 'border-edge bg-abyss',
                    locked ? 'cursor-not-allowed opacity-50' : 'hover:border-edge2',
                  )}
                >
                  <div className="flex items-center justify-between text-xs font-semibold text-slate-100">
                    {e.label}
                    {locked && <span className="chip text-[9px]">Step {e.step}</span>}
                  </div>
                  <div className="text-[10px] text-mist">{e.desc}</div>
                </button>
              )
            })}
          </div>
        </div>

        <label className="flex cursor-pointer items-center justify-between rounded-lg border border-edge bg-abyss px-2.5 py-2">
          <span className="flex items-center gap-2 text-xs">
            <Scissors size={13} className="text-neon-soft" />
            <span>
              Stem separation <span className="text-mist">(Demucs)</span>
              <div className="text-[10px] text-mist">Drums · Bass/808 · Melody · Vocals</div>
            </span>
          </span>
          <input type="checkbox" className="accent-[#b14bff]" checked={separateStems} onChange={(e) => setSeparateStems(e.target.checked)} />
        </label>

        <button
          onClick={() => void generate()}
          disabled={busy}
          className="group relative w-full overflow-hidden rounded-xl border border-neon/70 bg-gradient-to-r from-neon-deep/70 via-neon/40 to-cyber/40 py-3 text-sm font-bold tracking-wider text-white shadow-neon transition hover:brightness-125 disabled:opacity-70"
        >
          <span className="relative z-10 flex items-center justify-center gap-2">
            {generating ? <Loader2 size={16} className="animate-spin" /> : <Wand2 size={16} />}
            {generating ? 'GENERAZIONE…' : mode === 'beat' ? 'GENERA BEAT' : 'GENERA TRACCIA'}
          </span>
          {generating && <span className="absolute inset-y-0 w-1/3 animate-drift bg-gradient-to-r from-transparent via-white/25 to-transparent" />}
        </button>

        {activeJob && (
          <div className="rounded-xl border border-edge bg-abyss p-3">
            <div className="flex items-center justify-between text-[11px]">
              <span className="font-semibold text-slate-200">{JOB_LABELS[activeJob.kind] ?? 'Diagnostica'}</span>
              <span className={clsx('font-mono', activeJob.status === 'error' ? 'text-rose-400' : 'text-cyber-soft')}>
                {activeJob.status === 'error' ? 'errore' : `${Math.round(activeJob.progress * 100)}%`}
              </span>
            </div>
            <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-edge">
              <div className="h-full rounded-full bg-gradient-to-r from-neon to-cyber transition-[width] duration-300" style={{ width: `${activeJob.progress * 100}%` }} />
            </div>
            <div className="mt-1.5 truncate text-[10.5px] text-mist">{activeJob.error ?? activeJob.message ?? '…'}</div>
          </div>
        )}

        <div className="border-t border-edge pt-4">
          <span className="panel-title">Importa audio</span>
          <input
            ref={fileRef}
            type="file"
            accept=".wav,.mp3,.flac,.ogg,.aiff,.aif"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0]
              if (f) void importFile(f)
              e.target.value = ''
            }}
          />
          <button className="btn mt-1.5 w-full" disabled={!project} onClick={() => fileRef.current?.click()}>
            <Upload size={13} /> Aggiungi traccia (WAV/MP3/FLAC)
          </button>
        </div>
      </div>
    </aside>
  )
}

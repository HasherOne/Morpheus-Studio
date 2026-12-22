import { AlertTriangle, AudioWaveform, Cloud, Cpu, Crosshair, Drum, Eye, EyeOff, FileText, Layers, Loader2, Mic2, Scissors, ShieldCheck, Upload, Wand2 } from 'lucide-react'
import clsx from 'clsx'
import { useRef, useState } from 'react'
import { useT } from '../lib/i18n'
import { useStudio, type Engine } from '../store/useStudio'

type Mode = 'beat' | 'full'

const ENGINES: { id: Engine; node: string; label: string; desc: string; modes: Mode[] }[] = [
  { id: 'test_synth', node: 'test_synth', label: 'Test Synth', desc: 'DSP procedurale · CPU · stems di test', modes: ['beat', 'full'] },
  { id: 'musicgen', node: 'beatmaker', label: 'MusicGen-Large', desc: 'Stereo · fp16 · strumentali', modes: ['beat'] },
  { id: 'ace_step', node: 'full_song', label: 'ACE-Step 1.5', desc: 'Beat o Beat + Voce · bf16 · LM offload', modes: ['beat', 'full'] },
  { id: 'yue', node: 'yue', label: 'YuE2', desc: 'Song completa con voce · bf16 + fp8', modes: ['full'] },
  { id: 'minimax', node: 'minimax', label: 'MiniMax Music 3', desc: '~12 GB · Song completa FP8 · fino a 5 min', modes: ['full'] },
]

export function ProductionPanel() {
  const { engineChoice, setEngineChoice, mode, setMode, separateStems, setSeparateStems, qualityGate, setQualityGate, seedInput, setSeedInput, guidance, setGuidance, vocalTemp, setVocalTemp, vocalCot, setVocalCot, takes, setTakes, execution, setExecution, runpod, setRunpod, generate, activeJob, importFile, project, nodes } =
    useStudio()
  const tr = useT()
  const JOB_LABELS: Record<string, string> = { generate: tr('Generazione'), lyrics: 'AI Lyricist', lyricist_pull: tr('Download modello') }
  const [showKey, setShowKey] = useState(false)
  const nodeOf = (name: string) => nodes.find((n) => n.name === name)
  const usable = (e: (typeof ENGINES)[number]) => nodeOf(e.node)?.available !== false
  const demucs = nodeOf('stem_splitter')
  const demucsOk = demucs?.available !== false
  const vocalEngine = mode === 'full' && engineChoice !== 'test_synth'
  const lyricBars = (project?.lyrics.sections ?? []).reduce(
    (n, s) => n + s.text.split('\n').filter((l) => l.trim() && !/^flow\s*:/i.test(l.trim())).length,
    0,
  )
  const pickMode = (m: Mode) => {
    setMode(m)
    const current = ENGINES.find((e) => e.id === engineChoice)
    if (current && !current.modes.includes(m)) {
      const next = ENGINES.find((e) => e.id !== 'test_synth' && e.modes.includes(m) && usable(e)) ?? ENGINES[0]
      setEngineChoice(next.id)
    }
  }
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
          <span className="panel-title">{tr('Output')}</span>
          <div className="mt-1.5 grid grid-cols-2 gap-1.5">
            {([
              ['beat', tr('Solo Beat'), <Drum key="d" size={15} />],
              ['full', tr('Beat + Voce'), <Mic2 key="m" size={15} />],
            ] as const).map(([m, label, icon]) => (
              <button
                key={m}
                onClick={() => pickMode(m)}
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
          <span className="panel-title">{tr('Motore audio')}</span>
          <div className="mt-1.5 space-y-1">
            {ENGINES.map((e) => {
              const info = nodeOf(e.node)
              const missing = info?.available === false
              const wrongMode = !e.modes.includes(mode)
              const locked = missing || wrongMode
              return (
                <button
                  key={e.id}
                  disabled={locked}
                  title={missing ? (info?.availability_reason ?? '') : wrongMode ? `${tr('Non supporta')} "${mode === 'beat' ? tr('Solo Beat') : tr('Beat + Voce')}"` : info?.model_id}
                  onClick={() => setEngineChoice(e.id)}
                  className={clsx(
                    'w-full rounded-lg border px-2.5 py-1.5 text-left transition',
                    engineChoice === e.id ? 'border-cyber/60 bg-cyber/10' : 'border-edge bg-abyss',
                    locked ? 'cursor-not-allowed opacity-50' : 'hover:border-edge2',
                  )}
                >
                  <div className="flex items-center justify-between text-xs font-semibold text-slate-100">
                    {e.label}
                    {missing ? (
                      <span className="chip text-[9px]">{tr('da installare')}</span>
                    ) : (
                      info && info.est_vram_gb > 0 && <span className="font-mono text-[9px] text-mist">~{info.est_vram_gb} GB</span>
                    )}
                  </div>
                  <div className="text-[10px] text-mist">{missing ? info?.availability_reason : e.desc}</div>
                </button>
              )
            })}
          </div>
        </div>

        {engineChoice !== 'test_synth' && (
          <div>
            <span className="panel-title">{tr('Esecuzione')}</span>
            <div className="mt-1.5 grid grid-cols-2 gap-1.5">
              {([
                ['local', tr('Locale (GPU)'), <Cpu key="c" size={13} />],
                ['cloud', tr('Cloud (RunPod)'), <Cloud key="cl" size={13} />],
              ] as const).map(([v, label, icon]) => (
                <button
                  key={v}
                  onClick={() => setExecution(v)}
                  className={clsx(
                    'flex items-center justify-center gap-1.5 rounded-lg border py-1.5 text-[11px] font-semibold transition',
                    execution === v ? 'border-cyber/60 bg-cyber/15 text-white' : 'border-edge bg-abyss text-mist hover:text-white',
                  )}
                >
                  {icon}
                  {label}
                </button>
              ))}
            </div>
            {execution === 'cloud' && (
              <div className="mt-2 space-y-1.5 rounded-lg border border-edge bg-abyss p-2.5">
                <label className="block text-[10px] font-semibold text-mist">
                  RunPod Endpoint URL
                  <input
                    type="text"
                    value={runpod.url}
                    onChange={(e) => setRunpod({ url: e.target.value })}
                    placeholder="https://api.runpod.ai/v2/<endpoint_id>"
                    spellCheck={false}
                    className="mt-0.5 w-full rounded border border-edge bg-panel2 px-2 py-1 font-mono text-[10.5px] text-slate-200 outline-none placeholder:text-mist/50 focus:border-cyber/50"
                  />
                </label>
                <label className="block text-[10px] font-semibold text-mist">
                  RunPod API Key
                  <span className="mt-0.5 flex items-center gap-1 rounded border border-edge bg-panel2 px-2 py-1 focus-within:border-cyber/50">
                    <input
                      type={showKey ? 'text' : 'password'}
                      value={runpod.key}
                      onChange={(e) => setRunpod({ key: e.target.value })}
                      placeholder="••••••••"
                      spellCheck={false}
                      autoComplete="off"
                      className="min-w-0 flex-1 bg-transparent font-mono text-[10.5px] text-slate-200 outline-none placeholder:text-mist/50"
                    />
                    <button
                      type="button"
                      onClick={() => setShowKey(!showKey)}
                      className="shrink-0 text-mist transition hover:text-white"
                      title={showKey ? tr('Nascondi API key') : tr('Mostra API key')}
                    >
                      {showKey ? <EyeOff size={12} /> : <Eye size={12} />}
                    </button>
                  </span>
                </label>
                <div className="text-[9.5px] leading-snug text-mist">
                  {tr('Generazione su GPU cloud a piena precisione (YuE-7B / MiniMax Music 3 BF16). La separazione Demucs resta in locale.')}
                </div>
              </div>
            )}
          </div>
        )}

        {vocalEngine && (
          <div
            className={clsx(
              'flex items-start gap-2 rounded-lg border px-2.5 py-2 text-[10.5px]',
              lyricBars ? 'border-cyber/40 bg-cyber/5 text-cyber-soft' : 'border-amber-500/40 bg-amber-500/5 text-amber-300',
            )}
          >
            {lyricBars ? <FileText size={13} className="mt-px shrink-0" /> : <AlertTriangle size={13} className="mt-px shrink-0" />}
            {lyricBars
              ? `${tr("Voce dal testo dell'AI Lyricist:")} ${lyricBars} ${tr('barre inviate automaticamente al motore.')}`
              : tr('Nessun testo: scrivi o genera le barre nella scheda AI Lyricist prima di generare la voce.')}
          </div>
        )}

        <label className="flex cursor-pointer items-center justify-between rounded-lg border border-edge bg-abyss px-2.5 py-2">
          <span className="flex items-center gap-2 text-xs">
            <Scissors size={13} className="text-neon-soft" />
            <span>
              {tr('Separazione stem')} <span className="text-mist">(Demucs)</span>
              <div className="text-[10px] text-mist">Drums · Bass/808 · Melody · Vocals</div>
            </span>
          </span>
          <input
            type="checkbox"
            className="accent-[#b14bff]"
            disabled={engineChoice !== 'test_synth' && !demucsOk}
            title={demucsOk ? undefined : (demucs?.availability_reason ?? '')}
            checked={separateStems && (engineChoice === 'test_synth' || demucsOk)}
            onChange={(e) => setSeparateStems(e.target.checked)}
          />
        </label>

        {vocalEngine && (
          <label className="flex cursor-pointer items-center justify-between rounded-lg border border-edge bg-abyss px-2.5 py-2">
            <span className="flex items-center gap-2 text-xs">
              <ShieldCheck size={13} className="text-cyber" />
              <span>
                {tr('Controllo Qualità Voce')}
                <div className="text-[10px] text-mist">{tr('Whisper riascolta ogni blocco e ritenta una volta solo se la voce va in loop')}</div>
              </span>
            </span>
            <input
              type="checkbox"
              className="accent-[#b14bff]"
              checked={qualityGate}
              onChange={(e) => setQualityGate(e.target.checked)}
            />
          </label>
        )}

        {vocalEngine && (
          <div className="flex items-center justify-between rounded-lg border border-edge bg-abyss px-2.5 py-2 text-xs">
            <span className="flex items-center gap-2">
              <Layers size={13} className="text-cyber" />
              <span>
                {tr('Take')}
                <div className="text-[10px] text-mist">{tr('N take su seed diversi · Whisper sceglie il migliore')}</div>
              </span>
            </span>
            <select
              value={takes}
              onChange={(e) => setTakes(Number(e.target.value))}
              className="rounded border border-edge bg-abyss px-1.5 py-0.5 text-[11px] text-slate-200 outline-none"
              title={tr('Best-of-N: genera N take e tiene quella con più parole riconosciute')}
            >
              <option value={1}>1</option>
              <option value={3}>3</option>
              <option value={5}>5</option>
            </select>
          </div>
        )}

        {engineChoice === 'yue' && vocalEngine && (
          <div className="rounded-lg border border-edge bg-abyss px-2.5 py-2">
            <div className="flex items-center justify-between text-xs">
              <span className="flex items-center gap-2">
                <Crosshair size={13} className="text-cyber" />
                {tr('Aderenza al testo')}
              </span>
              <span className="font-mono text-[11px] text-cyber-soft">{guidance.toFixed(2)}×</span>
            </div>
            <input
              type="range" min={1} max={2.5} step={0.05} value={guidance}
              onChange={(e) => setGuidance(Number(e.target.value))}
              className="mt-1.5 w-full accent-[#b14bff]"
              title={tr('YuE2: più alto = il modello segue il testo invece di improvvisare (generazione più lenta)')}
            />
            <div className="text-[10px] text-mist">{tr('Più alto = segue il testo invece di improvvisare (più lento)')}</div>
            <div className="mt-2 flex items-center justify-between text-xs">
              <span>{tr('Creatività voce')}</span>
              <span className="font-mono text-[11px] text-cyber-soft">{vocalTemp.toFixed(2)}</span>
            </div>
            <input
              type="range" min={0.75} max={1.05} step={0.01} value={vocalTemp}
              onChange={(e) => setVocalTemp(Number(e.target.value))}
              className="mt-1.5 w-full accent-[#b14bff]"
              title={tr('YuE2: più basso = più fedele al testo, più alto = più libero')}
            />
            <div className="text-[10px] text-mist">{tr('Più basso = più fedele al testo, più alto = più libero')}</div>
            <div className="mt-2 flex items-center justify-between text-xs">
              <span>{tr('Piano melodico')}</span>
              <select
                value={vocalCot}
                onChange={(e) => setVocalCot(e.target.value as 'auto' | 'full' | 'melody' | 'off')}
                className="rounded border border-edge bg-abyss px-1.5 py-0.5 text-[11px] text-slate-200 outline-none"
                title={tr('YuE2: cosa pianifica il modello prima di cantare (melody può stabilizzare il groove)')}
              >
                <option value="auto">{tr('Auto')}</option>
                <option value="full">{tr('Completo')}</option>
                <option value="melody">{tr('Solo melodia')}</option>
                <option value="off">{tr('Spento')}</option>
              </select>
            </div>
          </div>
        )}

        <div className="flex items-center gap-2 rounded-lg border border-edge bg-abyss px-2.5 py-2">
          <span className="shrink-0 text-[11px] font-semibold text-mist">Seed</span>
          <input
            type="number"
            value={seedInput}
            onChange={(e) => setSeedInput(e.target.value)}
            placeholder={tr('vuoto = casuale')}
            className="min-w-0 flex-1 bg-transparent font-mono text-xs text-slate-200 outline-none placeholder:text-mist/60"
          />
          {(project?.renders?.length ?? 0) > 0 && (
            <button
              type="button"
              onClick={() => setSeedInput(String(project!.renders[project!.renders.length - 1].seed))}
              className="shrink-0 rounded border border-cyber/50 px-1.5 py-0.5 text-[10px] font-semibold text-cyber-soft transition hover:bg-cyber/10"
              title={tr("Usa il seed dell'ultimo render")}
            >
              {tr('Usa ultimo')}
            </button>
          )}
          <button
            type="button"
            onClick={() => setSeedInput('')}
            className="shrink-0 rounded px-1 text-xs text-mist transition hover:text-rose-400"
            title={tr('Svuota: torna al seed casuale')}
          >
            ×
          </button>
        </div>

        <button
          onClick={() => void generate()}
          disabled={busy || (vocalEngine && !lyricBars)}
          className="group relative w-full overflow-hidden rounded-xl border border-neon/70 bg-gradient-to-r from-neon-deep/70 via-neon/40 to-cyber/40 py-3 text-sm font-bold tracking-wider text-white shadow-neon transition hover:brightness-125 disabled:opacity-70"
        >
          <span className="relative z-10 flex items-center justify-center gap-2">
            {generating ? <Loader2 size={16} className="animate-spin" /> : <Wand2 size={16} />}
            {generating ? tr('GENERAZIONE…') : mode === 'beat' ? tr('GENERA BEAT') : tr('GENERA TRACCIA')}
          </span>
          {generating && <span className="absolute inset-y-0 w-1/3 animate-drift bg-gradient-to-r from-transparent via-white/25 to-transparent" />}
        </button>

        {activeJob && (
          <div className="rounded-xl border border-edge bg-abyss p-3">
            <div className="flex items-center justify-between text-[11px]">
              <span className="font-semibold text-slate-200">{JOB_LABELS[activeJob.kind] ?? tr('Diagnostica')}</span>
              <span className={clsx('font-mono', activeJob.status === 'error' ? 'text-rose-400' : 'text-cyber-soft')}>
                {activeJob.status === 'error' ? tr('errore') : `${Math.round(activeJob.progress * 100)}%`}
              </span>
            </div>
            <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-edge">
              <div className="h-full rounded-full bg-gradient-to-r from-neon to-cyber transition-[width] duration-300" style={{ width: `${activeJob.progress * 100}%` }} />
            </div>
            <div className="mt-1.5 truncate text-[10.5px] text-mist">{activeJob.error ?? activeJob.message ?? '…'}</div>
          </div>
        )}

        <div className="border-t border-edge pt-4">
          <span className="panel-title">{tr('Importa audio')}</span>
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
            <Upload size={13} /> {tr('Aggiungi traccia (WAV/MP3/FLAC)')}
          </button>
        </div>
      </div>
    </aside>
  )
}

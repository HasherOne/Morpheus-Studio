import { Download, Eraser, Feather, ListPlus, Loader2, RefreshCw, Sparkles, Wind } from 'lucide-react'
import clsx from 'clsx'
import { useMemo, useState } from 'react'
import { useT } from '../lib/i18n'
import { analyzeBars, cleanForVoice, RHYME_COLORS } from '../lib/lyrics'
import { lyricsFromStructure, useStudio } from '../store/useStudio'
import { SECTION_COLORS } from '../lib/sections'

function SectionEditor({ index }: { index: number }) {
  const tr = useT()
  const project = useStudio((s) => s.project)
  const structure = useStudio((s) => s.settings.structure)
  const setLyrics = useStudio((s) => s.setLyrics)
  const writing = useStudio((s) => s.writing)
  const generateLyrics = useStudio((s) => s.generateLyrics)
  const busy = useStudio((s) => !!s.activeJob)
  const ready = useStudio((s) => !!s.lyricist?.available)
  const range = useStudio((s) => s.catalog?.substyles.find((x) => x.id === s.settings.substyle)?.syllables)
  const sections = useMemo(() => lyricsFromStructure(structure, project?.lyrics.sections ?? []), [structure, project?.lyrics.sections])
  const sec = sections[index]
  const queued = !!writing?.targets.includes(index)
  const streaming = writing?.current === index
  const text = streaming ? writing.live : (sec?.text ?? '')
  const bars = useMemo(() => analyzeBars(text), [text])
  if (!sec) return null
  const target = structure[index]?.bars ?? 8
  const filled = bars.filter((b) => b.text.trim()).length
  const avg = filled ? Math.round(bars.reduce((a, b) => a + b.syllables, 0) / filled) : 0
  const hi = range ? range[1] + 2 : avg + 4
  const lo = range ? range[0] - 2 : 0

  return (
    <div
      className={clsx(
        'flex min-w-[340px] flex-1 flex-col rounded-xl border bg-panel2 transition-shadow',
        streaming ? 'border-neon/70 shadow-[0_0_18px_rgba(168,85,247,0.35)]' : queued ? 'border-neon/30' : 'border-edge',
      )}
    >
      <div className="border-b border-edge px-3 py-1.5">
        <div className="flex items-center gap-2">
          <span className="h-3 w-1 rounded-full" style={{ background: SECTION_COLORS[sec.type] }} />
          <span className="text-xs font-semibold">{sec.name}</span>
          <span className="chip whitespace-nowrap">{filled}/{target} {tr('barre')}</span>
          <span className="chip whitespace-nowrap" title={range ? `${tr('Target sottostile:')} ${range[0]}-${range[1]} ${tr('sillabe')}` : undefined}>
            ~{avg} sill/{tr('barra')}{range && <span className="text-mist/60">&nbsp;· {range[0]}-{range[1]}</span>}
          </span>
          {streaming && (
            <span className="ml-auto flex items-center gap-1 text-[10px] text-neon-soft">
              <Loader2 size={11} className="animate-spin" /> {tr('scrivo…')}
            </span>
          )}
        </div>
        {!streaming && (
          <div className="mt-1 flex justify-end gap-3">
            <button
              className="flex shrink-0 items-center gap-1 whitespace-nowrap text-[10px] text-mist hover:text-neon-soft disabled:opacity-40 disabled:hover:text-mist"
              disabled={busy || !ready || !filled || filled >= target}
              title={
                !ready ? tr('AI Lyricist non disponibile')
                  : !filled ? tr('Sezione vuota: usa Rigenera')
                  : filled >= target ? `${sec.name} ${tr('ha già')} ${target} ${tr('barre')}`
                  : `${tr('Tiene le')} ${filled} ${tr('barre scritte e aggiunge le')} ${target - filled} ${tr('mancanti (stessa storia, rime AABB)')}`
              }
              onClick={() => generateLyrics([index], true)}
            >
              <ListPlus size={11} /> {tr('Completa')}
            </button>
            <button
              className="flex shrink-0 items-center gap-1 whitespace-nowrap text-[10px] text-mist hover:text-neon-soft disabled:opacity-40 disabled:hover:text-mist"
              disabled={busy || !ready}
              title={ready ? `${tr('Riscrivi')} ${sec.name} ${tr("con l'AI Lyricist")}` : tr('AI Lyricist non disponibile')}
              onClick={() => generateLyrics([index])}
            >
              <RefreshCw size={11} className={clsx(queued && 'animate-spin')} /> {tr('Rigenera')}
            </button>
          </div>
        )}
      </div>
      <div className="relative flex min-h-0 flex-1 overflow-y-auto font-mono text-[12.5px] leading-6">
        <div className="w-11 shrink-0 select-none border-r border-edge py-1.5 text-right text-[10px] text-mist">
          {bars.map((b, i) => (
            <div key={i} className="flex h-6 items-center justify-end gap-1 pr-1.5">
              {b.syllables > 0 && (
                <span className={clsx(b.syllables > hi || b.syllables < lo ? 'text-amber-300' : 'text-mist')}>{b.syllables}</span>
              )}
            </div>
          ))}
        </div>
        <textarea
          className={clsx(
            'min-h-[9rem] flex-1 resize-none overflow-hidden bg-transparent px-3 py-1.5 text-slate-100 outline-none placeholder:text-mist/40',
            streaming && 'text-neon-soft',
          )}
          value={text}
          readOnly={queued}
          spellCheck={false}
          wrap="off"
          style={{ height: (Math.max(bars.length, target) + 1) * 24 + 12 }}
          placeholder={tr('Scrivi le tue barre qui… usa (yeah) o *skrt* per gli ad-libs')}
          onChange={(e) => {
            const next = sections.map((s, j) => (j === index ? { ...s, text: e.target.value } : s))
            setLyrics(next)
          }}
        />
        <div className="w-16 shrink-0 select-none border-l border-edge py-1.5 text-[10px]">
          {bars.map((b, i) => (
            <div key={i} className="flex h-6 items-center gap-1 px-1.5">
              {b.rhymeGroup >= 0 && (
                <span className="rounded px-1 font-bold text-black" style={{ background: RHYME_COLORS[b.rhymeGroup % RHYME_COLORS.length] }}>
                  {String.fromCharCode(65 + b.rhymeGroup)}
                </span>
              )}
              {b.internal > 0 && <span className="text-cyber" title={tr('Rime interne')}>◆{b.internal}</span>}
              {b.adlibs.length > 0 && <span className="text-neon-soft" title={b.adlibs.join(', ')}>✦</span>}
            </div>
          ))}
        </div>
      </div>
      {sec.flow && !streaming && (
        <div className="flex items-start gap-1.5 border-t border-edge px-3 py-1.5 text-[10.5px] text-cyber/90">
          <Wind size={11} className="mt-0.5 shrink-0" />
          <input
            className="flex-1 bg-transparent outline-none"
            value={sec.flow}
            readOnly={queued}
            title={tr('Suggerimento di flow')}
            onChange={(e) => setLyrics(sections.map((s, j) => (j === index ? { ...s, flow: e.target.value } : s)))}
          />
        </div>
      )}
    </div>
  )
}

function LyricistBar() {
  const tr = useT()
  const status = useStudio((s) => s.lyricist)
  const opts = useStudio((s) => s.lyricOpts)
  const setOpts = useStudio((s) => s.setLyricOpts)
  const refresh = useStudio((s) => s.refreshLyricist)
  const pull = useStudio((s) => s.pullModel)
  const busy = useStudio((s) => !!s.activeJob)
  const llms = status?.models.filter((m) => !/embed/i.test(m.name)) ?? []
  const missing = status?.ollama && opts.model && !llms.some((m) => m.name === opts.model || m.name === `${opts.model}:latest`)

  return (
    <div className="flex flex-wrap items-center gap-2 border-b border-edge bg-panel2/40 px-3 py-1.5 text-[11px]">
      <button
        className="flex items-center gap-1.5"
        onClick={() => refresh()}
        title={status?.reason ?? (status ? `Ollama ${status.version} · ${status.host}` : tr('Backend non raggiungibile'))}
      >
        <span className={clsx('h-2 w-2 rounded-full', status?.available ? 'bg-emerald-400' : status?.ollama ? 'bg-amber-400' : 'bg-rose-500')} />
        <span className="text-mist">{status?.ollama ? `Ollama ${status.version}` : tr('Ollama offline')}</span>
      </button>
      <select
        className="field h-6 w-44 py-0 text-[11px]"
        value={opts.model ?? ''}
        disabled={!status?.ollama}
        onChange={(e) => setOpts({ model: e.target.value })}
        title={tr('Modello LLM locale')}
      >
        {opts.model && !llms.some((m) => m.name === opts.model) && <option value={opts.model}>{opts.model}</option>}
        {llms.map((m) => (
          <option key={m.name} value={m.name}>
            {m.name} · {m.size_gb} GB
          </option>
        ))}
      </select>
      {missing && (
        <button className="chip border-amber-400/50 text-amber-300" disabled={busy} onClick={() => opts.model && pull(opts.model)}>
          <Download size={11} /> {tr('Scarica')} {opts.model}
        </button>
      )}
      <input
        className="field h-6 min-w-[160px] flex-1 py-0 text-[11px]"
        placeholder={tr('Tema / concept (es. riscatto dalla periferia, notte a Milano…)')}
        value={opts.theme}
        maxLength={400}
        onChange={(e) => setOpts({ theme: e.target.value })}
      />
      <select className="field h-6 w-16 py-0 text-[11px]" value={opts.language} onChange={(e) => setOpts({ language: e.target.value as 'it' | 'en' | 'fr' })}>
        <option value="it">IT</option>
        <option value="en">EN</option>
        <option value="fr">FR</option>
      </select>
      <label className="flex items-center gap-1 text-mist" title={tr('Creatività (temperature)')}>
        {tr('Crea')}
        <input
          type="range"
          min={0.3}
          max={1.3}
          step={0.05}
          value={opts.temperature}
          onChange={(e) => setOpts({ temperature: Number(e.target.value) })}
          className="w-16 accent-[#a855f7]"
        />
        <span className="w-7 tabular-nums">{opts.temperature.toFixed(2)}</span>
      </label>
      {status && !status.available && status.reason && <span className="text-amber-300">{status.reason}</span>}
    </div>
  )
}

export function LyricsEditor() {
  const tr = useT()
  const structure = useStudio((s) => s.settings.structure)
  const catalog = useStudio((s) => s.catalog)
  const substyle = useStudio((s) => s.settings.substyle)
  const generateLyrics = useStudio((s) => s.generateLyrics)
  const activeJob = useStudio((s) => s.activeJob)
  const ready = useStudio((s) => !!s.lyricist?.available)
  const project = useStudio((s) => s.project)
  const setLyrics = useStudio((s) => s.setLyrics)
  const lyricOpts = useStudio((s) => s.lyricOpts)
  const setLyricOpts = useStudio((s) => s.setLyricOpts)
  const phoneticOn = lyricOpts.language === 'it' && lyricOpts.phonetic
  const [sel, setSel] = useState<number | 'all'>('all')
  const cleanVoice = () => {
    const sections = lyricsFromStructure(structure, project?.lyrics.sections ?? [])
    setLyrics(sections.map((s, i) => (sel === 'all' || sel === i ? { ...s, text: cleanForVoice(s.text, lyricOpts.language) } : s)))
  }
  const style = catalog?.substyles.find((s) => s.id === substyle)
  const writingJob = activeJob?.kind === 'lyrics' ? activeJob : null

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-2 border-b border-edge px-3 py-2">
        <Feather size={13} className="text-neon" />
        <div className="flex gap-1 overflow-x-auto">
          <button className={clsx('chip', sel === 'all' && 'border-neon/60 text-neon-soft')} onClick={() => setSel('all')}>{tr('Tutte')}</button>
          {structure.map((s, i) => (
            <button key={i} className={clsx('chip whitespace-nowrap', sel === i && 'border-neon/60 text-neon-soft')} onClick={() => setSel(i)}>
              {s.name}
            </button>
          ))}
        </div>
        <div className="ml-auto flex items-center gap-2">
          {writingJob ? (
            <span className="flex items-center gap-2 text-[10.5px] text-neon-soft">
              <Loader2 size={12} className="animate-spin" />
              {writingJob.message}
              <span className="h-1 w-20 overflow-hidden rounded bg-edge">
                <span className="block h-full bg-gradient-to-r from-neon to-cyber" style={{ width: `${Math.round(writingJob.progress * 100)}%` }} />
              </span>
            </span>
          ) : (
            style && <span className="hidden text-[10.5px] text-mist xl:inline">Flow {style.label}: {style.flow}</span>
          )}
          <button
            className="btn h-7 text-[11px] disabled:opacity-50"
            disabled={!!activeJob}
            title={tr('Toglie gli ad-libs e marca il respiro: virgola sulle rime sospese, punto a chiusura')}
            onClick={cleanVoice}
          >
            <Eraser size={12} /> {tr('Pulisci per Voce')}
          </button>
          <label
            className={`chip h-7 cursor-pointer select-none text-[11px] ${phoneticOn ? 'border-cyan-400/60 text-cyan-300' : 'text-zinc-500'} ${lyricOpts.language !== 'it' ? 'cursor-not-allowed opacity-50' : ''}`}
            title={tr("Dizione Fonetica AI: prima di ACE-Step/YuE2 il modello Ollama selezionato segna gli accenti (si-nò-nimo) sul testo inviato al motore. L'editor resta invariato.")}
          >
            <input
              type="checkbox"
              className="accent-cyan-400"
              checked={phoneticOn}
              disabled={lyricOpts.language !== 'it' || !!activeJob}
              onChange={(e) => setLyricOpts({ phonetic: e.target.checked })}
            />
            Fonetica Pro
          </label>
          <button
            className="btn btn-neon h-7 text-[11px] disabled:opacity-50"
            disabled={!!activeJob || !ready}
            title={sel === 'all' ? tr("Scrivi tutte le sezioni con l'AI Lyricist") : `${tr('Scrivi')} ${structure[sel]?.name}`}
            onClick={() => generateLyrics(sel === 'all' ? undefined : [sel])}
          >
            <Sparkles size={12} /> {sel === 'all' ? tr('Genera testo') : `${tr('Genera')} ${structure[sel]?.name ?? ''}`}
          </button>
        </div>
      </div>
      <LyricistBar />
      <div className="flex min-h-0 flex-1 gap-2 overflow-auto p-2">
        {sel === 'all' ? structure.map((_, i) => <SectionEditor key={i} index={i} />) : <SectionEditor index={sel} />}
      </div>
      <div className="flex gap-4 border-t border-edge px-3 py-1 text-[10px] text-mist">
        <span><b className="text-slate-300">n</b> {tr('= sillabe/barra (giallo = fuori target)')}</span>
        <span><b className="text-slate-300">A/B</b> {tr('= schema rime finali')}</span>
        <span><b className="text-cyber">◆</b> {tr('= rime interne')}</span>
        <span><b className="text-neon-soft">✦</b> {tr('= ad-libs')}</span>
        <span><b className="text-cyber">≋</b> = flow</span>
      </div>
    </div>
  )
}

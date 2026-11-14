import { Feather, Lock, RefreshCw, Sparkles } from 'lucide-react'
import clsx from 'clsx'
import { useMemo, useState } from 'react'
import { analyzeBars, RHYME_COLORS } from '../lib/lyrics'
import { lyricsFromStructure, useStudio } from '../store/useStudio'
import { SECTION_COLORS } from '../lib/sections'

function SectionEditor({ index }: { index: number }) {
  const project = useStudio((s) => s.project)
  const structure = useStudio((s) => s.settings.structure)
  const setLyrics = useStudio((s) => s.setLyrics)
  const sections = useMemo(() => lyricsFromStructure(structure, project?.lyrics.sections ?? []), [structure, project?.lyrics.sections])
  const sec = sections[index]
  const bars = useMemo(() => analyzeBars(sec?.text ?? ''), [sec?.text])
  if (!sec) return null
  const target = structure[index]?.bars ?? 8
  const filled = bars.filter((b) => b.text.trim()).length
  const avg = filled ? Math.round(bars.reduce((a, b) => a + b.syllables, 0) / filled) : 0

  return (
    <div className="flex min-w-[340px] flex-1 flex-col rounded-xl border border-edge bg-panel2">
      <div className="flex items-center gap-2 border-b border-edge px-3 py-1.5">
        <span className="h-3 w-1 rounded-full" style={{ background: SECTION_COLORS[sec.type] }} />
        <span className="text-xs font-semibold">{sec.name}</span>
        <span className="chip">{filled}/{target} barre</span>
        <span className="chip">~{avg} sill/barra</span>
        <button className="ml-auto flex items-center gap-1 text-[10px] text-mist/60" disabled title="Disponibile con l'AI Lyricist (Step 2)">
          <RefreshCw size={11} /> Rigenera <Lock size={9} />
        </button>
      </div>
      <div className="relative flex min-h-0 flex-1 overflow-y-auto font-mono text-[12.5px] leading-6">
        <div className="w-11 shrink-0 select-none border-r border-edge py-1.5 text-right text-[10px] text-mist">
          {bars.map((b, i) => (
            <div key={i} className="flex h-6 items-center justify-end gap-1 pr-1.5">
              {b.syllables > 0 && <span className={clsx(b.syllables > avg + 4 ? 'text-amber-300' : 'text-mist')}>{b.syllables}</span>}
            </div>
          ))}
        </div>
        <textarea
          className="min-h-[9rem] flex-1 resize-none overflow-hidden bg-transparent px-3 py-1.5 text-slate-100 outline-none placeholder:text-mist/40"
          value={sec.text}
          spellCheck={false}
          wrap="off"
          style={{ height: (Math.max(bars.length, target) + 1) * 24 + 12 }}
          placeholder={'Scrivi le tue barre qui… usa (yeah) o *skrt* per gli ad-libs'}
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
              {b.internal > 0 && <span className="text-cyber" title="Rime interne">◆{b.internal}</span>}
              {b.adlibs.length > 0 && <span className="text-neon-soft" title={b.adlibs.join(', ')}>✦</span>}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

export function LyricsEditor() {
  const structure = useStudio((s) => s.settings.structure)
  const catalog = useStudio((s) => s.catalog)
  const substyle = useStudio((s) => s.settings.substyle)
  const [sel, setSel] = useState<number | 'all'>('all')
  const style = catalog?.substyles.find((s) => s.id === substyle)

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-2 border-b border-edge px-3 py-2">
        <Feather size={13} className="text-neon" />
        <div className="flex gap-1 overflow-x-auto">
          <button className={clsx('chip', sel === 'all' && 'border-neon/60 text-neon-soft')} onClick={() => setSel('all')}>Tutte</button>
          {structure.map((s, i) => (
            <button key={i} className={clsx('chip whitespace-nowrap', sel === i && 'border-neon/60 text-neon-soft')} onClick={() => setSel(i)}>
              {s.name}
            </button>
          ))}
        </div>
        <div className="ml-auto flex items-center gap-2">
          {style && <span className="hidden text-[10.5px] text-mist xl:inline">Flow {style.label}: {style.flow}</span>}
          <button className="btn h-7 text-[11px] opacity-60" disabled title="AI Lyricist (Llama-3.1-8B int4) — Step 2">
            <Sparkles size={12} /> Genera testo <Lock size={10} />
          </button>
        </div>
      </div>
      <div className="flex min-h-0 flex-1 gap-2 overflow-auto p-2">
        {sel === 'all' ? structure.map((_, i) => <SectionEditor key={i} index={i} />) : <SectionEditor index={sel} />}
      </div>
      <div className="flex gap-4 border-t border-edge px-3 py-1 text-[10px] text-mist">
        <span><b className="text-slate-300">n</b> = sillabe/barra</span>
        <span><b className="text-slate-300">A/B</b> = schema rime finali</span>
        <span><b className="text-cyber">◆</b> = rime interne</span>
        <span><b className="text-neon-soft">✦</b> = ad-libs</span>
      </div>
    </div>
  )
}

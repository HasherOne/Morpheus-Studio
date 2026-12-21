import { ArrowDown, ArrowUp, Plus, SlidersHorizontal, Sparkles, X } from 'lucide-react'
import clsx from 'clsx'
import { useT } from '../lib/i18n'
import { useStudio } from '../store/useStudio'
import type { Section, SectionType } from '../lib/types'
import { SECTION_COLORS, SECTION_LABEL } from '../lib/sections'

function StructureEditor() {
  const structure = useStudio((s) => s.settings.structure)
  const setStructure = useStudio((s) => s.setStructure)
  const bpm = useStudio((s) => s.settings.bpm)
  const tr = useT()
  const totalBars = structure.reduce((a, s) => a + s.bars, 0)
  const seconds = (totalBars * 4 * 60) / bpm

  const update = (i: number, patch: Partial<Section>) =>
    setStructure(structure.map((s, j) => (j === i ? { ...s, ...patch } : s)))
  const move = (i: number, d: number) => {
    const j = i + d
    if (j < 0 || j >= structure.length) return
    const next = [...structure]
    ;[next[i], next[j]] = [next[j], next[i]]
    setStructure(next)
  }
  const add = (type: SectionType) => {
    const count = structure.filter((s) => s.type === type).length + 1
    const name = type === 'verse' || type === 'chorus' ? `${SECTION_LABEL[type]} ${count}` : SECTION_LABEL[type]
    setStructure([...structure, { name, type, bars: type === 'intro' || type === 'outro' ? 4 : 8 }])
  }

  return (
    <div>
      <div className="mb-2 flex items-center justify-between">
        <span className="panel-title">{tr('Struttura brano')}</span>
        <span className="font-mono text-[10px] text-mist">
          {totalBars} bar · {Math.floor(seconds / 60)}:{String(Math.round(seconds % 60)).padStart(2, '0')}
        </span>
      </div>
      <div className="mb-2 flex h-2 overflow-hidden rounded-full">
        {structure.map((s, i) => (
          <div key={i} style={{ flex: s.bars, background: SECTION_COLORS[s.type] }} className="border-r border-void last:border-0" />
        ))}
      </div>
      <div className="space-y-1">
        {structure.map((s, i) => (
          <div key={i} className="group flex items-center gap-1.5 rounded-lg border border-edge bg-abyss px-1.5 py-1">
            <span className="h-5 w-1 rounded-full" style={{ background: SECTION_COLORS[s.type] }} />
            <input
              className="min-w-0 flex-1 bg-transparent text-xs text-slate-200 outline-none"
              value={s.name}
              onChange={(e) => update(i, { name: e.target.value })}
            />
            <select
              className="rounded bg-panel2 px-1 py-0.5 text-[10px] text-mist outline-none"
              value={s.type}
              onChange={(e) => update(i, { type: e.target.value as SectionType })}
            >
              {Object.entries(SECTION_LABEL).map(([k, v]) => (
                <option key={k} value={k}>{v}</option>
              ))}
            </select>
            <input
              type="number"
              min={1}
              max={64}
              className="w-10 rounded bg-panel2 px-1 py-0.5 text-center font-mono text-[11px] outline-none"
              value={s.bars}
              onChange={(e) => update(i, { bars: Math.max(1, Math.min(64, Number(e.target.value) || 1)) })}
              title={tr('Battute')}
            />
            <div className="flex opacity-40 group-hover:opacity-100">
              <button className="p-0.5 hover:text-cyber" onClick={() => move(i, -1)} title={tr('Su')}><ArrowUp size={11} /></button>
              <button className="p-0.5 hover:text-cyber" onClick={() => move(i, 1)} title={tr('Giù')}><ArrowDown size={11} /></button>
              <button
                className="p-0.5 hover:text-rose-400 disabled:opacity-30"
                disabled={structure.length <= 1}
                onClick={() => setStructure(structure.filter((_, j) => j !== i))}
                title={tr('Rimuovi')}
              >
                <X size={11} />
              </button>
            </div>
          </div>
        ))}
      </div>
      <div className="mt-2 flex flex-wrap gap-1">
        {(Object.keys(SECTION_LABEL) as SectionType[]).map((t) => (
          <button key={t} className="chip hover:border-neon/50 hover:text-neon-soft" onClick={() => add(t)}>
            <Plus size={9} /> {SECTION_LABEL[t]}
          </button>
        ))}
      </div>
    </div>
  )
}

export function StylePanel() {
  const catalog = useStudio((s) => s.catalog)
  const settings = useStudio((s) => s.settings)
  const { setGenre, applySubstyle, setSettings } = useStudio()
  const tr = useT()
  if (!catalog) return <aside className="panel m-2 w-[300px] animate-pulse" />

  const [root, ...modeParts] = settings.key.split(' ')
  const mode = modeParts.join(' ') || 'Minor'
  const subs = catalog.substyles.filter((s) => s.genres.includes(settings.genre))
  const current = catalog.substyles.find((s) => s.id === settings.substyle)
  const fill = ((settings.bpm - 60) / 120) * 100

  return (
    <aside className="panel flex w-[300px] shrink-0 flex-col overflow-hidden">
      <div className="flex items-center justify-between border-b border-edge px-4 py-3">
        <span className="panel-title"><SlidersHorizontal size={13} className="text-neon" /> {tr('Stile & Sottogenere')}</span>
      </div>
      <div className="flex-1 space-y-5 overflow-y-auto px-4 py-4">
        <div className="grid grid-cols-3 gap-1 rounded-xl border border-edge bg-abyss p-1">
          {catalog.genres.map((g) => (
            <button
              key={g}
              onClick={() => setGenre(g)}
              className={clsx(
                'rounded-lg py-1.5 text-xs font-semibold tracking-wide transition',
                settings.genre === g ? 'bg-gradient-to-br from-neon/40 to-cyber/20 text-white shadow-neon' : 'text-mist hover:text-white',
              )}
            >
              {g}
            </button>
          ))}
        </div>

        <div className="space-y-1.5">
          <span className="panel-title">{tr('Sottostili')}</span>
          {subs.map((s) => (
            <button
              key={s.id}
              onClick={() => applySubstyle(s.id)}
              className={clsx(
                'group relative w-full overflow-hidden rounded-xl border px-3 py-2 text-left transition',
                settings.substyle === s.id ? 'border-transparent bg-panel3' : 'border-edge bg-abyss hover:border-edge2',
              )}
              style={settings.substyle === s.id ? { boxShadow: `0 0 0 1px ${s.color}, 0 0 18px ${s.color}40` } : undefined}
            >
              <div className="flex items-center justify-between">
                <span className="text-[13px] font-semibold text-slate-100">{s.label}</span>
                <span className="font-mono text-[10px] text-mist">{s.bpm} · {s.key.replace(' Minor', 'm').replace(' Major', '')}</span>
              </div>
              <div className="mt-0.5 line-clamp-1 text-[10.5px] text-mist">{s.prompt}</div>
              <span className="absolute left-0 top-0 h-full w-0.5" style={{ background: s.color }} />
            </button>
          ))}
        </div>

        <div>
          <div className="mb-1.5 flex items-center justify-between">
            <span className="panel-title">BPM</span>
            <input
              type="number"
              min={60}
              max={180}
              value={settings.bpm}
              onChange={(e) => setSettings({ bpm: Math.max(60, Math.min(180, Number(e.target.value) || 60)) })}
              className="lcd w-16 py-0.5 text-center text-sm outline-none"
            />
          </div>
          <input
            type="range"
            min={60}
            max={180}
            value={settings.bpm}
            onChange={(e) => setSettings({ bpm: Number(e.target.value) })}
            className="slider w-full"
            style={{ '--fill': `${fill}%` } as React.CSSProperties}
          />
          <div className="mt-1 flex justify-between font-mono text-[9px] text-mist"><span>60</span><span>120</span><span>180</span></div>
        </div>

        <div>
          <span className="panel-title mb-1.5">{tr('Tonalità (Key)')}</span>
          <div className="mt-1.5 grid grid-cols-6 gap-1">
            {catalog.key_roots.map((r) => (
              <button
                key={r}
                onClick={() => setSettings({ key: `${r} ${mode}` })}
                className={clsx(
                  'rounded-md border py-1 font-mono text-[11px] transition',
                  root === r ? 'border-cyber/70 bg-cyber/15 text-cyber-soft shadow-cyber' : r.includes('#') ? 'border-edge bg-black/60 text-mist hover:text-white' : 'border-edge bg-panel2 text-slate-300 hover:text-white',
                )}
              >
                {r}
              </button>
            ))}
          </div>
          <select className="field mt-2 py-1 text-xs" value={mode} onChange={(e) => setSettings({ key: `${root} ${e.target.value}` })}>
            {catalog.scales.map((sc) => (
              <option key={sc}>{sc}</option>
            ))}
          </select>
        </div>

        <StructureEditor />

        <div>
          <span className="panel-title"><Sparkles size={12} className="text-cyber" /> {tr('Prompt sonoro')}</span>
          <textarea
            className="field mt-1.5 h-20 resize-none text-xs leading-relaxed"
            value={settings.prompt}
            onChange={(e) => setSettings({ prompt: e.target.value })}
          />
          {current && (
            <div className="mt-1.5 rounded-lg border border-edge bg-abyss p-2 text-[10.5px] leading-relaxed text-mist">
              <span className="font-semibold text-neon-soft">Flow:</span> {current.flow}
              <div className="mt-1 flex flex-wrap gap-1">
                {current.adlibs.map((a) => (
                  <span key={a} className="chip italic text-cyber-soft">*{a}*</span>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </aside>
  )
}

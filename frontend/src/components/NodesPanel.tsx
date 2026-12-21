import { BrainCircuit, CircleDot, Lock, Zap } from 'lucide-react'
import clsx from 'clsx'
import { useState } from 'react'
import { useT } from '../lib/i18n'
import type { NodeStateName } from '../lib/types'
import { useStudio } from '../store/useStudio'

const STATE_STYLE: Record<NodeStateName, string> = {
  dormant: 'text-mist border-edge',
  loading: 'text-amber-300 border-amber-400/60 animate-pulse',
  active: 'text-cyber border-cyber/70 shadow-cyber',
  releasing: 'text-neon-soft border-neon/60 animate-pulse',
  error: 'text-rose-400 border-rose-500/60',
}

const fmt = (v: number | null | undefined, unit: string, d = 2) => (v == null ? '—' : `${v.toFixed(d)}${unit}`)

export function NodesPanel() {
  const { nodes, nodeHistory, system, fireProbe, probeResult, activeJob } = useStudio()
  const tr = useT()
  const [size, setSize] = useState(4)
  const vram = system?.gpu?.vram_total_gb ?? 16

  return (
    <div className="flex h-full gap-3 overflow-hidden p-3">
      <div className="grid min-w-0 flex-1 auto-rows-min grid-cols-[repeat(auto-fill,minmax(240px,1fr))] gap-2 overflow-y-auto">
        {nodes.map((n) => (
          <div key={n.name} className={clsx('rounded-xl border bg-panel2 p-2.5 transition', STATE_STYLE[n.runtime.state])}>
            <div className="flex items-center gap-2">
              <BrainCircuit size={14} />
              <span className="truncate text-xs font-semibold text-slate-100">{n.label}</span>
              <span className="ml-auto flex items-center gap-1 font-mono text-[9.5px] uppercase">
                <CircleDot size={9} /> {n.runtime.state}
              </span>
            </div>
            <div className="mt-1 truncate font-mono text-[10px] text-mist" title={n.model_id}>{n.model_id}</div>
            <div className="mt-1.5 flex flex-wrap gap-1">
              <span className="chip text-cyber-soft">{n.precision}</span>
              <span className="chip">~{n.est_vram_gb} GB</span>
              <span className="chip">{n.device_preference}</span>
              {n.step > 1 && <span className="chip text-amber-300"><Lock size={8} /> Step {n.step}</span>}
            </div>
            <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-black/60" title={tr('Stima VRAM rispetto a 16 GB')}>
              <div className="h-full bg-gradient-to-r from-neon to-cyber" style={{ width: `${Math.min(100, (n.est_vram_gb / vram) * 100)}%` }} />
            </div>
            <div className="mt-1.5 grid grid-cols-4 gap-1 font-mono text-[9.5px] text-mist">
              <span title={tr('Attivazioni')}>×{n.runtime.activations}</span>
              <span title={tr('Load')}>L {fmt(n.runtime.last_load_s, 's')}</span>
              <span title={tr('Compute')}>C {fmt(n.runtime.last_compute_s, 's')}</span>
              <span title={tr('Release + purge')}>R {fmt(n.runtime.last_release_s, 's', 3)}</span>
            </div>
            {!n.available && n.availability_reason && <div className="mt-1 text-[9.5px] text-amber-300/80">{n.availability_reason}</div>}
            {n.runtime.last_error && <div className="mt-1 truncate text-[9.5px] text-rose-400">{n.runtime.last_error}</div>}
          </div>
        ))}
      </div>

      <div className="flex w-[320px] shrink-0 flex-col gap-2">
        <div className="rounded-xl border border-edge bg-panel2 p-2.5">
          <span className="panel-title"><Zap size={12} className="text-cyber" /> Tensor Probe (fp16 / fp8)</span>
          <p className="mt-1 text-[10px] leading-snug text-mist">
            {tr('Attiva un nodo che alloca')} {size} {tr('GB in VRAM, esegue GEMM sui Tensor Core e rilascia tutto con empty_cache + gc.collect.')}
          </p>
          <div className="mt-2 flex items-center gap-2">
            <input type="range" min={1} max={12} value={size} onChange={(e) => setSize(Number(e.target.value))} className="slider flex-1" style={{ '--fill': `${((size - 1) / 11) * 100}%` } as React.CSSProperties} />
            <span className="lcd w-14 py-0.5 text-center text-xs">{size} GB</span>
          </div>
          <button className="btn btn-cyber mt-2 w-full" disabled={!!activeJob} onClick={() => void fireProbe(size)}>
            <Zap size={13} /> Fire node
          </button>
          {probeResult && (
            <pre className="mt-2 max-h-24 overflow-auto rounded bg-black/60 p-1.5 font-mono text-[9.5px] text-cyber-soft">{JSON.stringify(probeResult, null, 1)}</pre>
          )}
        </div>
        <div className="flex min-h-0 flex-1 flex-col rounded-xl border border-edge bg-panel2 p-2.5">
          <span className="panel-title">{tr('Event log neurale')}</span>
          <div className="mt-1.5 min-h-0 flex-1 space-y-0.5 overflow-y-auto font-mono text-[10px]">
            {nodeHistory.length === 0 && <div className="text-mist">{tr('Nessun evento ancora.')}</div>}
            {nodeHistory.map((e, i) => (
              <div key={i} className="flex gap-1.5">
                <span className="text-mist/70">{new Date(e.ts * 1000).toLocaleTimeString()}</span>
                <span className={clsx(STATE_STYLE[e.state].split(' ')[0], 'w-16 shrink-0 uppercase')}>{e.state}</span>
                <span className="truncate text-slate-300">
                  {e.node}
                  {e.load_s != null && ` load ${e.load_s.toFixed(2)}s`}
                  {e.release_s != null && ` purge ${e.release_s.toFixed(3)}s`}
                  {e.free_vram_gb != null && ` free ${e.free_vram_gb.toFixed(1)}GB`}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}

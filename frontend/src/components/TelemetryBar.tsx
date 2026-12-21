import { Activity, BrainCircuit, Cpu, MemoryStick, Thermometer, Wifi, WifiOff, Zap } from 'lucide-react'
import clsx from 'clsx'
import { useT } from '../lib/i18n'
import { useStudio } from '../store/useStudio'

function Meter({ label, icon, value, max, unit, color, hint }: {
  label: string
  icon: React.ReactNode
  value: number | null
  max: number | null
  unit: string
  color: 'neon' | 'cyber'
  hint?: string
}) {
  const pct = value != null && max ? Math.min(100, (value / max) * 100) : 0
  const hot = pct > 85
  return (
    <div className="min-w-[150px]" title={hint}>
      <div className="mb-1 flex items-center justify-between text-[10px] uppercase tracking-widest text-mist">
        <span className="flex items-center gap-1">{icon}{label}</span>
        <span className="font-mono text-[11px] normal-case tracking-normal text-slate-200">
          {value != null && max != null ? `${value.toFixed(1)} / ${max.toFixed(0)} ${unit}` : 'n/d'}
        </span>
      </div>
      <div className="relative h-1.5 overflow-hidden rounded-full bg-edge">
        <div
          className={clsx(
            'h-full rounded-full transition-[width] duration-300',
            hot ? 'bg-rose-500' : color === 'neon' ? 'bg-gradient-to-r from-neon-deep to-neon' : 'bg-gradient-to-r from-cyber-deep to-cyber',
          )}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  )
}

function Sparkline({ data }: { data: number[] }) {
  if (data.length < 2) return <div className="h-6 w-24" />
  const pts = data.map((v, i) => `${(i / (data.length - 1)) * 96},${24 - (v / 100) * 22}`).join(' ')
  return (
    <svg width="96" height="24" className="opacity-80">
      <polyline points={pts} fill="none" stroke="#b14bff" strokeWidth="1.5" />
    </svg>
  )
}

export function TelemetryBar() {
  const t = useStudio((s) => s.telemetry)
  const tr = useT()
  const sys = useStudio((s) => s.system)
  const nodes = useStudio((s) => s.nodes)
  const ws = useStudio((s) => s.wsConnected)
  const hist = useStudio((s) => s.vramHistory)
  const active = t?.active_node ? nodes.find((n) => n.name === t.active_node) : null
  const state = active?.runtime.state

  return (
    <div className="flex items-center gap-5">
      <div className="flex items-center gap-3">
        <Meter
          label="VRAM"
          icon={<Zap size={11} />}
          value={t?.gpu?.vram_used_gb ?? null}
          max={t?.gpu?.vram_total_gb ?? null}
          unit="GB"
          color="neon"
          hint={sys?.gpu ? `${sys.gpu.name} · driver ${sys.gpu.driver ?? ''}` : tr('Nessuna GPU NVIDIA rilevata')}
        />
        <div className="hidden 2xl:block"><Sparkline data={hist} /></div>
      </div>
      <Meter
        label="RAM"
        icon={<MemoryStick size={11} />}
        value={t?.ram_used_gb ?? null}
        max={t?.ram_total_gb ?? null}
        unit="GB"
        color="cyber"
      />
      <div className="hidden xl:flex flex-col gap-0.5 font-mono text-[10.5px] text-mist">
        <span className="flex items-center gap-1"><Cpu size={11} /> CPU {t ? `${t.cpu_percent.toFixed(0)}%` : '--'}</span>
        <span className="flex items-center gap-1">
          {t?.gpu ? (<><Thermometer size={11} /> {t.gpu.temp_c ?? '--'}°C · {t.gpu.util_percent}%</>) : (<><Activity size={11} /> GPU n/d</>)}
        </span>
      </div>
      <div
        className={clsx(
          'flex min-w-[190px] items-center gap-2 rounded-lg border px-3 py-1.5 transition',
          active ? 'border-neon/60 bg-neon/10 shadow-neon' : 'border-edge bg-panel2',
        )}
      >
        <BrainCircuit size={16} className={clsx(active ? 'text-neon-soft animate-pulseGlow' : 'text-mist')} />
        <div className="leading-tight">
          <div className="text-[9.5px] uppercase tracking-[0.2em] text-mist">{tr('Nodo neurale')}</div>
          <div className="text-xs font-semibold text-slate-100">
            {active ? (
              <>
                {active.label}{' '}
                <span className="font-mono text-[10px] font-normal text-cyber-soft">
                  {state} · {active.runtime.device ?? ''} {active.precision}
                </span>
              </>
            ) : (
              <span className="text-mist">{tr('dormiente · VRAM libera')}</span>
            )}
          </div>
          {active && t?.stage && <div className="max-w-[220px] truncate text-[10px] text-neon-soft">{t.stage}</div>}
        </div>
      </div>
      <span title={ws ? tr('Telemetria live connessa') : tr('Riconnessione…')} className={ws ? 'text-cyber' : 'text-rose-400'}>
        {ws ? <Wifi size={14} /> : <WifiOff size={14} />}
      </span>
    </div>
  )
}

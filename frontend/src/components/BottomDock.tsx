import { BrainCircuit, Feather, SlidersVertical } from 'lucide-react'
import clsx from 'clsx'
import { useT } from '../lib/i18n'
import { useStudio, type BottomTab } from '../store/useStudio'
import { LyricsEditor } from './LyricsEditor'
import { Mixer } from './Mixer'
import { NodesPanel } from './NodesPanel'

export function BottomDock() {
  const tab = useStudio((s) => s.bottomTab)
  const setTab = useStudio((s) => s.setBottomTab)
  const tr = useT()
  const TABS: { id: BottomTab; label: string; icon: React.ReactNode }[] = [
    { id: 'mixer', label: 'Mixer', icon: <SlidersVertical size={13} /> },
    { id: 'lyrics', label: 'AI Lyricist', icon: <Feather size={13} /> },
    { id: 'nodes', label: tr('Nodi neurali'), icon: <BrainCircuit size={13} /> },
  ]
  return (
    <section className="panel flex h-[340px] shrink-0 flex-col overflow-hidden">
      <div className="flex items-center gap-1 border-b border-edge px-2 pt-1.5">
        {TABS.map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={clsx(
              '-mb-px flex items-center gap-1.5 rounded-t-lg border border-b-0 px-3 py-1.5 text-xs font-semibold transition',
              tab === t.id ? 'border-edge bg-panel2 text-white' : 'border-transparent text-mist hover:text-white',
            )}
          >
            <span className={tab === t.id ? 'text-neon' : ''}>{t.icon}</span>
            {t.label}
          </button>
        ))}
      </div>
      <div className="min-h-0 flex-1 bg-panel2/40">
        {tab === 'mixer' && <Mixer />}
        {tab === 'lyrics' && <LyricsEditor />}
        {tab === 'nodes' && <NodesPanel />}
      </div>
    </section>
  )
}

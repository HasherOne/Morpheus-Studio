import { ChevronDown, FolderOpen, Plus, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useStudio } from '../store/useStudio'
import { Logo } from './Logo'
import { TelemetryBar } from './TelemetryBar'
import { Transport } from './Transport'

function ProjectMenu() {
  const { project, projects, openProject, newProject, renameProject, deleteProject } = useStudio()
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const close = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false)
    window.addEventListener('mousedown', close)
    return () => window.removeEventListener('mousedown', close)
  }, [])
  return (
    <div className="relative" ref={ref}>
      <div className="flex items-center rounded-lg border border-edge bg-panel2">
        <input
          className="w-32 xl:w-44 bg-transparent px-2.5 py-1.5 text-sm font-medium text-slate-100 outline-none"
          value={project?.name ?? ''}
          onChange={(e) => renameProject(e.target.value)}
          placeholder="Progetto"
          aria-label="Nome progetto"
        />
        <button className="border-l border-edge px-2 py-1.5 text-mist hover:text-white" onClick={() => setOpen(!open)} title="Progetti">
          <ChevronDown size={14} />
        </button>
      </div>
      {open && (
        <div className="absolute left-0 top-full z-50 mt-1 w-72 rounded-xl border border-edge bg-panel p-1 shadow-2xl">
          <button
            className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-sm text-neon-soft hover:bg-panel3"
            onClick={() => {
              setOpen(false)
              void newProject()
            }}
          >
            <Plus size={14} /> Nuovo progetto
          </button>
          <div className="my-1 h-px bg-edge" />
          <div className="max-h-72 overflow-y-auto">
            {projects.map((p) => (
              <div key={p.id} className="group flex items-center rounded-lg hover:bg-panel3">
                <button
                  className="flex flex-1 items-center gap-2 px-2.5 py-2 text-left text-sm"
                  onClick={() => {
                    setOpen(false)
                    void openProject(p.id)
                  }}
                >
                  <FolderOpen size={13} className={p.id === project?.id ? 'text-cyber' : 'text-mist'} />
                  <span className="truncate">{p.name}</span>
                  <span className="ml-auto font-mono text-[10px] text-mist">{p.settings?.bpm} bpm</span>
                </button>
                <button
                  className="px-2 text-mist opacity-0 hover:text-rose-400 group-hover:opacity-100"
                  onClick={() => confirm(`Eliminare "${p.name}"?`) && void deleteProject(p.id)}
                  title="Elimina"
                >
                  <Trash2 size={13} />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

export function Header() {
  return (
    <header className="relative z-20 flex h-16 shrink-0 items-center gap-3 xl:gap-5 border-b border-edge bg-abyss/90 px-4 backdrop-blur">
      <Logo />
      <div className="hidden h-8 w-px bg-edge xl:block" />
      <ProjectMenu />
      <Transport />
      <div className="ml-auto">
        <TelemetryBar />
      </div>
      <div className="pointer-events-none absolute inset-x-0 bottom-0 h-px bg-gradient-to-r from-transparent via-neon/60 to-transparent" />
    </header>
  )
}

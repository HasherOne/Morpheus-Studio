import { useEffect } from 'react'
import { BottomDock } from './components/BottomDock'
import { Header } from './components/Header'
import { ProductionPanel } from './components/ProductionPanel'
import { StylePanel } from './components/StylePanel'
import { Timeline } from './components/Timeline'
import { Toasts } from './components/Toasts'
import { useStudio } from './store/useStudio'

export default function App() {
  const init = useStudio((s) => s.init)
  const togglePlay = useStudio((s) => s.togglePlay)

  useEffect(() => {
    void init()
  }, [init])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement
      if (e.code === 'Space' && !['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName)) {
        e.preventDefault()
        togglePlay()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [togglePlay])

  return (
    <div className="flex h-screen flex-col overflow-hidden text-slate-200">
      <Header />
      <main className="flex min-h-0 flex-1 gap-2 p-2">
        <StylePanel />
        <div className="flex min-w-0 flex-1 flex-col gap-2">
          <Timeline />
          <BottomDock />
        </div>
        <ProductionPanel />
      </main>
      <Toasts />
    </div>
  )
}

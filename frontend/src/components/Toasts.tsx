import clsx from 'clsx'
import { useStudio } from '../store/useStudio'

export function Toasts() {
  const toasts = useStudio((s) => s.toasts)
  return (
    <div className="pointer-events-none fixed bottom-4 right-4 z-50 flex flex-col gap-2">
      {toasts.map((t) => (
        <div
          key={t.id}
          className={clsx(
            'rounded-lg border bg-panel/95 px-3 py-2 text-xs shadow-2xl backdrop-blur',
            t.kind === 'error' ? 'border-rose-500/60 text-rose-200' : t.kind === 'success' ? 'border-cyber/60 text-cyber-soft' : 'border-neon/50 text-slate-200',
          )}
        >
          {t.text}
        </div>
      ))}
    </div>
  )
}

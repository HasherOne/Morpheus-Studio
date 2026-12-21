import { Pause, Play, Repeat, Square, SkipBack } from 'lucide-react'
import clsx from 'clsx'
import { usePlayhead } from '../lib/usePlayhead'
import { formatBars, formatTime } from '../lib/gain'
import { useT } from '../lib/i18n'
import { useStudio } from '../store/useStudio'

export function Transport() {
  const { isPlaying, togglePlay, stop, seek, loop, toggleLoop, settings, tracks } = useStudio()
  const t = useT()
  const pos = usePlayhead()
  const disabled = tracks.length === 0

  return (
    <div className="flex items-center gap-2">
      <button className="btn h-8 w-8 p-0" onClick={() => seek(0)} disabled={disabled} title={t("Torna all'inizio")}>
        <SkipBack size={14} />
      </button>
      <button
        className={clsx('btn h-9 w-9 p-0', isPlaying ? 'btn-cyber' : 'btn-neon')}
        onClick={togglePlay}
        disabled={disabled}
        title={t('Play / Pausa (Spazio)')}
      >
        {isPlaying ? <Pause size={16} /> : <Play size={16} className="ml-0.5" />}
      </button>
      <button className="btn h-8 w-8 p-0" onClick={stop} disabled={disabled} title="Stop">
        <Square size={13} />
      </button>
      <button
        className={clsx('btn h-8 w-8 p-0', loop && 'border-cyber/60 text-cyber')}
        onClick={toggleLoop}
        title="Loop"
      >
        <Repeat size={13} />
      </button>
      <div className="lcd ml-1 flex items-baseline gap-3">
        <span className="text-lg leading-none tracking-wider">{formatBars(pos, settings.bpm)}</span>
        <span className="text-[11px] text-mist">{formatTime(pos)}</span>
      </div>
      <div className="lcd hidden flex-col items-center leading-none 2xl:flex">
        <span className="text-sm text-neon-soft">{settings.bpm}</span>
        <span className="text-[8.5px] uppercase tracking-widest text-mist">bpm</span>
      </div>
      <div className="lcd hidden flex-col items-center leading-none 2xl:flex">
        <span className="text-sm">{settings.key}</span>
        <span className="text-[8.5px] uppercase tracking-widest text-mist">key</span>
      </div>
    </div>
  )
}

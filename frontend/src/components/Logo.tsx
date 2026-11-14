export function LogoMark({ size = 36 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-label="Morpheus Studio">
      <defs>
        <linearGradient id="mg" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#b14bff" />
          <stop offset="1" stopColor="#22e5ff" />
        </linearGradient>
        <filter id="glow" x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="2.2" result="b" />
          <feMerge>
            <feMergeNode in="b" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>
      <rect width="64" height="64" rx="15" fill="#0b0a12" stroke="#262137" />
      <g filter="url(#glow)">
        <circle cx="32" cy="32" r="22" fill="none" stroke="url(#mg)" strokeWidth="2.5" strokeDasharray="108 30" transform="rotate(-60 32 32)" />
        <path d="M15 40 L22 24 L28 36 L32 18 L36 36 L42 24 L49 40" fill="none" stroke="url(#mg)" strokeWidth="3.6" strokeLinecap="round" strokeLinejoin="round" />
      </g>
    </svg>
  )
}

export function Logo() {
  return (
    <div className="flex items-center gap-3 select-none">
      <LogoMark />
      <div className="leading-none">
        <div className="font-display text-[17px] font-extrabold tracking-[0.22em] text-white">
          MORPHEUS
        </div>
        <div className="mt-1 whitespace-nowrap text-[9px] font-semibold uppercase tracking-[0.4em] bg-gradient-to-r from-neon-soft to-cyber-soft bg-clip-text text-transparent">
          Studio · AI DAW
        </div>
      </div>
    </div>
  )
}

/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        void: '#050409',
        abyss: '#09080f',
        panel: '#0e0c16',
        panel2: '#13111d',
        panel3: '#1a1726',
        edge: '#262137',
        edge2: '#342d4a',
        neon: { DEFAULT: '#b14bff', soft: '#c084fc', deep: '#7c3aed' },
        cyber: { DEFAULT: '#22e5ff', soft: '#67e8f9', deep: '#0891b2' },
        mist: '#9a93b8',
      },
      fontFamily: {
        sans: ['Inter', 'Segoe UI', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'Consolas', 'ui-monospace', 'monospace'],
        display: ['Orbitron', 'Inter', 'sans-serif'],
      },
      boxShadow: {
        neon: '0 0 12px rgba(177,75,255,.55), 0 0 28px rgba(177,75,255,.25)',
        cyber: '0 0 12px rgba(34,229,255,.5), 0 0 28px rgba(34,229,255,.2)',
        inset: 'inset 0 1px 0 rgba(255,255,255,.04)',
      },
      keyframes: {
        pulseGlow: { '0%,100%': { opacity: '1' }, '50%': { opacity: '.45' } },
        drift: { '0%': { transform: 'translateX(-30%)' }, '100%': { transform: 'translateX(130%)' } },
      },
      animation: {
        pulseGlow: 'pulseGlow 1.2s ease-in-out infinite',
        drift: 'drift 1.6s linear infinite',
      },
    },
  },
  plugins: [],
}

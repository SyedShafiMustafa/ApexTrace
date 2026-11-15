/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: {
          950: '#08090b',
          900: '#0b0d10',
          850: '#0e1116',
          800: '#11141a',
          750: '#151922',
          700: '#1a1f29',
        },
        panel: {
          DEFAULT: '#11141a',
          raised: '#151922',
          soft: '#181d26',
        },
        line: {
          DEFAULT: '#242a34',
          soft: '#1c222b',
          strong: '#323a47',
        },
        accent: {
          DEFAULT: '#e10600',
          bright: '#ff2d20',
          soft: '#ff6b61',
          dim: '#7a0a07',
        },
        telemetry: {
          speed: '#ff3b30',
          throttle: '#22c55e',
          brake: '#f97316',
          gear: '#38bdf8',
          rpm: '#a78bfa',
          drs: '#22d3ee',
          ref: '#ff3b30',
          target: '#3b82f6',
          third: '#22c55e',
        },
        muted: '#8b93a1',
      },
      fontFamily: {
        sans: ['Inter', 'Segoe UI', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'Cascadia Code', 'Consolas', 'monospace'],
      },
      boxShadow: {
        panel: '0 1px 0 rgba(255,255,255,0.03) inset, 0 12px 30px rgba(0,0,0,0.22)',
        glow: '0 0 24px rgba(225,6,0,0.16)',
      },
      backgroundImage: {
        grid: 'linear-gradient(rgba(255,255,255,0.025) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.025) 1px, transparent 1px)',
      },
      backgroundSize: {
        grid: '28px 28px',
      },
    },
  },
  plugins: [],
};

import { useState, type PointerEvent } from 'react'
import { fa } from '../../i18n/fa'
import type { PortfolioLive } from '../../lib/apiTypes'
import { dateTimeText, signedPercentText } from '../../lib/tradingFormat'

const W = 860
const H = 270
const PAD = { top: 14, end: 14, bottom: 26, start: 52 }

/** Checked for colour-blind separation and contrast on the cockpit's panel surface. */
const SERIES = [
  { key: 'bots', color: '#b5890f', label: fa.live.chartBots },
  { key: 'btc', color: '#3b8fe8', label: fa.live.chartBtc },
] as const

/** 3 to 6 round steps that cover the range; zero is one of them when it is in the range. */
export function ticks(min: number, max: number): number[] {
  const raw = (max - min) / 4
  const unit = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 5, 10].map((m) => m * unit).find((s) => s >= raw) ?? raw
  const from = Math.floor(min / step)
  const to = Math.ceil(max / step)
  return Array.from({ length: to - from + 1 }, (_, i) => (from + i) * step)
}

/** The portfolio against Bitcoin since the first trade, both as percent change on one axis. */
export function LiveEquityChart({ live }: { live: PortfolioLive }) {
  const [hover, setHover] = useState<number | null>(null)

  const recorded = live.equity
  const all =
    live.pricesLive && live.btcPrice != null
      ? [...recorded, { at: live.generatedAt, netPnl: live.netPnl, btcPrice: live.btcPrice }]
      : recorded
  if (recorded.length === 0 || all.length < 2 || live.capital <= 0) {
    return <p className="ck-muted px-4 py-16 text-center text-sm">{fa.live.chartEmpty}</p>
  }

  const points = all.map((p) => ({
    at: p.at,
    time: Date.parse(p.at),
    bots: (p.netPnl / live.capital) * 100,
    btc: (p.btcPrice / all[0].btcPrice - 1) * 100,
  }))
  const last = points[points.length - 1]
  const values = points.flatMap((p) => [p.bots, p.btc])
  // Half a percent is the least range drawn, so that a few cents never look like a crash.
  const middle = (Math.min(...values) + Math.max(...values)) / 2
  const grid = ticks(Math.min(0, middle - 0.25, ...values), Math.max(0, middle + 0.25, ...values))
  const [low, high] = [grid[0], grid[grid.length - 1]]

  const x = (time: number) =>
    PAD.start + ((time - points[0].time) / Math.max(1, last.time - points[0].time)) * (W - PAD.start - PAD.end)
  const y = (value: number) => PAD.top + ((high - value) / (high - low)) * (H - PAD.top - PAD.bottom)

  const onMove = (event: PointerEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect()
    const at = ((event.clientX - box.x) / box.width) * W
    let nearest = 0
    points.forEach((p, i) => {
      if (Math.abs(x(p.time) - at) < Math.abs(x(points[nearest].time) - at)) nearest = i
    })
    setHover(nearest)
  }

  const shown = hover != null && hover < points.length ? points[hover] : last

  return (
    <div className="px-3 pt-2 pb-2">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-xs">
        {SERIES.map((s) => (
          <span key={s.key} className="flex items-center gap-1.5">
            <span className="inline-block h-0.5 w-4" style={{ background: s.color }} aria-hidden="true" />
            <span className="ck-muted">{s.label}</span>
            <span className="ck-num font-semibold">{signedPercentText(shown[s.key])}</span>
          </span>
        ))}
        <span className="ck-dim ms-auto ck-num">{dateTimeText(shown.at)}</span>
      </div>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="mt-1 h-auto w-full cursor-crosshair"
        role="img"
        aria-label={`${fa.live.chartTitle}: ${SERIES.map((s) => `${s.label} ${signedPercentText(last[s.key])}`).join('، ')}`}
        onPointerMove={onMove}
        onPointerLeave={() => setHover(null)}
      >
        {grid.map((value) => (
          <g key={value}>
            <line
              x1={PAD.start}
              x2={W - PAD.end}
              y1={y(value)}
              y2={y(value)}
              stroke={Math.abs(value) < 1e-9 ? 'var(--ck-dim)' : 'var(--ck-line)'}
              strokeWidth="1"
            />
            <text x={PAD.start - 8} y={y(value) + 4} textAnchor="end" fontSize="12" fill="var(--ck-muted)" direction="ltr">
              {signedPercentText(value, 1)}
            </text>
          </g>
        ))}
        {[points[0], last].map((p, i) => (
          <text
            key={i}
            x={x(p.time)}
            y={H - 7}
            textAnchor={i === 0 ? 'start' : 'end'}
            fontSize="12"
            fill="var(--ck-muted)"
            direction="ltr"
          >
            {dateTimeText(p.at)}
          </text>
        ))}
        {[...SERIES].reverse().map((s) => (
          <g key={s.key}>
            <polyline
              points={points.map((p) => `${x(p.time).toFixed(1)},${y(p[s.key]).toFixed(1)}`).join(' ')}
              fill="none"
              stroke={s.color}
              strokeWidth="2"
              strokeLinejoin="round"
            />
            <circle cx={x(shown.time)} cy={y(shown[s.key])} r="4" fill={s.color} stroke="var(--ck-panel)" strokeWidth="2" />
          </g>
        ))}
        {hover != null && (
          <line x1={x(shown.time)} x2={x(shown.time)} y1={PAD.top} y2={H - PAD.bottom} stroke="var(--ck-dim)" strokeWidth="1" />
        )}
      </svg>
    </div>
  )
}

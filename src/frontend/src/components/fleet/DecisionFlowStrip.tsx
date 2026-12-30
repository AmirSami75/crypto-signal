import { useState, type PointerEvent } from 'react'
import { fa } from '../../i18n/fa'
import type { FleetOverview } from '../../lib/apiTypes'
import { countText, signedMoneyText } from '../../lib/tradingFormat'
import { CkPanel } from './ck'

/**
 * Order-flow style strip: one bar per UTC day (mint above zero, coral below) with the cumulative
 * realised P&L drawn over it in gold — the reel's green/red histogram with a cream line.
 *
 * The zero line sits high (about a third from the top) because the fleet's days are mostly red:
 * loss bars get twice the height budget of win bars, each scaled to its own max. Hovering a column
 * reads that day out in a bubble.
 */
export function DecisionFlowStrip({ overview, className = '' }: { overview: FleetOverview; className?: string }) {
  const days = overview.equity
  const net = overview.totals.realizedLifetime
  const [hover, setHover] = useState<number | null>(null)

  const W = 1200
  const H = 150
  const zeroY = 46
  const barTop = 12
  const barBottom = H - 14

  const maxUp = Math.max(0, ...days.map((d) => d.dailyPnl))
  const maxDown = Math.max(0, ...days.map((d) => -d.dailyPnl))
  const upSpan = zeroY - barTop
  const downSpan = barBottom - zeroY

  const cumulative = days.map((d) => d.cumulativePnl)
  const cMin = Math.min(...cumulative, 0)
  const cMax = Math.max(...cumulative, 0)
  const cSpan = cMax - cMin || 1

  const colW = days.length ? W / days.length : W
  const barW = Math.max(1.5, colW * 0.56)

  const cumY = (value: number) => barTop + (1 - (value - cMin) / cSpan) * (barBottom - barTop)
  const cumLine = days
    .map((d, i) => `${i === 0 ? 'M' : 'L'} ${((i + 0.5) * colW).toFixed(1)} ${cumY(d.cumulativePnl).toFixed(1)}`)
    .join(' ')

  const hovered = hover != null && hover < days.length ? days[hover] : null
  const hoverPct = hover != null && days.length ? ((hover + 0.5) / days.length) * 100 : 50

  const handleMove = (event: PointerEvent<SVGSVGElement>) => {
    if (days.length === 0) return
    const rect = event.currentTarget.getBoundingClientRect()
    const ratio = Math.max(0, Math.min(0.9999, (event.clientX - rect.left) / rect.width))
    setHover(Math.floor(ratio * days.length))
  }

  return (
    <CkPanel
      title="DECISION FLOW • DAILY P&L + CUMULATIVE"
      right={
        <>
          <span className="ck-dim ck-tip ck-tip-end" data-tip="هر میله یک روز UTC؛ سبز = سود روز، قرمز = زیان روز">
            45D · UTC
          </span>
          <span className={`ck-num ${net >= 0 ? 'ck-mint' : 'ck-coral'}`}>{signedMoneyText(net)}</span>
        </>
      }
      className={className}
      bodyClassName="px-1.5 pb-1 pt-1"
      note={
        <>
          <b>میله‌ها:</b> سود/زیان محقق‌شدهٔ هر روز UTC (سبز بالای صفر، قرمز زیر صفر) ·{' '}
          <b>خط طلایی:</b> سود تجمعی از نخستین روز پنجرهٔ ۴۵ روزه. نشانگر را روی هر ستون ببرید تا تاریخ،
          سود روز و سود تجمعی همان روز را ببینید.
        </>
      }
    >
      {days.length === 0 ? (
        <p className="ck-label py-8 text-center">{fa.fleet.equityEmpty}</p>
      ) : (
        <div className="relative">
          <svg
            viewBox={`0 0 ${W} ${H}`}
            className="h-auto w-full cursor-crosshair"
            role="img"
            aria-label={fa.fleet.equityTitle}
            onPointerMove={handleMove}
            onPointerLeave={() => setHover(null)}
          >
            {days.map((d, i) =>
              i % 5 === 0 ? (
                <line
                  key={d.day}
                  x1={(i + 0.5) * colW}
                  x2={(i + 0.5) * colW}
                  y1={barTop}
                  y2={barBottom}
                  stroke="rgb(23 59 54 / 0.4)"
                  strokeWidth="1"
                />
              ) : null,
            )}

            <line x1="0" x2={W} y1={zeroY} y2={zeroY} stroke="rgb(143 166 157 / 0.45)" strokeWidth="1" />

            {days.map((d, i) => {
              const x = i * colW + (colW - barW) / 2
              if (d.dailyPnl === 0) {
                return <rect key={d.day} x={x} y={zeroY - 0.5} width={barW} height="1" fill="rgb(95 119 112 / 0.4)" />
              }
              const up = d.dailyPnl > 0
              const height = up
                ? Math.max(1.2, (d.dailyPnl / (maxUp || 1)) * upSpan)
                : Math.max(1.2, (-d.dailyPnl / (maxDown || 1)) * downSpan)
              return (
                <rect
                  key={d.day}
                  x={x}
                  y={up ? zeroY - height : zeroY}
                  width={barW}
                  height={height}
                  fill={up ? 'var(--ck-mint)' : 'var(--ck-coral)'}
                  opacity={hover === i ? 1 : d.trades > 0 ? 0.8 : 0.35}
                />
              )
            })}

            <path
              d={cumLine}
              fill="none"
              stroke="var(--ck-gold)"
              strokeWidth="1.5"
              strokeLinejoin="round"
              style={{ filter: 'drop-shadow(0 0 4px rgb(245 200 74 / 0.6))' }}
            />

            {hovered && hover != null && (
              <>
                <line
                  x1={(hover + 0.5) * colW}
                  x2={(hover + 0.5) * colW}
                  y1={barTop}
                  y2={barBottom}
                  stroke="rgb(238 242 228 / 0.4)"
                  strokeDasharray="2 3"
                  strokeWidth="1"
                />
                <circle cx={(hover + 0.5) * colW} cy={cumY(hovered.cumulativePnl)} r="3.4" fill="none" stroke="var(--ck-gold)" strokeWidth="1.2" />
              </>
            )}

            <text x="6" y="10" fill="var(--ck-gold)" style={{ fontFamily: 'var(--font-mono)', fontSize: 9 }} opacity="0.9">
              CUMULATIVE
            </text>
            <text x={W - 6} y={H - 2} textAnchor="end" fill="var(--ck-dim)" style={{ fontFamily: 'var(--font-mono)', fontSize: 9 }}>
              {days[days.length - 1].day.slice(0, 10)}
            </text>
            <text x="6" y={H - 2} fill="var(--ck-dim)" style={{ fontFamily: 'var(--font-mono)', fontSize: 9 }}>
              {days[0].day.slice(0, 10)} · DAILY
            </text>
          </svg>

          {hovered && (
            <div
              className={`ck-chart-tip ${hoverPct < 12 ? 'ck-chart-tip-l' : hoverPct > 88 ? 'ck-chart-tip-r' : ''}`}
              style={{ insetInlineStart: `${Math.max(8, Math.min(92, hoverPct))}%` }}
              role="status"
            >
              <span className="ck-num ck-muted">{hovered.day.slice(0, 10)}</span> ·{' '}
              <span className={`ck-num ${hovered.dailyPnl >= 0 ? 'ck-mint' : 'ck-coral'}`}>{signedMoneyText(hovered.dailyPnl)}</span>
              {' · '}N <span className="ck-num text-[color:var(--ck-ink)]">{countText(hovered.trades)}</span>
              {' · '}CUM <span className="ck-num ck-gold">{signedMoneyText(hovered.cumulativePnl)}</span>
            </div>
          )}
        </div>
      )}
    </CkPanel>
  )
}

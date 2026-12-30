import { useState, type PointerEvent } from 'react'
import { fa } from '../../i18n/fa'
import type { FleetOverview } from '../../lib/apiTypes'
import { countText, moneyText, signedMoneyText } from '../../lib/tradingFormat'
import { CkPanel } from './ck'

/**
 * Centre KPI panel: the fleet's realised P&L as a glowing area chart (mint above zero, coral below)
 * with the last days listed as a mono ladder underneath — the reel's spot-chart panel.
 *
 * Hovering the chart snaps to the nearest UTC day: a crosshair marks it and a bubble reads out the
 * day, its P&L, the cumulative value and the trade count.
 */
export function EquityPanel({ overview, className = '' }: { overview: FleetOverview; className?: string }) {
  const points = overview.equity
  const totals = overview.totals
  const net = totals.realizedLifetime
  const [hover, setHover] = useState<number | null>(null)

  const W = 560
  const H = 150
  const padX = 4
  const padTop = 10
  const padBottom = 6

  const values = points.map((p) => p.cumulativePnl)
  const max = Math.max(0, ...values)
  const min = Math.min(0, ...values)
  const span = max - min || 1

  const x = (i: number) => padX + (points.length <= 1 ? (W - padX * 2) / 2 : (i / (points.length - 1)) * (W - padX * 2))
  const y = (v: number) => padTop + (1 - (v - min) / span) * (H - padTop - padBottom)
  const baselineY = y(0)

  const line = points.map((p, i) => `${i === 0 ? 'M' : 'L'} ${x(i).toFixed(1)} ${y(p.cumulativePnl).toFixed(1)}`).join(' ')
  const area = points.length
    ? `${line} L ${x(points.length - 1).toFixed(1)} ${baselineY.toFixed(1)} L ${x(0).toFixed(1)} ${baselineY.toFixed(1)} Z`
    : ''

  const positive = net >= 0
  const stroke = positive ? 'var(--ck-mint)' : 'var(--ck-coral)'

  const traded = points.filter((p) => p.trades > 0)
  const maxAbsDay = Math.max(0.01, ...traded.map((p) => Math.abs(p.dailyPnl)))
  const ladder = [...traded].reverse().slice(0, 5)

  const hovered = hover != null && hover < points.length ? points[hover] : null
  const hoverPct = hover != null && points.length > 1 ? (hover / (points.length - 1)) * 100 : 50

  const handleMove = (event: PointerEvent<SVGSVGElement>) => {
    if (points.length === 0) return
    const rect = event.currentTarget.getBoundingClientRect()
    const ratio = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width))
    setHover(Math.round(ratio * (points.length - 1)))
  }

  return (
    <CkPanel
      title="NET P&L • EQUITY CURVE"
      right={
        <>
          <span className="ck-dim ck-tip ck-tip-end" data-tip="پنجرهٔ ۴۵ روز اخیر، سبدشده بر روز UTC">
            45D · UTC
          </span>
          <span className="ck-pill ck-pill-muted">{fa.fleet.equityTitle}</span>
        </>
      }
      className={className}
      bodyClassName="px-3 pt-2 pb-2.5"
      note={
        <>
          <b>منحنی:</b> سود محقق‌شدهٔ معامله‌های بسته، سبدشده بر روز UTC. سود شناور پوزیشن‌های باز در این
          منحنی نیست — آن را در «OPEN · NOTIONAL» و ماتریس ربات‌ها ببینید. برای جزئیات هر روز، نشانگر را
          روی منحنی ببرید.
        </>
      }
    >
      <div className="flex flex-wrap items-end justify-between gap-x-3 gap-y-1">
        <p
          className={`ck-kpi ck-tip text-[2.6rem] sm:text-[3.1rem] ${positive ? 'ck-kpi-mint' : 'ck-kpi-coral'}`}
          data-tip="مجموع سود/زیان محقق‌شدهٔ همهٔ ربات‌ها از ابتدا (USDT)"
        >
          {signedMoneyText(net)}
          <span className="ck-dim ms-1.5 align-middle text-[11px] font-semibold tracking-[0.1em]">USDT</span>
        </p>
        <div className="text-end font-mono text-[10px] leading-5 tracking-[0.06em] uppercase">
          <p>
            <span className="ck-dim">TODAY </span>
            <span className={`ck-num ${totals.realizedToday > 0 ? 'ck-mint' : totals.realizedToday < 0 ? 'ck-coral' : 'ck-muted'}`}>
              {signedMoneyText(totals.realizedToday)}
            </span>
          </p>
          <p className="ck-dim">
            <span className="ck-num">{countText(totals.closedTrades)}</span> CLOSED · PEAK{' '}
            <span className="ck-num ck-tip ck-tip-end" data-tip="بالاترین نقطهٔ منحنی تجمعی در این پنجره">
              {moneyText(max)}
            </span>{' '}
            · TROUGH{' '}
            <span className="ck-num ck-tip ck-tip-end" data-tip="پایین‌ترین نقطهٔ منحنی تجمعی در این پنجره">
              {moneyText(min)}
            </span>
          </p>
        </div>
      </div>

      {points.length ? (
        <div className="relative mt-2">
          <svg
            viewBox={`0 0 ${W} ${H}`}
            className="h-auto w-full cursor-crosshair"
            role="img"
            aria-label={fa.fleet.equityTitle}
            onPointerMove={handleMove}
            onPointerLeave={() => setHover(null)}
          >
            <defs>
              <linearGradient id="ck-eq-up" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="var(--ck-mint)" stopOpacity="0.34" />
                <stop offset="100%" stopColor="var(--ck-mint)" stopOpacity="0.02" />
              </linearGradient>
              <linearGradient id="ck-eq-down" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="var(--ck-coral)" stopOpacity="0.30" />
                <stop offset="100%" stopColor="var(--ck-coral)" stopOpacity="0.02" />
              </linearGradient>
              <clipPath id="ck-eq-clip-up">
                <rect x="0" y="0" width={W} height={Math.max(0, baselineY)} />
              </clipPath>
              <clipPath id="ck-eq-clip-down">
                <rect x="0" y={baselineY} width={W} height={Math.max(0, H - baselineY)} />
              </clipPath>
            </defs>

            {[0.25, 0.5, 0.75].map((f) => (
              <line
                key={f}
                x1="0"
                x2={W}
                y1={padTop + f * (H - padTop - padBottom)}
                y2={padTop + f * (H - padTop - padBottom)}
                stroke="rgb(23 59 54 / 0.55)"
                strokeWidth="1"
              />
            ))}

            <line x1="0" x2={W} y1={baselineY} y2={baselineY} stroke="rgb(143 166 157 / 0.35)" strokeDasharray="3 4" strokeWidth="1" />

            <path d={area} fill="url(#ck-eq-up)" clipPath="url(#ck-eq-clip-up)" />
            <path d={area} fill="url(#ck-eq-down)" clipPath="url(#ck-eq-clip-down)" />
            <path
              d={line}
              fill="none"
              stroke={stroke}
              strokeWidth="1.7"
              strokeLinejoin="round"
              style={{ filter: `drop-shadow(0 0 5px ${positive ? 'rgb(63 243 164 / 0.6)' : 'rgb(255 82 96 / 0.6)'})` }}
            />
            <circle cx={x(points.length - 1)} cy={y(points[points.length - 1].cumulativePnl)} r="2.6" fill={stroke} />

            {hovered && hover != null && (
              <>
                <line
                  x1={x(hover)}
                  x2={x(hover)}
                  y1={padTop}
                  y2={H - padBottom}
                  stroke="rgb(238 242 228 / 0.35)"
                  strokeDasharray="2 3"
                  strokeWidth="1"
                />
                <circle cx={x(hover)} cy={y(hovered.cumulativePnl)} r="4.2" fill="none" stroke="var(--ck-ink)" strokeWidth="1.2" />
                <circle cx={x(hover)} cy={y(hovered.cumulativePnl)} r="2" fill={stroke} />
              </>
            )}

            <text x={padX} y={padTop + 8} fill="var(--ck-dim)" style={{ fontFamily: 'var(--font-mono)', fontSize: 9 }}>
              {points[0].day.slice(0, 10)}
            </text>
            <text x={W - padX} y={padTop + 8} textAnchor="end" fill="var(--ck-dim)" style={{ fontFamily: 'var(--font-mono)', fontSize: 9 }}>
              {points[points.length - 1].day.slice(0, 10)}
            </text>
          </svg>

          {hovered && (
            <div
              className={`ck-chart-tip ${hoverPct < 22 ? 'ck-chart-tip-l' : hoverPct > 78 ? 'ck-chart-tip-r' : ''}`}
              style={{ insetInlineStart: `${Math.max(9, Math.min(91, hoverPct))}%` }}
              role="status"
            >
              <div>
                <span className="ck-num ck-muted">{hovered.day.slice(0, 10)}</span> ·{' '}
                <span className={`ck-num ${hovered.dailyPnl >= 0 ? 'ck-mint' : 'ck-coral'}`}>
                  {signedMoneyText(hovered.dailyPnl)}
                </span>
              </div>
              <div className="ck-dim">
                CUM <span className="ck-num text-[color:var(--ck-ink)]">{signedMoneyText(hovered.cumulativePnl)}</span>
                {' · '}N <span className="ck-num text-[color:var(--ck-ink)]">{countText(hovered.trades)}</span>
              </div>
            </div>
          )}
        </div>
      ) : (
        <p className="ck-label mt-4 py-6 text-center">{fa.fleet.equityEmpty}</p>
      )}

      {/* Ladder — last traded days */}
      <div className="ck-border-soft mt-1 border-t pt-1">
        <div className="ck-row !py-[2px] !text-[9px]">
          <span className="ck-dim w-14 shrink-0">DATE</span>
          <span className="ck-dim min-w-0 flex-1">DAY BAR</span>
          <span className="ck-dim w-9 shrink-0 text-end">N</span>
          <span className="ck-dim w-16 shrink-0 text-end">P&amp;L</span>
        </div>
        {ladder.map((row) => {
          const up = row.dailyPnl >= 0
          const width = (Math.abs(row.dailyPnl) / maxAbsDay) * 100
          return (
            <div
              key={row.day}
              className="ck-row ck-tip !py-[3px]"
              data-tip={`${row.day.slice(0, 10)} — سود روز ${signedMoneyText(row.dailyPnl)} · ${countText(row.trades)} معاملهٔ بسته`}
            >
              <span className="ck-num w-14 shrink-0">{row.day.slice(5, 10)}</span>
              <span className="flex min-w-0 flex-1 items-center gap-1.5">
                <span className="h-[5px] min-w-0 flex-1 bg-white/5">
                  <span
                    className="block h-full"
                    style={{
                      width: `${Math.max(2, width)}%`,
                      background: up ? 'var(--ck-mint)' : 'var(--ck-coral)',
                      opacity: 0.7,
                    }}
                  />
                </span>
              </span>
              <span className="ck-num w-9 shrink-0 text-end">{countText(row.trades)}</span>
              <span className={`ck-num w-16 shrink-0 text-end ${up ? 'ck-mint' : 'ck-coral'}`}>
                {signedMoneyText(row.dailyPnl)}
              </span>
            </div>
          )
        })}
      </div>
    </CkPanel>
  )
}

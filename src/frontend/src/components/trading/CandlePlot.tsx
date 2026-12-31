import { useEffect, useRef, useState, type PointerEvent } from 'react'
import { fa } from '../../i18n/fa'
import type { ChartCandle } from '../../lib/apiTypes'
import { dateTimeText, priceText, signedPercentText } from '../../lib/tradingFormat'
import { ticks } from '../live/LiveEquityChart'

const AXIS = 82
const TOP = 12
const BOTTOM = 24
const SLOT = 5
/** Candles get this narrow, no narrower, when that brings the entry into view. */
const MIN_SLOT = 3
const BADGE = 17
/** A level this many times the candles' own range away is pinned to the edge, or it would flatten them. */
const MAX_STRETCH = 2

const UP = 'var(--ck-green)'
const DOWN = 'var(--ck-coral)'

export type PlotLevel = { name: string; value: number; color: string }

/** Holds as many levels as fit without squeezing the candles; the caller lists the important ones first. */
function fitRange(low: number, high: number, levels: number[]): [number, number] {
  const span = high - low || high * 0.001
  let [min, max] = [low, high]
  for (const level of levels) {
    const [a, b] = [Math.min(min, level), Math.max(max, level)]
    if (b - a <= span * MAX_STRETCH) [min, max] = [a, b]
  }
  return [min - span * 0.06, max + span * 0.06]
}

/** Moves labels apart so that none covers another, keeping their order and staying inside the plot. */
function spread(wanted: number[], top: number, bottom: number): number[] {
  const order = wanted.map((_, i) => i).sort((a, b) => wanted[a] - wanted[b])
  const y = wanted.map((at) => Math.min(bottom, Math.max(top, at)))
  order.forEach((i, n) => {
    y[i] = Math.max(y[i], n === 0 ? top : y[order[n - 1]] + BADGE)
  })
  for (let n = order.length - 1; n >= 0; n--) {
    y[order[n]] = Math.min(y[order[n]], n === order.length - 1 ? bottom : y[order[n + 1]] - BADGE)
  }
  return y
}

/** Candlesticks drawn at real pixels, with the position's levels, where it was opened, and the price now. */
export function CandlePlot({
  candles,
  entry,
  levels,
  ariaLabel,
}: {
  candles: ChartCandle[]
  entry?: { price: number; at: string; isLong: boolean }
  levels: PlotLevel[]
  ariaLabel: string
}) {
  const boxRef = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  const [hover, setHover] = useState<number | null>(null)

  useEffect(() => {
    const box = boxRef.current
    if (!box) return
    const observer = new ResizeObserver(([item]) => setWidth(item.contentRect.width))
    observer.observe(box)
    return () => observer.disconnect()
  }, [])

  const height = width > 0 && width < 560 ? 300 : 380
  const plotWidth = Math.max(0, width - AXIS)
  const openedAt = entry ? Date.parse(entry.at) : Infinity
  // The candle it was opened in is the first of these; when even the oldest is newer, the entry is out of reach.
  const sinceEntry = candles.length - candles.filter((c) => Date.parse(c.openTime) <= openedAt).length + 1
  const fits = (slotWidth: number) => Math.max(20, Math.floor(plotWidth / slotWidth) - 2)
  const reachable = sinceEntry <= candles.length && sinceEntry + 4 <= fits(MIN_SLOT)
  const view = candles.slice(-Math.max(fits(SLOT), reachable ? sinceEntry + 4 : 0))
  if (width === 0 || view.length === 0) return <div ref={boxRef} style={{ height }} />

  const last = view[view.length - 1]
  const plotBottom = height - BOTTOM
  const [min, max] = fitRange(
    Math.min(...view.map((c) => c.low)),
    Math.max(...view.map((c) => c.high)),
    [...(entry ? [entry.price] : []), ...levels.map((l) => l.value)],
  )
  const slot = plotWidth / (view.length + 2)
  const x = (index: number) => (index + 0.5) * slot
  const y = (value: number) => TOP + ((max - value) / (max - min)) * (plotBottom - TOP)

  const now: PlotLevel = { name: '', value: last.close, color: 'var(--ck-ink)' }
  const lines = [
    ...(entry ? [{ name: fa.positionChart.entry, value: entry.price, color: 'var(--ck-gold)' }] : []),
    ...levels,
    now,
  ].map((level) => ({ ...level, edge: level.value > max ? '▲ ' : level.value < min ? '▼ ' : '' }))
  const badges = spread(lines.map((l) => y(l.value)), TOP, plotBottom)

  // Negative when it was opened before the oldest candle drawn.
  const entryIndex = view.length - sinceEntry
  const entryX = entryIndex < 0 ? 0 : x(entryIndex)

  const shown = view[hover != null && hover < view.length ? hover : view.length - 1]
  const change = (shown.close / shown.open - 1) * 100
  const timeAt = [0, 1, 2].map((n) => Math.round((n / 2) * (view.length - 1))).filter((_, n) => width > 700 || n !== 1)

  const onMove = (event: PointerEvent<SVGSVGElement>) => {
    const at = event.clientX - event.currentTarget.getBoundingClientRect().x
    setHover(Math.min(view.length - 1, Math.max(0, Math.floor(at / slot))))
  }

  return (
    <div ref={boxRef}>
      <p className="ck-dim flex flex-wrap items-baseline gap-x-3 text-xs" aria-hidden="true">
        <span className="ck-num">{dateTimeText(shown.openTime)}</span>
        {(['open', 'high', 'low', 'close'] as const).map((key) => (
          <span key={key}>
            {fa.positionChart.ohlc[key]} <span className="ck-num ck-muted">{priceText(shown[key])}</span>
          </span>
        ))}
        <span className={`ck-num ${change >= 0 ? 'ck-green' : 'ck-coral'}`}>{signedPercentText(change)}</span>
      </p>
      <svg
        width={width}
        height={height}
        className="mt-1 block cursor-crosshair"
        style={{ direction: 'ltr', fontVariantNumeric: 'tabular-nums' }}
        role="img"
        aria-label={ariaLabel}
        onPointerMove={onMove}
        onPointerLeave={() => setHover(null)}
      >
        {ticks(min, max)
          .filter((value) => value > min && value < max)
          .map((value) => (
            <g key={value}>
              <line x1={0} x2={plotWidth} y1={y(value)} y2={y(value)} stroke="var(--ck-line-soft)" />
              {badges.every((badge) => Math.abs(badge - y(value)) >= BADGE) && (
                <text x={plotWidth + 8} y={y(value) + 4} fontSize="11" fill="var(--ck-dim)">
                  {priceText(value)}
                </text>
              )}
            </g>
          ))}
        {timeAt.map((index, n) => (
          <text
            key={index}
            x={n === 0 ? 0 : x(index)}
            y={height - 7}
            textAnchor={n === 0 ? 'start' : n === timeAt.length - 1 ? 'end' : 'middle'}
            fontSize="11"
            fill="var(--ck-dim)"
          >
            {dateTimeText(view[index].openTime)}
          </text>
        ))}

        {entry && (
          <rect
            x={entryX}
            width={plotWidth - entryX}
            y={Math.max(TOP, Math.min(y(entry.price), y(last.close)))}
            height={Math.abs(
              Math.min(plotBottom, Math.max(TOP, y(entry.price))) - y(last.close),
            )}
            fill={last.close >= entry.price === entry.isLong ? UP : DOWN}
            opacity="0.1"
          />
        )}

        {view.map((candle, index) => {
          const color = candle.close >= candle.open ? UP : DOWN
          const top = y(Math.max(candle.open, candle.close))
          return (
            <g key={candle.openTime}>
              <line x1={x(index)} x2={x(index)} y1={y(candle.high)} y2={y(candle.low)} stroke={color} />
              <rect
                x={x(index) - slot * 0.35}
                width={slot * 0.7}
                y={top}
                height={Math.max(1, y(Math.min(candle.open, candle.close)) - top)}
                fill={color}
              />
            </g>
          )
        })}

        {lines.map((line, index) => {
          const at = badges[index]
          const isNow = index === lines.length - 1
          return (
            <g key={index}>
              {!line.edge && (
                <line
                  x1={0}
                  x2={plotWidth}
                  y1={y(line.value)}
                  y2={y(line.value)}
                  stroke={line.color}
                  strokeDasharray={isNow ? '2 3' : '6 4'}
                  opacity={isNow ? 0.6 : 1}
                />
              )}
              <rect x={plotWidth + 2} width={AXIS - 2} y={at - 8} height={16} fill={line.color} />
              <text x={plotWidth + 7} y={at + 4} fontSize="11" fontWeight="600" fill="var(--ck-bg)">
                {line.edge}
                {priceText(line.value)}
              </text>
              {line.name && (
                <text
                  // The entry's name makes way for its dot when that is at the left end.
                  x={line.color === 'var(--ck-gold)' && entryIndex >= 0 && entryX < 60 ? entryX + 10 : 6}
                  y={at + 4}
                  fontSize="12"
                  fontWeight="600"
                  fill={line.color}
                  stroke="var(--ck-panel)"
                  strokeWidth="4"
                  paintOrder="stroke"
                >
                  {line.name}
                </text>
              )}
            </g>
          )
        })}

        {entry && entryIndex >= 0 && (
          <circle cx={entryX} cy={y(entry.price)} r="5" fill="var(--ck-gold)" stroke="var(--ck-panel)" strokeWidth="2" />
        )}
        {hover != null && hover < view.length && (
          <line x1={x(hover)} x2={x(hover)} y1={TOP} y2={plotBottom} stroke="var(--ck-dim)" />
        )}
      </svg>
      {entry && entryIndex < 0 && <p className="ck-dim mt-1 text-xs">{fa.positionChart.entryOutOfView}</p>}
    </div>
  )
}

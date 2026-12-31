import { dispose, init, registerLocale, utils, type Chart, type DeepPartial, type Period, type Styles } from 'klinecharts'
import { useCallback, useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { fa } from '../../i18n/fa'
import type { ChartCandle } from '../../lib/apiTypes'
import { readDrawings, readIndicators, writeDrawings, writeIndicators, type Drawing } from '../../lib/chartStorage'
import { dateTimeText, priceText } from '../../lib/tradingFormat'
import { rangeWith, type PlotLevel, type PlotLines } from './positionLevels'

const AXIS = 82
/** Candles get this narrow, no narrower, when that brings the entry into view. */
const MIN_SLOT = 3
const SLOT = 6
/** Room after the last candle for the levels' names. */
const RIGHT_GAP = 60
const PANE = 'candle_pane'
const SUB_PANE = 90
const POSITION = 'position'
const DRAWINGS = 'drawings'

/** `isOverlay`: shares the candles' own scale; the others get a pane of their own below. */
const INDICATORS = [
  { name: 'EMA', params: [20, 50], isOverlay: true },
  { name: 'MA', params: [20, 50], isOverlay: true },
  { name: 'BOLL', params: [20, 2], isOverlay: true },
  { name: 'SAR', params: [2, 2, 20], isOverlay: true },
  { name: 'VOL', params: [20], isOverlay: false },
  { name: 'RSI', params: [14], isOverlay: false },
  { name: 'MACD', params: [12, 26, 9], isOverlay: false },
  { name: 'KDJ', params: [9, 3, 3], isOverlay: false },
]
const NAMES = INDICATORS.map((i) => i.name)
const TOOLS = ['segment', 'rayLine', 'horizontalStraightLine', 'parallelStraightLine', 'fibonacciLine', 'brush'] as const

const PERIODS: Record<string, Period['type']> = { m: 'minute', h: 'hour', d: 'day', w: 'week' }
const MONTH_DAY = new Intl.DateTimeFormat('fa-IR-u-ca-persian-nu-latn', { month: '2-digit', day: '2-digit' })

registerLocale('fa', { ...fa.positionChart.ohlc, volume: '', change: '', turnover: '', second: '', minute: '', hour: '', day: '', week: '', month: '', year: '' })

const toBar = ({ openTime, ...values }: ChartCandle) => ({ timestamp: Date.parse(openTime), ...values })

/** Live candles with the position's levels, plus the viewer's own indicators and lines. */
export function CandlePlot({
  symbol,
  interval,
  candles,
  entry,
  levels,
  ariaLabel,
}: {
  /** The market and timeframe are fixed for the life of the chart: key it on them. */
  symbol: string
  interval: string
  candles: ChartCandle[]
  entry?: { price: number; at: string; isLong: boolean }
  /** `color` names a CSS variable. */
  levels: PlotLevel[]
  ariaLabel: string
}) {
  const boxRef = useRef<HTMLDivElement>(null)
  const chartRef = useRef<Chart | null>(null)
  const pushRef = useRef<((bar: ReturnType<typeof toBar>) => void) | null>(null)
  const linesRef = useRef<PlotLines>({ levels: [], ground: '' })
  const candlesRef = useRef(candles)
  candlesRef.current = candles

  const [indicators, setIndicators] = useState(() => readIndicators(NAMES, ['EMA', 'VOL']))
  const [drawing, setDrawing] = useState<{ id: string; tool: string } | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const [drawnCount, setDrawnCount] = useState(0)
  const isEditingRef = useRef(false)
  isEditingRef.current = drawing != null || selected != null

  // The candle it was opened in; none when even the oldest is newer, and the entry is out of reach.
  const entryIndex = entry ? candles.filter((c) => Date.parse(c.openTime) <= Date.parse(entry.at)).length - 1 : -1
  const last = candles[candles.length - 1].close
  const points = [
    ...(entry ? [{ value: entry.price, timestamp: entryIndex >= 0 ? Date.parse(candles[entryIndex].openTime) : undefined }] : []),
    ...levels.map(({ value }) => ({ value })),
    { value: last },
  ]

  const addDrawing = useCallback(
    (drawn: { name: string; points?: Drawing['points'] }) => {
      // Microtask: the chart calls back before it has finished adding or removing the line itself.
      const save = () =>
        queueMicrotask(() => {
          const kept = (chartRef.current?.getOverlays({ groupId: DRAWINGS }) ?? []).filter((o) => o.currentStep === -1)
          writeDrawings(symbol, kept.map((o) => ({ name: o.name, points: o.points.map((p) => ({ timestamp: p.timestamp!, value: p.value! })) })))
          setDrawnCount(kept.length)
        })
      return chartRef.current?.createOverlay({
        ...drawn,
        groupId: DRAWINGS,
        paneId: PANE,
        onDrawEnd: () => {
          setDrawing(null)
          save()
        },
        onPressedMoveEnd: save,
        onRemoved: () => {
          setSelected(null)
          save()
        },
        onSelected: ({ overlay }) => setSelected(overlay.id),
        onDeselected: () => setSelected(null),
      }) as string | null | undefined
    },
    [symbol],
  )

  useEffect(() => {
    const box = boxRef.current
    if (!box) return
    const css = getComputedStyle(box)
    const chart = init(box, {
      locale: 'fa',
      // Without it 0.0008 is written 0.0{3}8.
      decimalFold: { format: String },
      styles: chartStyles((name) => css.getPropertyValue(name).trim(), css.fontFamily, box.clientWidth < 560),
      formatter: {
        formatDate: ({ dateTimeFormat, timestamp, template, type }) =>
          type !== 'xAxis'
            ? dateTimeText(new Date(timestamp).toISOString())
            : template.startsWith('HH')
              ? utils.formatDate(dateTimeFormat, timestamp, template)
              : MONTH_DAY.format(timestamp),
      },
    })
    if (!chart) return
    chartRef.current = chart

    const [, span, unit] = /^(\d+)([mhdw])$/.exec(interval) ?? [null, '1', 'h']
    const decimals = candlesRef.current.map((c) => priceText(c.close).split('.')[1]?.length ?? 0)
    chart.setSymbol({ ticker: symbol, pricePrecision: Math.max(...decimals), volumePrecision: 0 })
    chart.setPeriod({ type: PERIODS[unit], span: Number(span) })
    chart.setDataLoader({
      getBars: ({ callback }) => callback(candlesRef.current.map(toBar), false),
      subscribeBar: ({ callback }) => {
        pushRef.current = callback
      },
    })
    chart.overrideYAxis({ paneId: PANE, createRange: rangeWith(() => linesRef.current), gap: { top: 46, bottom: 14 } })

    const stored = readDrawings(symbol, TOOLS)
    stored.forEach(addDrawing)
    setDrawnCount(stored.length)

    const releaseTouch = letPageScroll(box, () => isEditingRef.current)
    chart.getDom()!.style.touchAction = 'pan-y'

    return () => {
      releaseTouch()
      chartRef.current = null
      pushRef.current = null
      dispose(chart)
    }
  }, [symbol, interval, addDrawing])

  // Once: afterwards the zoom is the viewer's.
  useEffect(() => {
    const sinceEntry = candles.length - entryIndex + 6
    const fit = (boxRef.current!.clientWidth - AXIS - RIGHT_GAP) / sinceEntry
    chartRef.current?.setBarSpace(entryIndex >= 0 && fit >= MIN_SLOT ? Math.min(SLOT, fit) : SLOT)
    chartRef.current?.setOffsetRightDistance(RIGHT_GAP)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const pointsKey = JSON.stringify(points)
  useEffect(() => {
    const chart = chartRef.current
    if (!chart) return
    const css = getComputedStyle(boxRef.current!)
    const color = (name: string) => css.getPropertyValue(name).trim()
    linesRef.current = {
      levels: [
        ...(entry ? [{ name: fa.positionChart.entry, value: entry.price, color: color('--ck-gold') }] : []),
        ...levels.map((level) => ({ ...level, color: color(level.color) })),
        { name: '', value: last, color: color('--ck-ink') },
      ],
      band: entry && color(last >= entry.price === entry.isLong ? '--ck-green' : '--ck-coral'),
      ground: color('--ck-panel'),
    }
    const position = { id: POSITION, name: 'positionLevels', paneId: PANE, points, extendData: () => linesRef.current }
    if (!chart.overrideOverlay(position)) chart.createOverlay(position)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pointsKey])

  // After the levels, because each new price also redraws the scale that has to hold them.
  useEffect(() => {
    const chart = chartRef.current
    if (!chart) return
    const bars = candles.map(toBar)
    const shown = chart.getDataList().at(-1)?.timestamp ?? 0
    if (bars[0].timestamp > shown) chart.resetData() // Away for longer than the whole window.
    else bars.filter((bar) => bar.timestamp >= shown).forEach((bar) => pushRef.current?.(bar))
  }, [candles])

  useEffect(() => {
    const chart = chartRef.current
    if (!chart) return
    for (const { name, params, isOverlay } of INDICATORS) {
      const isOn = chart.getIndicators({ name }).length > 0
      if (isOn && !indicators.includes(name)) chart.removeIndicator({ name })
      if (isOn || !indicators.includes(name)) continue
      const precision = name === 'MACD' ? chart.getSymbol()!.pricePrecision + 2 : 2
      chart.createIndicator({ name, calcParams: params, ...(isOverlay ? { paneId: PANE } : { precision }) }, isOverlay)
      if (name === 'MACD') {
        // The library doubles the histogram, the Chinese convention; Binance and TradingView do not.
        const { calc } = chart.getIndicators({ name })[0]
        chart.overrideIndicator({
          name,
          calc: async (bars, self) =>
            ((await calc(bars, self)) as { macd?: number }[]).map((row) => (row.macd == null ? row : { ...row, macd: row.macd / 2 })),
        })
      }
    }
  }, [indicators])

  const toggleIndicator = (name: string) => {
    const next = NAMES.filter((n) => (n === name) !== indicators.includes(n))
    setIndicators(next)
    writeIndicators(next)
  }

  const pickTool = (tool: string) => {
    if (drawing) chartRef.current?.removeOverlay({ id: drawing.id })
    const id = drawing?.tool === tool ? null : addDrawing({ name: tool })
    setDrawing(id ? { id, tool } : null)
  }

  const subPanes = INDICATORS.filter((i) => !i.isOverlay && indicators.includes(i.name)).length

  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center gap-x-4 gap-y-2 text-xs">
        <Group label={fa.positionChart.indicators}>
          {NAMES.map((name) => (
            <Toggle key={name} isOn={indicators.includes(name)} onClick={() => toggleIndicator(name)}>
              <span className="ck-num">{name}</span>
            </Toggle>
          ))}
        </Group>
        <Group label={fa.positionChart.tools.title}>
          {TOOLS.map((tool) => (
            <Toggle key={tool} isOn={drawing?.tool === tool} onClick={() => pickTool(tool)}>
              {fa.positionChart.tools[tool]}
            </Toggle>
          ))}
        </Group>
        <span className="flex flex-wrap gap-1">
          {selected && (
            <Toggle onClick={() => chartRef.current?.removeOverlay({ id: selected })}>{fa.positionChart.removeSelected}</Toggle>
          )}
          {drawnCount > 0 && (
            <Toggle onClick={() => chartRef.current?.removeOverlay({ groupId: DRAWINGS })}>{fa.positionChart.clear}</Toggle>
          )}
          <Toggle onClick={() => chartRef.current?.scrollToRealTime(200)}>{fa.positionChart.latest}</Toggle>
        </span>
      </div>
      {/* The canvas draws left to right whatever the page does. */}
      <div
        ref={boxRef}
        dir="ltr"
        role="img"
        aria-label={ariaLabel}
        className="h-(--plot) sm:h-(--plot-wide)"
        style={{ '--plot': `${320 + subPanes * SUB_PANE}px`, '--plot-wide': `${400 + subPanes * SUB_PANE}px` } as CSSProperties}
      />
      {(drawing || drawnCount > 0) && (
        <p className="ck-dim mt-1 text-xs" role="status">
          {drawing ? fa.positionChart.drawing : fa.positionChart.drawn}
        </p>
      )}
      {entry && entryIndex < 0 && <p className="ck-dim mt-1 text-xs">{fa.positionChart.entryOutOfView}</p>}
    </div>
  )
}

function Group({ label, children }: { label: string; children: ReactNode }) {
  return (
    <span className="flex flex-wrap items-center gap-1" role="group" aria-label={label}>
      <span className="ck-muted me-1">{label}</span>
      {children}
    </span>
  )
}

/** `isOn` left out: a plain action, not a toggle. */
export function Toggle({ isOn, onClick, children }: { isOn?: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={isOn}
      onClick={onClick}
      className={`cursor-pointer border px-2 py-0.5 ${isOn ? 'ck-mint border-current' : 'ck-border ck-muted hover:brightness-125'}`}
    >
      {children}
    </button>
  )
}

/**
 * The chart claims every touch, and on a phone it fills most of the screen. An upright swipe goes back to
 * the page, unless a line is being drawn or moved.
 */
function letPageScroll(box: HTMLElement, isEditing: () => boolean): () => void {
  let start: Touch | null = null
  let isUpright: boolean | null = null
  const onStart = (event: TouchEvent) => {
    start = event.touches.length === 1 ? event.touches[0] : null
    isUpright = null
  }
  const onMove = (event: TouchEvent) => {
    if (!start || event.touches.length !== 1 || isEditing()) return
    const [x, y] = [Math.abs(event.touches[0].pageX - start.pageX), Math.abs(event.touches[0].pageY - start.pageY)]
    if (isUpright == null && x + y >= 4) isUpright = y > x
    if (isUpright) event.stopPropagation()
  }
  box.addEventListener('touchstart', onStart, { capture: true, passive: true })
  box.addEventListener('touchmove', onMove, { capture: true, passive: true })
  return () => {
    box.removeEventListener('touchstart', onStart, true)
    box.removeEventListener('touchmove', onMove, true)
  }
}

/** `isNarrow`: a phone has no room for more than the close and the indicators' values over the candles. */
function chartStyles(color: (name: string) => string, family: string, isNarrow: boolean): DeepPartial<Styles> {
  const [up, down, dim, ink, line, soft, panel, teal] = [
    '--ck-green', '--ck-coral', '--ck-dim', '--ck-ink', '--ck-line', '--ck-line-soft', '--ck-panel', '--ck-teal',
  ].map(color)
  const text = { family, color: dim, size: 11 }
  const series = ['--ck-teal', '--ck-amber', '--ck-gold'].map((name) => ({ color: color(name), size: 1.5 }))
  const bar = { upColor: up, downColor: down, noChangeColor: dim }
  return {
    grid: { horizontal: { color: soft, style: 'solid' }, vertical: { show: false } },
    candle: {
      bar: {
        ...bar,
        ...{ upBorderColor: up, downBorderColor: down, noChangeBorderColor: dim },
        ...{ upWickColor: up, downWickColor: down, noChangeWickColor: dim },
      },
      // The price now is one of the position's levels, so that its badge makes way for theirs.
      priceMark: { show: false },
      tooltip: {
        title: { show: false },
        legend: {
          ...text,
          template: (isNarrow ? (['close'] as const) : (['time', 'open', 'high', 'low', 'close'] as const)).map((key) => ({ title: `${fa.positionChart.ohlc[key]} `, value: { text: `{${key}}`, color: ink } })),
        },
      },
    },
    indicator: { lines: series, bars: [bar], circles: [bar], lastValueMark: { show: false }, tooltip: { title: { ...text, show: !isNarrow }, legend: text } },
    xAxis: { axisLine: { color: line }, tickLine: { show: false }, tickText: text },
    yAxis: { size: AXIS, axisLine: { color: line }, tickLine: { show: false }, tickText: text },
    separator: { color: line },
    crosshair: {
      horizontal: { line: { color: dim }, text: { family, color: ink, backgroundColor: line, borderColor: line } },
      vertical: { line: { color: dim }, text: { family, color: ink, backgroundColor: line, borderColor: line } },
    },
    overlay: {
      point: { color: teal, borderColor: `${teal}55`, activeColor: teal, activeBorderColor: `${teal}55` },
      line: { color: teal },
      rect: { color: `${teal}22`, borderColor: teal },
      polygon: { color: `${teal}22`, borderColor: teal },
      text: { family, color: panel, backgroundColor: teal, borderColor: teal },
    },
  }
}

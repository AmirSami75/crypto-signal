import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { fa } from '../../i18n/fa'
import { api } from '../../lib/api'
import type { BotDetail, BotPosition } from '../../lib/apiTypes'
import { cadenceText, dateTimeText, moneyText, priceText, quantityText, signedMoneyText, signedPercentText } from '../../lib/tradingFormat'
import { useInterval } from '../../lib/useInterval'
import { useResource } from '../../lib/useResource'
import { CandlePlot } from './CandlePlot'

const INTERVALS = ['5m', '15m', '1h', '4h']
const CANDLES = 300
const POLL_MS = 3_000
/** Several missed reads: the chart stops calling itself live. */
const LIVE_WINDOW_MS = 15_000

const tone = (value: number) => (value > 0 ? 'ck-mint' : value < 0 ? 'ck-coral' : '')

/** The market a bot holds, live and on the bot's own timeframe, with its entry, take-profit and stop. */
export function PositionChart({ bot }: { bot: BotDetail }) {
  const [interval, setInterval] = useState(bot.interval)
  const position = bot.openPositions[0]
  // A scanner's or portfolio bot's own symbol is `*`, which is no market; flat, it shows the reference one.
  const symbol = position?.symbol ?? (bot.symbol === '*' ? 'BTCUSDT' : bot.symbol)

  return (
    <section className="cockpit ck-fa ck-panel" aria-label={fa.positionChart.title}>
      <header className="ck-head flex-wrap">
        <span className="flex items-baseline gap-2">
          <span className="ck-num text-sm font-bold" style={{ color: 'var(--ck-ink)' }}>
            {symbol}
          </span>
          {position ? (
            <span className={position.direction === 'Long' ? 'ck-green' : 'ck-coral'}>{fa.live.side[position.direction]}</span>
          ) : (
            <span>{fa.positionChart.noPosition}</span>
          )}
        </span>
        <span className="flex gap-1" role="group" aria-label={fa.monitor.intervalLabel}>
          {(INTERVALS.includes(bot.interval) ? INTERVALS : [bot.interval, ...INTERVALS]).map((option) => (
            <button
              key={option}
              type="button"
              aria-pressed={option === interval}
              onClick={() => setInterval(option)}
              className={`ck-num cursor-pointer border px-2 py-0.5 ${option === interval ? 'ck-mint border-current' : 'ck-border ck-muted hover:brightness-125'}`}
            >
              {option}
            </button>
          ))}
        </span>
      </header>
      {/* Keyed: another market or timeframe starts empty instead of showing the old candles under a new name. */}
      <ChartBody key={`${symbol} ${interval}`} venue={bot.venue} symbol={symbol} interval={interval} position={position} />
    </section>
  )
}

function ChartBody({
  venue,
  symbol,
  interval,
  position,
}: {
  venue: string
  symbol: string
  interval: string
  position?: BotPosition
}) {
  const { data, error, isLoading, isRefreshing, refetch } = useResource(
    useCallback(
      (signal: AbortSignal) => api.charts.candles(venue, symbol, interval, CANDLES, signal, true),
      [venue, symbol, interval],
    ),
  )
  const [readAt, setReadAt] = useState(0)
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (data) setReadAt(Date.now())
  }, [data])
  useInterval(() => setNow(Date.now()), 1_000)
  // A refetch aborts the read in flight, so a slow one is left to finish.
  useInterval(() => {
    if (!isLoading && !isRefreshing && document.visibilityState === 'visible') refetch()
  }, POLL_MS)

  if (!data) {
    return error ? (
      <p className="ck-coral px-4 py-16 text-center text-sm" role="alert">
        {fa.positionChart.failed} <bdi>{error}</bdi>
      </p>
    ) : (
      <div className="h-[30rem] animate-pulse" aria-busy="true" />
    )
  }

  const price = data[data.length - 1].close
  const isLive = now - readAt < LIVE_WINDOW_MS
  const { takeProfitPrice: takeProfit, stopLossPrice: stopLoss } = position ?? {}
  const pnl = position ? resultAt(position, price) : 0

  const level = (value: number | null | undefined) =>
    position && value != null
      ? {
          value: priceText(value),
          note: `${fa.positionChart.away(signedPercentText((value / price - 1) * 100, 1))} · ${fa.positionChart.wouldGive(signedMoneyText(resultAt(position, value)))}`,
        }
      : { value: fa.positionChart.unset, note: undefined }

  return (
    <div className="space-y-3 px-3 py-3">
      <div className="flex flex-wrap items-end gap-x-6 gap-y-2">
        {position && (
          <p className="flex items-baseline gap-3">
            <span className={`ck-kpi text-4xl ${pnl >= 0 ? 'ck-kpi-mint' : 'ck-kpi-coral'}`}>
              {signedPercentText((pnl / position.entryNotional) * 100)}
            </span>
            <span className={`text-sm ${tone(pnl)}`}>
              <span className="ck-num">{signedMoneyText(pnl)}</span> {fa.live.dollars}
            </span>
          </p>
        )}
        <p className="text-sm">
          <span className="ck-muted">{fa.positionChart.price}</span>{' '}
          <span className="ck-num text-lg font-semibold" style={{ color: 'var(--ck-ink)' }}>
            {priceText(price)}
          </span>
        </p>
        <span className={`ms-auto flex items-center gap-1.5 text-xs ${isLive ? 'ck-mint' : 'ck-gold'}`} role="status">
          <span className="inline-block size-2 rounded-full bg-current" aria-hidden="true" />
          {isLive ? fa.live.live : fa.live.stale}
        </span>
      </div>

      <CandlePlot
        candles={data}
        entry={
          position && { price: position.averageEntryPrice, at: position.openedAt, isLong: position.direction === 'Long' }
        }
        levels={[
          ...(stopLoss != null ? [{ name: fa.positionChart.stopLoss, value: stopLoss, color: 'var(--ck-coral)' }] : []),
          ...(takeProfit != null ? [{ name: fa.positionChart.takeProfit, value: takeProfit, color: 'var(--ck-green)' }] : []),
        ]}
        ariaLabel={`${symbol} ${interval} ${fa.positionChart.price} ${priceText(price)}`}
      />

      {position && (
        <dl className="ck-border-soft grid grid-cols-2 gap-x-4 gap-y-3 border-t pt-3 md:grid-cols-3 lg:grid-cols-6">
          <Fact label={fa.positionChart.entry} value={priceText(position.averageEntryPrice)} note={dateTimeText(position.openedAt)} />
          <Fact label={fa.positionChart.takeProfit} {...level(takeProfit)} tone="ck-green" />
          <Fact label={fa.positionChart.stopLoss} {...level(stopLoss)} tone="ck-coral" />
          <Fact
            label={fa.positionChart.size}
            value={moneyText(position.entryNotional)}
            note={<span className="ck-num">{`${quantityText(position.quantity)} ${symbol.replace(/USDT$/, '')}`}</span>}
          />
          <Fact label={fa.positionChart.fees} value={signedMoneyText(-position.feesPaid)} />
          <Fact
            label={fa.positionChart.held}
            value={cadenceText(Math.max(60, Math.floor((now - Date.parse(position.openedAt)) / 60_000) * 60))}
            isText
          />
        </dl>
      )}
    </div>
  )
}

/** What the position has earned with the market at this price, after the fees paid: the wall's own sum. */
function resultAt(position: BotPosition, price: number): number {
  const side = position.direction === 'Long' ? 1 : -1
  return side * (price - position.averageEntryPrice) * position.quantity + position.realizedPnl - position.feesPaid
}

function Fact({
  label,
  value,
  note,
  tone = '',
  isText = false,
}: {
  label: string
  value: string
  note?: ReactNode
  tone?: string
  /** Persian words keep the page's direction; numbers read left to right. */
  isText?: boolean
}) {
  return (
    <div>
      <dt className="ck-muted text-xs">{label}</dt>
      <dd className={`mt-0.5 font-semibold ${tone}`} style={tone ? undefined : { color: 'var(--ck-ink)' }}>
        <span className={isText ? '' : 'ck-num'}>{value}</span>
      </dd>
      {note && <dd className="ck-dim text-xs">{note}</dd>}
    </div>
  )
}

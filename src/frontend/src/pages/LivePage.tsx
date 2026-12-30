import { useCallback, useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { CkPanel } from '../components/fleet/ck'
import { LiveBotGrid } from '../components/live/LiveBotGrid'
import { LiveEquityChart } from '../components/live/LiveEquityChart'
import { Alert } from '../components/ui/Alert'
import { fa } from '../i18n/fa'
import { api } from '../lib/api'
import type { PortfolioEvent, PortfolioLive } from '../lib/apiTypes'
import {
  countText,
  dateTimeText,
  moneyText,
  shareText,
  signedMoneyText,
  signedPercentText,
  timeText,
} from '../lib/tradingFormat'
import { useInterval } from '../lib/useInterval'
import { useResource } from '../lib/useResource'
import { ROUTES, botMonitorPath } from '../routes'

const POLL_MS = 3_000
/** Several missed reads: the page stops calling itself live. */
const LIVE_WINDOW_MS = 15_000

const tone = (value: number) => (value > 0 ? 'ck-mint' : value < 0 ? 'ck-coral' : 'ck-muted')

/** The first page: what the portfolio bots are doing and have earned. Every number is measured, none is decoration. */
export function LivePage() {
  const { data, error, isLoading, isRefreshing, refetch } = useResource(
    useCallback((signal: AbortSignal) => api.bots.portfolioLive(signal), []),
  )
  const [now, setNow] = useState(() => Date.now())
  useInterval(() => setNow(Date.now()), 1_000)
  // A refetch aborts the read in flight, so a slow one is left to finish.
  useInterval(() => {
    if (!isLoading && !isRefreshing && document.visibilityState === 'visible') refetch()
  }, POLL_MS)

  const isLive = data != null && data.pricesLive && now - Date.parse(data.generatedAt) < LIVE_WINDOW_MS

  return (
    <div className="cockpit ck-fa -mx-4 -my-6 min-h-full px-2 py-2 sm:-mx-6 sm:px-3 lg:-mx-8 lg:-my-8 lg:px-4 lg:py-3">
      <div className="space-y-1.5">
        <header className="ck-panel flex flex-wrap items-center gap-x-4 gap-y-1 px-3 py-2">
          <h1 className="text-base font-bold">{fa.live.title}</h1>
          <span className="ck-pill ck-pill-muted">{fa.live.demo}</span>
          {data?.bookDay && (
            <span className="ck-muted text-xs">
              {fa.live.bookDay} <span className="ck-num">{data.bookDay}</span>
            </span>
          )}
          {data && data.alerts.length > 0 && (
            <a href="#live-alerts" className="ck-pill ck-pill-danger">
              ⚠ {fa.live.alertCount(countText(data.alerts.length))}
            </a>
          )}
          <span className={`ms-auto flex items-center gap-1.5 text-xs ${isLive ? 'ck-mint' : 'ck-gold'}`} role="status">
            <span className="inline-block size-2 rounded-full bg-current" aria-hidden="true" />
            {isLive ? fa.live.live : fa.live.stale}
          </span>
          {data && <span className="ck-num ck-muted text-xs">{timeText(data.generatedAt)}</span>}
        </header>

        {error && <Alert tone="error">{error}</Alert>}
        {!data ? isLoading && <div className="ck-panel h-96 animate-pulse" aria-busy="true" /> : <LiveBoard live={data} />}
      </div>
    </div>
  )
}

function LiveBoard({ live }: { live: PortfolioLive }) {
  const holding = live.bots.filter((bot) => bot.symbol)
  const active = live.bots.filter((bot) => bot.status === 'Active').length
  const longs = holding.filter((bot) => bot.direction === 'Long').length
  const engaged = live.longNotional + live.shortNotional
  const winning = holding.filter((bot) => (bot.pnl ?? 0) > 0).length

  return (
    <>
      <div className="grid gap-1.5 xl:grid-cols-[1fr_1.7fr]">
        <CkPanel title={fa.live.pnlTitle} right={live.startedAt && `${fa.live.since} ${dateTimeText(live.startedAt)}`}>
          <div className="px-4 pt-4 pb-3">
            <p>
              <span className={`ck-kpi text-6xl sm:text-7xl ${live.netPnl >= 0 ? 'ck-kpi-mint' : 'ck-kpi-coral'}`}>
                {signedMoneyText(live.netPnl)}
              </span>
            </p>
            <p className="ck-muted mt-3 text-sm">
              {fa.live.dollars} ·{' '}
              <span className="ck-num">{signedPercentText(live.capital > 0 ? (live.netPnl / live.capital) * 100 : 0)}</span>{' '}
              {fa.live.ofCapital(countText(live.capital))}
            </p>
            <dl className="ck-border-soft mt-4 grid grid-cols-3 gap-2 border-t pt-3">
              <Figure label={fa.live.openPnl} tone={tone(live.openPnl)}>
                {signedMoneyText(live.openPnl)}
              </Figure>
              <Figure label={fa.live.closedPnl} tone={tone(live.closedPnl)}>
                {signedMoneyText(live.closedPnl)}
              </Figure>
              <Figure label={fa.live.fees}>{signedMoneyText(-live.fees)}</Figure>
            </dl>
            <p className="ck-dim mt-3 text-xs">{fa.live.fundingNote}</p>
          </div>
        </CkPanel>
        <CkPanel title={fa.live.chartTitle}>
          <LiveEquityChart live={live} />
        </CkPanel>
      </div>

      <CkPanel title={fa.live.statusTitle}>
        <dl className="grid grid-cols-2 gap-x-4 gap-y-3 px-4 py-3 md:grid-cols-4">
          <Figure label={fa.live.activeBots}>
            {countText(active)}/{countText(live.bots.length)}
          </Figure>
          <Figure label={fa.live.openPositions} note={fa.live.winningNow(countText(winning))}>
            {countText(holding.length)}
          </Figure>
          <Figure
            label={fa.live.engaged}
            note={live.capital > 0 ? fa.live.engagedShare(shareText(engaged / live.capital, 0)) : undefined}
          >
            {moneyText(engaged)}
          </Figure>
          <Figure
            label={fa.live.closedTrades}
            note={live.closedTrades > 0 ? fa.live.winRate(shareText(live.wins / live.closedTrades, 0)) : undefined}
          >
            {countText(live.closedTrades)}
          </Figure>
        </dl>
        {engaged > 0 && (
          <div className="px-4 pb-3 text-xs">
            <div className="flex h-2 gap-0.5" aria-hidden="true">
              <span style={{ width: `${(live.longNotional / engaged) * 100}%`, background: 'var(--ck-green)' }} />
              <span className="flex-1" style={{ background: 'var(--ck-coral)' }} />
            </div>
            <div className="ck-muted mt-1.5 flex justify-between">
              <span>{fa.live.sideTotal(fa.live.side.Long, countText(longs), moneyText(live.longNotional))}</span>
              <span>
                {fa.live.sideTotal(fa.live.side.Short, countText(holding.length - longs), moneyText(live.shortNotional))}
              </span>
            </div>
          </div>
        )}
      </CkPanel>

      <CkPanel title={fa.live.botsTitle} right={fa.live.botsHint}>
        {live.bots.length > 0 ? (
          <LiveBotGrid bots={live.bots} />
        ) : (
          <p className="ck-muted px-4 py-8 text-center text-sm">{fa.live.noBots}</p>
        )}
      </CkPanel>

      <div className="grid gap-1.5 xl:grid-cols-[1fr_1.7fr]">
        <CkPanel id="live-alerts" title={fa.live.alertsTitle} right={countText(live.alerts.length)}>
          {live.alerts.length === 0 ? (
            <p className="ck-mint px-4 py-4 text-sm">✓ {fa.live.noAlerts}</p>
          ) : (
            <ul className="max-h-80 space-y-2 overflow-y-auto px-4 py-3 text-sm">
              {live.alerts.map((alert, index) => (
                <li key={index}>
                  <span className="ck-gold">⚠ {fa.live.alert[alert.code] ?? alert.code}</span>{' '}
                  {alert.botId && (
                    <Link to={botMonitorPath(alert.botId)} className="ck-num underline">
                      {alert.botName}
                    </Link>
                  )}
                  {alert.detail && (
                    <span className="ck-muted block text-xs">
                      <bdi>{alert.detail}</bdi>
                    </span>
                  )}
                </li>
              ))}
            </ul>
          )}
        </CkPanel>
        <CkPanel title={fa.live.eventsTitle} right={<Link to={ROUTES.portfolio}>{fa.live.toPortfolio}</Link>}>
          {live.events.length === 0 ? (
            <p className="ck-muted px-4 py-4 text-sm">{fa.live.noEvents}</p>
          ) : (
            <ul className="max-h-80 overflow-y-auto px-4 py-1.5 text-sm">
              {live.events.map((event, index) => (
                <EventRow key={index} event={event} />
              ))}
            </ul>
          )}
        </CkPanel>
      </div>
    </>
  )
}

function Figure({
  label,
  note,
  tone = '',
  children,
}: {
  label: string
  note?: string
  tone?: string
  children: ReactNode
}) {
  return (
    <div>
      <dt className="ck-muted text-xs">{label}</dt>
      <dd className={`mt-0.5 text-xl font-semibold ${tone}`}>
        <span className="ck-num">{children}</span>
      </dd>
      {note && <dd className="ck-dim text-xs">{note}</dd>}
    </div>
  )
}

function EventRow({ event }: { event: PortfolioEvent }) {
  return (
    <li className="ck-border-soft flex flex-wrap items-baseline gap-x-3 border-b py-1.5 last:border-b-0">
      <span className="ck-num ck-dim text-xs">{timeText(event.at)}</span>
      <Link to={botMonitorPath(event.botId)} className="ck-num font-semibold">
        {event.symbol.replace(/USDT$/, '')}
      </Link>
      <span className="ck-muted">
        {event.closeReason
          ? fa.live.closed(fa.trading.closeReason[event.closeReason] ?? event.closeReason)
          : fa.live.opened(fa.live.side[event.direction] ?? event.direction)}
      </span>
      <span className={`ck-num ms-auto ${event.pnl == null ? 'ck-muted' : tone(event.pnl)}`}>
        {event.pnl == null ? moneyText(event.notional) : signedMoneyText(event.pnl)}
      </span>
    </li>
  )
}

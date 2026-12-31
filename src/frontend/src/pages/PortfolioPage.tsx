import { useCallback, useState } from 'react'
import { useAuth } from '../auth/AuthContext'
import { PERMISSIONS, can } from '../auth/permissions'
import { DirectionBadge } from '../components/trading/TradingBadges'
import { Alert } from '../components/ui/Alert'
import { Button } from '../components/ui/Button'
import { Card, Eyebrow } from '../components/ui/Card'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { DataTable, type Column } from '../components/ui/DataTable'
import { StatCard } from '../components/ui/StatCard'
import { fa } from '../i18n/fa'
import { api } from '../lib/api'
import type { CoinFundamentals, PortfolioTarget } from '../lib/apiTypes'
import { countText, dateTimeText, shareText } from '../lib/tradingFormat'
import { useResource } from '../lib/useResource'

const compact = new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 1 })
const compactText = (value: number | null | undefined) => (value == null ? '—' : compact.format(value))

function Change({ value }: { value: number | null | undefined }) {
  if (value == null) return <span className="text-ink-faint">—</span>
  return (
    <span dir="ltr" className={`num ${value >= 0 ? 'text-success' : 'text-danger'}`}>
      {value > 0 ? '+' : ''}
      {shareText(value)}
    </span>
  )
}

const TARGET_COLUMNS: Column<PortfolioTarget>[] = [
  { key: 'coin', header: fa.portfolio.coin, cell: (t) => <span className="font-mono">{t.coin}</span> },
  {
    key: 'direction',
    header: fa.portfolio.direction,
    cell: (t) => <DirectionBadge direction={t.weight > 0 ? 'Long' : 'Short'} />,
  },
  {
    key: 'weight',
    header: fa.portfolio.weight,
    cell: (t) => <span className="num">{shareText(Math.abs(t.weight), 2)}</span>,
  },
  { key: 'momentum', header: fa.portfolio.momentum, cell: (t) => <Change value={t.momentum28d} /> },
  {
    key: 'trend',
    header: fa.portfolio.trend,
    cell: (t) => <span className="num">{t.trendShare == null ? '—' : shareText(t.trendShare, 0)}</span>,
  },
  {
    key: 'volatility',
    header: fa.portfolio.volatility,
    cell: (t) => <span className="num">{t.dailyVolatility == null ? '—' : shareText(t.dailyVolatility)}</span>,
  },
]

const FUNDAMENTAL_COLUMNS: Column<CoinFundamentals>[] = [
  { key: 'coin', header: fa.portfolio.coin, cell: (c) => <span className="font-mono">{c.coin}</span> },
  { key: 'fees', header: fa.portfolio.fees, cell: (c) => <span className="num">{compactText(c.fees30d)}</span> },
  { key: 'feeGrowth', header: fa.portfolio.feeGrowth, cell: (c) => <Change value={c.feeGrowth} /> },
  {
    key: 'addresses',
    header: fa.portfolio.addresses,
    cell: (c) => <span className="num">{compactText(c.activeAddresses)}</span>,
  },
  { key: 'addressGrowth', header: fa.portfolio.addressGrowth, cell: (c) => <Change value={c.addressGrowth} /> },
  { key: 'marketCap', header: fa.portfolio.marketCap, cell: (c) => <span className="num">{compactText(c.marketCap)}</span> },
]

/** The day's book, the bots that follow it, and the fundamental and on-chain readings beside it. */
export function PortfolioPage() {
  const { session } = useAuth()
  const { data: book, error, isLoading } = useResource(useCallback((signal: AbortSignal) => api.bots.portfolio(signal), []))
  const {
    data: page,
    error: botsError,
    refetch,
  } = useResource(useCallback((signal: AbortSignal) => api.bots.paged({ pageNumber: 1, pageSize: 200 }, {}, signal), []))
  const [dialog, setDialog] = useState<'start' | 'pause' | null>(null)

  const bots = (page?.items ?? []).filter((bot) => bot.kind === 'Portfolio')
  const active = bots.filter((bot) => bot.status === 'Active')
  const idle = bots.filter((bot) => bot.status !== 'Active' && bot.status !== 'Faulted')
  const chosen = dialog === 'pause' ? active : idle

  // One by one, so that every bot passes the same start checks as from the bots page. A refusal stops the
  // run and says how far it got; confirming again continues with the rest.
  const apply = async () => {
    let done = 0
    try {
      for (const bot of chosen) {
        await api.bots[dialog === 'pause' ? 'pause' : 'start'](bot.id, { reason: fa.portfolio.reason })
        done += 1
      }
      setDialog(null)
    } catch (cause) {
      throw new Error(
        fa.portfolio.partial(
          countText(done),
          countText(chosen.length),
          cause instanceof Error ? cause.message : fa.errors.unexpected,
        ),
      )
    } finally {
      refetch()
    }
  }

  const market = book?.fundamentals.market
  const unavailable = book?.fundamentals.unavailable ?? []

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <h1 className="text-[1.375rem] font-semibold text-ink">{fa.portfolio.title}</h1>
          <p className="text-sm text-ink-soft">{fa.portfolio.subtitle}</p>
        </div>
        <div className="flex flex-wrap gap-3">
          {can(session, PERMISSIONS.botPause) && active.length > 0 && (
            <Button variant="outline" onClick={() => setDialog('pause')}>
              {fa.portfolio.pauseAll}
            </Button>
          )}
          {can(session, PERMISSIONS.botStart) && idle.length > 0 && (
            <Button onClick={() => setDialog('start')}>{fa.portfolio.startAll}</Button>
          )}
        </div>
      </header>

      {error && <Alert tone="error">{error}</Alert>}
      {botsError && <Alert tone="error">{botsError}</Alert>}
      {book && Date.parse(book.validUntil) < Date.now() && <Alert tone="error">{fa.portfolio.expired}</Alert>}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label={fa.portfolio.bots}
          value={<span className="num">{countText(active.length)}</span>}
          caption={fa.portfolio.botsCaption(countText(bots.length))}
        />
        <StatCard
          label={fa.portfolio.gross}
          value={<span className="num">{book ? shareText(book.gross) : '—'}</span>}
          caption={fa.portfolio.grossCaption}
        />
        <StatCard label={fa.portfolio.btc} value={<Change value={market?.btcChange60d} />} />
        <StatCard
          label={fa.portfolio.stablecoins}
          value={<span className="num">{compactText(market?.stablecoinUsd)}</span>}
          caption={
            market?.stablecoinGrowth30d != null && (
              <>
                <Change value={market.stablecoinGrowth30d} /> {fa.portfolio.stablecoinsCaption}
              </>
            )
          }
        />
      </div>

      <Card className="space-y-4 p-6 sm:p-7">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <Eyebrow>{fa.portfolio.targets}</Eyebrow>
          {book && (
            <span className="text-xs text-ink-faint">
              {fa.portfolio.day} <span className="num">{book.day}</span> · {dateTimeText(book.generatedAt)}
            </span>
          )}
        </div>
        <DataTable
          columns={TARGET_COLUMNS}
          rows={book?.targets ?? []}
          rowKey={(t) => t.symbol}
          isLoading={isLoading}
          emptyTitle={fa.portfolio.emptyTitle}
        />
      </Card>

      <Card className="space-y-4 p-6 sm:p-7">
        <Eyebrow>{fa.portfolio.fundamentals}</Eyebrow>
        <p className="text-sm text-ink-soft">{fa.portfolio.fundamentalsNote}</p>
        {unavailable.length > 0 && <Alert tone="error">{fa.portfolio.unavailable(unavailable.join('، '))}</Alert>}
        <DataTable
          columns={FUNDAMENTAL_COLUMNS}
          rows={book?.fundamentals.coins ?? []}
          rowKey={(c) => c.coin}
          isLoading={isLoading}
          emptyTitle={fa.portfolio.emptyTitle}
        />
        <div className="space-y-2">
          <Eyebrow>{fa.portfolio.sources}</Eyebrow>
          <ul className="space-y-1 text-sm">
            {book?.fundamentals.sources.map((source) => (
              <li key={source.name} dir="ltr" className="text-start">
                <a href={source.url} target="_blank" rel="noreferrer" className="text-ink underline">
                  {source.name}
                </a>{' '}
                <span className="text-ink-soft">
                  {source.gives} · {source.license}
                </span>
              </li>
            ))}
          </ul>
        </div>
      </Card>

      <ConfirmDialog
        isOpen={dialog !== null}
        onClose={() => setDialog(null)}
        onConfirm={apply}
        title={dialog === 'pause' ? fa.portfolio.pauseTitle : fa.portfolio.startTitle}
        body={(dialog === 'pause' ? fa.portfolio.pauseBody : fa.portfolio.startBody)(countText(chosen.length))}
        confirmLabel={dialog === 'pause' ? fa.portfolio.pauseAll : fa.portfolio.startAll}
        tone={dialog === 'pause' ? 'danger' : 'primary'}
      />
    </div>
  )
}

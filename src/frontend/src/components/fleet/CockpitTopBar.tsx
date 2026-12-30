import { fa } from '../../i18n/fa'
import type { FleetOverview } from '../../lib/apiTypes'
import type { FleetStreamState } from '../../lib/fleetStream'
import { countText, shareText, timeText } from '../../lib/tradingFormat'

/**
 * The cockpit's top strip: brand tag, mode/stream/clock meta on the first line, then a telemetry
 * tape of the latest fleet decisions — the reel's ticker row.
 */
export function CockpitTopBar({
  overview,
  live,
  streamState,
  now,
}: {
  overview: FleetOverview
  live: boolean
  streamState: FleetStreamState
  now: number
}) {
  const totals = overview.totals
  // One line per symbol+action: twelve bots claiming the same signal is one ticker item, not twelve.
  const seen = new Set<string>()
  const tape = overview.feed.filter((item) => {
    const key = `${item.symbol}|${item.action}`
    if (seen.has(key)) return false
    seen.add(key)
    return true
  }).slice(0, 12)

  return (
    <header className="ck-panel">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-2.5 pt-1.5 pb-1">
        <div className="flex min-w-0 items-baseline gap-1.5 font-mono text-[11px] tracking-[0.14em] uppercase">
          <span className="ck-gold" aria-hidden="true">
            ●
          </span>
          <span className="ck-mint font-semibold">CRYPTOSIGNAL</span>
          <span className="ck-dim">// FLEET v{countText(totals.bots)}</span>
          <span className="ck-dim hidden text-[9px] tracking-[0.08em] sm:inline">
            {fa.fleet.title} — {fa.fleet.cockpitTag}
          </span>
        </div>

        <div className="flex items-center gap-2.5 font-mono text-[10px] tracking-[0.08em] uppercase">
          <span className="ck-pill ck-tip ck-tip-bare ck-tip-end" data-tip="حالت آزمایشی: هیچ سفارش واقعی به صرافی ارسال نمی‌شود">
            PAPER
          </span>
          <span
            className={`ck-pill ck-tip ck-tip-bare ck-tip-end ${streamState === 'live' ? '' : 'ck-pill-warn'}`}
            data-tip={
              streamState === 'live'
                ? 'جریان زندهٔ SignalR روی /hubs/fleet — هر ۲.۵ ثانیه یک Snapshot کامل'
                : 'SignalR وصل نیست؛ صفحه هر ۳ ثانیه از REST می‌خواند'
            }
          >
            {streamState === 'live' ? 'SIGNALR' : 'POLL'}
          </span>
          <span
            className={`ck-tip ck-tip-bare ck-tip-end flex items-center gap-1 ${live ? 'ck-mint' : 'ck-gold'}`}
            data-tip="LIVE = آخرین Snapshot کمتر از ۱۲ ثانیه پیش رسیده است"
          >
            <span
              className="inline-block size-1.5 rounded-full bg-current"
              style={{ boxShadow: '0 0 8px currentColor' }}
              aria-hidden="true"
            />
            {live ? 'LIVE' : 'STALE'}
          </span>
          <span className="ck-num ck-muted ck-tip ck-tip-bare ck-tip-end" data-tip="زمان تولید آخرین Snapshot (UTC)">
            {timeText(overview.generatedAt)}
          </span>
        </div>
      </div>

      <div
        className="ck-border-soft ck-tip-bare border-t px-2.5"
        data-tip="تازه‌ترین تصمیم‌های ناوگان — از هر نماد/اکشن فقط تازه‌ترین (تکرار ربات‌ها ادغام شده)"
      >
        <div className="ck-tape py-1" aria-label={fa.fleet.tickerLabel}>
          <span>
            <span className="ck-dim">WIN</span>
            <span className="ck-num ck-mint">{shareText(totals.winRate, 1)}</span>
          </span>
          <span>
            <span className="ck-dim">TRADES</span>
            <span className="ck-num ck-ink">{countText(totals.closedTrades)}</span>
          </span>
          <span>
            <span className="ck-dim">OPEN</span>
            <span className="ck-num ck-gold">{countText(totals.openPositions)}</span>
          </span>
          <span>
            <span className="ck-dim">ACTIVE</span>
            <span className="ck-num ck-mint">
              {countText(totals.active)}/{countText(totals.bots)}
            </span>
          </span>

          {tape.map((item, index) => (
            <span key={`${item.at}-${index}`}>
              <span className="ck-dim">›</span>
              <span className="ck-num ck-ink">{item.symbol}</span>
              <span className={item.action === 'Close' ? 'ck-gold' : item.action === 'Open' ? 'ck-mint' : 'ck-dim'}>
                {fa.fleet.actionShort[item.action]}
              </span>
              <span className="ck-num ck-dim">{shareText(item.confidence, 0)}</span>
            </span>
          ))}

          <span className="ck-dim" aria-hidden="true">
            {new Date(now).toISOString().slice(11, 19)}Z
          </span>
        </div>
      </div>
    </header>
  )
}

import { fa } from '../../i18n/fa'
import type { FleetFeedItem } from '../../lib/apiTypes'
import { ratioText, shareText, timeText } from '../../lib/tradingFormat'
import { CkPanel } from './ck'

/**
 * Live decision feed as a dense mono ledger: newest decision first, one line each.
 */
export function FeedPanel({ items, className = '' }: { items: FleetFeedItem[]; className?: string }) {
  // Twelve bots claiming one signal is one decision line, not twelve: keep the newest per symbol+action.
  const seen = new Set<string>()
  const ledger = items.filter((item) => {
    const key = `${item.symbol}|${item.action}`
    if (seen.has(key)) return false
    seen.add(key)
    return true
  })

  return (
    <CkPanel
      title="DECISION LEDGER • LIVE"
      right={
        <span className="ck-dim ck-tip ck-tip-end ck-tip-bare" data-tip="ستون‌ها: ساعت UTC · نماد و اکشن ▲/▼ · ربات · اطمینان · ارزش انتظاری (R)">
          NEWEST FIRST
        </span>
      }
      className={className}
      bodyClassName="px-2.5 py-1.5"
      note={
        <>
          <b>یک ردیف برای هر نماد/اکشن:</b> اگر ۱۲ ربات یک سیگنال را دیده باشند فقط تازه‌ترین دیده می‌شود
          (نشانگر روی هر ردیف، کد دلیل و جزئیات را می‌گوید). ▲ = لانگ، ▼ = شورت؛ <b>R</b> = ارزش انتظاری به
          واحد ریسک.
        </>
      }
    >
      {ledger.length === 0 ? (
        <p className="ck-label py-6 text-center">{fa.fleet.feedEmpty}</p>
      ) : (
        <ol className="divide-y divide-[rgb(14_39_36/0.75)]">
          {ledger.slice(0, 14).map((item, index) => {
            const tone =
              item.action === 'Open' ? 'ck-mint' : item.action === 'Close' ? 'ck-gold' : 'ck-muted'
            return (
              <li
                key={`${item.at}-${item.botId}-${index}`}
                className="ck-tip-bare grid grid-cols-[4.2rem_1fr_auto] items-baseline gap-x-2 py-[4px] font-mono text-[10px] tracking-[0.02em]"
                data-tip={`${item.symbol} · ${item.action} · ${item.direction} · ${item.botName} · اطمینان ${shareText(item.confidence, 3)} · EV ${ratioText(item.expectedValue, 3)}R · دلیل ${item.reasonCode || '—'}`}
              >
                <span className="ck-num ck-dim">{timeText(item.at)}</span>
                <span className="flex min-w-0 items-baseline gap-1.5">
                  <span className="ck-num shrink-0 font-semibold text-[color:var(--ck-ink)]">{item.symbol}</span>
                  <span className={`shrink-0 ${item.direction === 'Long' ? 'ck-mint' : 'ck-coral'}`} aria-hidden="true">
                    {item.direction === 'Long' ? '▲' : '▼'}
                  </span>
                  <span className={`shrink-0 ${tone}`}>{fa.fleet.actionShort[item.action]}</span>
                  <span className="ck-num truncate text-[9px] ck-dim">{item.botName}</span>
                </span>
                <span className="flex shrink-0 items-baseline gap-2">
                  <span className="ck-num ck-muted">{shareText(item.confidence, 1)}</span>
                  <span className={`ck-num w-12 text-end ${item.expectedValue >= 0 ? 'ck-mint' : 'ck-coral'}`}>
                    {ratioText(item.expectedValue, 2)}R
                  </span>
                </span>
              </li>
            )
          })}
        </ol>
      )}
    </CkPanel>
  )
}

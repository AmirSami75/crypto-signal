import { fa } from '../../i18n/fa'
import type { FleetOverview } from '../../lib/apiTypes'
import { countText, shareText, signedMoneyText } from '../../lib/tradingFormat'
import { CkMeter, CkPanel } from './ck'

/**
 * Left KPI card of the cockpit: the bot count as the reel's giant glowing numeral, the execution
 * micro-stats beside it, three meters, and the equity sparkline at the foot.
 */
export function BotStatusPanel({ overview, className = '' }: { overview: FleetOverview; className?: string }) {
  const totals = overview.totals
  const equity = overview.equity.map((point) => point.cumulativePnl)

  const spark = (() => {
    if (equity.length < 2) return null
    const W = 240
    const H = 34
    const min = Math.min(...equity)
    const max = Math.max(...equity)
    const span = max - min || 1
    const line = equity
      .map((v, i) => `${i === 0 ? 'M' : 'L'} ${((i / (equity.length - 1)) * W).toFixed(1)} ${(H - 2 - ((v - min) / span) * (H - 4)).toFixed(1)}`)
      .join(' ')
    return { W, H, line }
  })()

  return (
    <CkPanel
      title="BOT STATUS"
      right={<span className="ck-pill">ACTIVE / LIVE</span>}
      className={className}
      bodyClassName="px-3 pt-2.5 pb-3"
      note={
        <>
          <b>خوانش زنده:</b> اعداد از <span dir="ltr">/api/v1/bot/fleet</span> (هر ۲.۵ ثانیه با SignalR).
          مترها نسبت به کل ناوگان‌اند: <b>WIN RATE</b> برد÷بسته · <b>ACTIVE</b> فعال÷کل · <b>DEPLOYED</b>{' '}
          در پوزیشن÷کل.
        </>
      }
    >
      <div className="flex items-end justify-between gap-3">
        <div>
          <p
            className="ck-kpi ck-kpi-mint ck-tip text-[3.8rem] sm:text-[4.4rem]"
            data-tip="ربات‌های Active؛ ربات‌های Paused/Stopped/Faulted در این عدد نیستند"
          >
            {countText(totals.active)}
          </p>
          <p className="mt-1 font-mono text-[10px] tracking-[0.08em] uppercase">
            <span className="ck-mint ck-tip" data-tip="ربات‌های فعال از کل ربات‌های ساخته‌شده">
              Δ {countText(totals.active)}/{countText(totals.bots)}
            </span>{' '}
            <span className="ck-dim">ACTIVE</span>
          </p>
        </div>

        <div className="text-end">
          <p className="ck-label ck-tip ck-tip-end" data-tip="کل معامله‌های بسته‌شده از ابتدا (همهٔ ربات‌ها)">
            FILLS / CLOSED
          </p>
          <p className="ck-kpi ck-kpi-ink text-[1.8rem]">{countText(totals.closedTrades)}</p>
          <p className="ck-label ck-tip ck-tip-end mt-1" data-tip="نرخ برد: معامله‌های برنده ÷ معامله‌های بسته">
            WIN <span className="ck-num ck-ink">{shareText(totals.winRate, 1)}</span>
          </p>
        </div>
      </div>

      <div className="ck-border-soft mt-2 grid grid-cols-2 gap-x-3 gap-y-1.5 border-t pt-1.5">
        <div>
          <p className="ck-label ck-tip" data-tip="ربات‌هایی که همین حالا پوزیشن باز دارند">
            HOLDING
          </p>
          <p className="ck-num text-[13px] font-semibold" style={{ fontFamily: 'var(--font-mono)' }}>
            <span className={totals.holding > 0 ? 'ck-gold' : 'ck-muted'}>{countText(totals.holding)}</span>
            <span className="ck-dim"> / {countText(totals.bots)}</span>
          </p>
        </div>
        <div>
          <p className="ck-label ck-tip" data-tip="ربات‌های خطادار — نیاز به بررسی دستی">
            FAULTED
          </p>
          <p
            className={`ck-num text-[13px] font-semibold ${totals.faulted > 0 ? 'ck-coral' : 'ck-muted'}`}
            style={{ fontFamily: 'var(--font-mono)' }}
          >
            {countText(totals.faulted)}
          </p>
        </div>
        <div>
          <p className="ck-label ck-tip" data-tip="تعداد پوزیشن‌های باز و حجم ورود آن‌ها به USDT">
            OPEN · NOTIONAL
          </p>
          <p className="ck-num text-[13px] font-semibold" style={{ fontFamily: 'var(--font-mono)' }}>
            <span className="ck-ink">{countText(totals.openPositions)}</span>
            <span className="ck-dim"> · {signedMoneyText(totals.openNotional)}</span>
          </p>
        </div>
        <div>
          <p className="ck-label ck-tip" data-tip="سود/زیان محقق‌شدهٔ امروز (مرز روز UTC)">
            TODAY · REALISED
          </p>
          <p
            className={`ck-num text-[13px] font-semibold ${totals.realizedToday > 0 ? 'ck-mint' : totals.realizedToday < 0 ? 'ck-coral' : 'ck-muted'}`}
            style={{ fontFamily: 'var(--font-mono)' }}
          >
            {signedMoneyText(totals.realizedToday)}
          </p>
        </div>
      </div>

      <div className="mt-2.5 space-y-1.5">
        <CkMeter
          label="WIN RATE"
          value={shareText(totals.winRate, 1)}
          fraction={totals.winRate}
          tone={totals.winRate >= 0.5 ? 'mint' : 'gold'}
          tip="معامله‌های برنده ÷ کل معامله‌های بسته؛ زیر ۵۰٪ کهربایی"
        />
        <CkMeter
          label="ACTIVE"
          value={`${countText(totals.active)}/${countText(totals.bots)}`}
          fraction={totals.bots > 0 ? totals.active / totals.bots : 0}
          tone="mint"
          tip="ربات‌های روشن ÷ کل ربات‌ها"
        />
        <CkMeter
          label="DEPLOYED"
          value={`${countText(totals.holding)}/${countText(totals.bots)}`}
          fraction={totals.bots > 0 ? totals.holding / totals.bots : 0}
          tone="gold"
          tip="ربات‌های در پوزیشن ÷ کل ربات‌ها"
        />
      </div>

      {spark && (
        <span
          className="ck-tip mt-2 block"
          data-tip="منحنی سود تجمعی ۴۵ روز اخیر — نسخهٔ کوچک منحنی وسط"
        >
        <svg viewBox={`0 0 ${spark.W} ${spark.H}`} className="h-auto w-full" role="img" aria-label={fa.fleet.equityTitle}>
          <path
            d={spark.line}
            fill="none"
            stroke="var(--ck-mint)"
            strokeWidth="1.4"
            style={{ filter: 'drop-shadow(0 0 3px rgb(63 243 164 / 0.65))' }}
          />
        </svg>
        </span>
      )}
    </CkPanel>
  )
}

import { fa } from '../../i18n/fa'
import type { FleetOverview } from '../../lib/apiTypes'
import { countText, priceText, ratioText, shareText, signedMoneyText } from '../../lib/tradingFormat'
import { CkPanel } from './ck'

/**
 * Right KPI card of the cockpit: the lifecycle bars of the positions currently held (how far each
 * trade is through its holding window) above the 40-tile bot matrix — the reel's "position grid".
 */
export function PositionGridPanel({ overview, className = '' }: { overview: FleetOverview; className?: string }) {
  const bots = overview.bots
  const held = bots.filter((bot) => bot.position !== null)

  return (
    <CkPanel
      title="POSITION GRID • LIVE"
      right={
        <>
          <span className="ck-dim ck-tip ck-tip-end ck-tip-bare" data-tip="چرخهٔ هر پوزیشن: ورود ← نگهداری ← خروج">
            ENTRY &gt; EXIT
          </span>
          <span className="ck-pill ck-pill-warn">
            <span className="ck-num">{countText(held.length)}</span> OPEN
          </span>
        </>
      }
      className={className}
      bodyClassName="px-2.5 py-2"
      note={
        <>
          <b>نوارها:</b> کندل‌های سپری‌شده از پنجرهٔ نگهداری ربات (<span dir="ltr">barsHeld / maxHolding</span>).{' '}
          <b>ماتریس:</b> هر خانه یک ربات — سبز = سود امروز، قرمز = زیان امروز، کهربایی● = در پوزیشن، نقطه = بدون معاملهٔ امروز.
        </>
      }
    >
      {/* Lifecycle rows */}
      <ul className="space-y-[5px]">
        {held.slice(0, 4).map((bot) => {
          const p = bot.position!
          const progress = bot.maxHoldingPeriods > 0 ? Math.min(1, p.barsHeld / bot.maxHoldingPeriods) : 0
          const long = p.direction === 'Long'
          return (
            <li key={bot.id} className="flex items-center gap-2 font-mono text-[10px] tracking-[0.04em] uppercase">
              <span className="ck-num w-20 shrink-0 truncate text-[11px] font-semibold text-[color:var(--ck-ink)]">
                {p.symbol}
              </span>
              <span className={`w-9 shrink-0 ${long ? 'ck-mint' : 'ck-coral'}`}>{long ? 'LONG' : 'SHORT'}</span>
              <span className="relative h-[6px] min-w-0 flex-1 bg-white/5">
                <span
                  className="absolute inset-y-0 block"
                  style={{
                    width: `${Math.max(6, progress * 100)}%`,
                    insetInlineStart: 0,
                    background: long ? 'var(--ck-mint)' : 'var(--ck-coral)',
                    opacity: 0.75,
                  }}
                />
              </span>
              <span className="ck-num w-10 shrink-0 text-end ck-dim">
                {countText(p.barsHeld)}/{countText(bot.maxHoldingPeriods)}
              </span>
              <span
                className={`ck-num w-16 shrink-0 text-end ${(p.unrealizedPnl ?? 0) >= 0 ? 'ck-mint' : 'ck-coral'}`}
                title={`${fa.fleet.bot.entry} ${priceText(p.entryPrice)} · ${fa.fleet.bot.upnl} ${signedMoneyText(p.unrealizedPnl)}`}
              >
                {signedMoneyText(p.unrealizedPnl)}
              </span>
            </li>
          )
        })}
        {held.length === 0 && <li className="ck-label py-1">{fa.fleet.bot.scanning}</li>}
        {held.length > 4 && (
          <li className="ck-label">
            + <span className="ck-num">{countText(held.length - 4)}</span> MORE OPEN
          </li>
        )}
      </ul>

      {/* Bot matrix */}
      <div className="ck-border-soft mt-2 flex items-center justify-between border-t pt-2">
        <p className="ck-label ck-tip" data-tip="هر خانه یک ربات؛ رنگ = سود/زیان امروز (USDT)، کهربایی = در پوزیشن">
          BOT MATRIX · 40 NODES
        </p>
        <p className="ck-label ck-tip ck-tip-end" data-tip="ربات‌های با سود امروز مثبت / منفی">
          <span className="ck-num ck-mint">{countText(bots.filter((b) => b.realizedToday > 0).length)}</span> UP ·{' '}
          <span className="ck-num ck-coral">{countText(bots.filter((b) => b.realizedToday < 0).length)}</span> DOWN
        </p>
      </div>

      <div className="mt-1.5 grid grid-cols-10 gap-[3px]">
        {bots.map((bot) => {
          const pnl = bot.realizedToday
          const shade = Math.min(1, Math.abs(pnl) / 3)
          const rgb = pnl > 0 ? '63,243,164' : pnl < 0 ? '255,82,96' : bot.position ? '245,200,74' : '95,119,112'
          const text = pnl !== 0 ? `${pnl > 0 ? '+' : ''}${pnl.toFixed(1)}` : bot.position ? '●' : '·'
          return (
            <span
              key={bot.id}
              className="ck-num flex h-[1.45rem] items-center justify-center overflow-hidden text-[9px] leading-none"
              style={{
                background: `rgba(${rgb},${0.05 + shade * 0.22})`,
                border: `1px solid rgba(${rgb},${0.28 + shade * 0.35})`,
                color: pnl > 0 ? 'var(--ck-mint)' : pnl < 0 ? 'var(--ck-coral)' : 'var(--ck-muted)',
              }}
              title={`${bot.name} · ${fa.trading.botStatus[bot.status]} · ${fa.fleet.bot.today} ${signedMoneyText(bot.realizedToday)} · ${fa.fleet.bot.floor} ${ratioText(bot.minimumConfidence, 2)} · win ${shareText(bot.closedTrades ? bot.wins / bot.closedTrades : 0, 0)}`}
            >
              {text}
            </span>
          )
        })}
      </div>
    </CkPanel>
  )
}

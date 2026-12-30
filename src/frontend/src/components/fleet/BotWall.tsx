import { fa } from '../../i18n/fa'
import type { FleetBot } from '../../lib/apiTypes'
import { countText, ratioText, shareText, signedMoneyText } from '../../lib/tradingFormat'
import { CkPanel } from './ck'

function agoText(seconds: number | null): string {
  if (seconds == null) return '—'
  if (seconds < 60) return `${seconds}s`
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m`
  return `${Math.floor(seconds / 3600)}h`
}

/**
 * The 40-bot wall as a dense tile grid: one tile per bot — state dot, floor/ATR, open position or
 * scanning, today's P&L, tick age and last decision. The matrix above shows state at a glance; this
 * is the ledger you read when a tile looks off.
 */
export function BotWall({ bots, now, className = '' }: { bots: FleetBot[]; now: number; className?: string }) {
  return (
    <CkPanel
      title="NODE LEDGER • 40 BOTS"
      right={
        <>
          <span className="ck-dim ck-tip ck-tip-end ck-tip-bare" data-tip="وضعیت زندهٔ هر ربات از آخرین تیک">
            LIVE STATE
          </span>
          <span className="ck-num ck-mint">{countText(bots.length)}</span>
        </>
      }
      className={className}
      bodyClassName="grid grid-cols-1 gap-[5px] p-1.5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5"
      note={
        <>
          <b>نقطه:</b> سبز = فعال و تازه‌تیک · کهربایی = فعال ولی دیرکرده · قرمز = خطادار یا مسدود با توقف اضطراری ·
          خاکستری = متوقف/پیش‌نویس. <b>کادر کهربایی:</b> ربات در پوزیشن است. <b>FLR</b> حداقل اطمینان،{' '}
          <b>TP/SL</b> ضریب ATR، <b>T/W</b> تعداد بسته/برد، <b>AGO</b> فاصله از آخرین تیک.
        </>
      }
    >
      {bots.length === 0 && <p className="ck-label p-4">{fa.fleet.noBotsBody}</p>}
      {bots.map((bot) => {
        const age = bot.lastTickAt ? Math.max(0, Math.round((now - Date.parse(bot.lastTickAt)) / 1000)) : null
        const fresh = age != null && age <= Math.max(45, bot.cadenceSeconds * 2 + 15)
        const position = bot.position

        const dot = bot.blockedByKillSwitch
          ? 'var(--ck-coral)'
          : bot.status === 'Active'
            ? fresh
              ? 'var(--ck-mint)'
              : 'var(--ck-gold)'
            : bot.status === 'Faulted'
              ? 'var(--ck-coral)'
              : 'var(--ck-dim)'

        const last = bot.lastDecision

        return (
          <article
            key={bot.id}
            className="border px-2 py-1.5"
            style={{
              borderColor: position ? 'rgb(245 200 74 / 0.42)' : 'var(--ck-line)',
              background: 'rgb(6 18 18 / 0.62)',
            }}
            title={`${bot.name} · ${fa.trading.botStatus[bot.status]}${bot.statusReason ? ` — ${bot.statusReason}` : ''}`}
          >
            <div className="flex items-center justify-between gap-1.5">
              <span className="flex min-w-0 items-center gap-1.5">
                <span
                  className="inline-block size-1.5 shrink-0 rounded-full"
                  style={{ background: dot, boxShadow: `0 0 8px ${dot}` }}
                  aria-hidden="true"
                />
                <span className="ck-num truncate font-mono text-[10px] font-semibold text-[color:var(--ck-ink)]">
                  {bot.name}
                </span>
              </span>
              <span className="ck-num ck-dim shrink-0 font-mono text-[9px]">{bot.interval}</span>
            </div>

            <div className="ck-dim mt-1 flex items-center justify-between font-mono text-[9px] uppercase">
              <span>
                FLR <span className="ck-num ck-muted">{ratioText(bot.minimumConfidence, 2)}</span>
              </span>
              <span>
                TP/SL{' '}
                <span className="ck-num ck-muted">
                  {ratioText(bot.takeProfitAtrMultiple ?? 0, 1)}/{ratioText(bot.stopLossAtrMultiple ?? 0, 1)}
                </span>
              </span>
            </div>

            {position ? (
              <div
                className="mt-1 flex items-center justify-between gap-1 border px-1.5 py-[3px] font-mono text-[10px]"
                style={{ borderColor: 'rgb(245 200 74 / 0.32)', background: 'rgb(245 200 74 / 0.06)' }}
              >
                <span className="ck-num font-semibold text-[color:var(--ck-ink)]">{position.symbol}</span>
                <span className={position.direction === 'Long' ? 'ck-mint' : 'ck-coral'}>
                  {position.direction === 'Long' ? 'LONG' : 'SHORT'}
                </span>
                <span className={`ck-num ${(position.unrealizedPnl ?? 0) >= 0 ? 'ck-mint' : 'ck-coral'}`}>
                  {signedMoneyText(position.unrealizedPnl)}
                </span>
              </div>
            ) : (
              <div
                className="ck-dim mt-1 border border-dashed px-1.5 py-[3px] font-mono text-[9px] uppercase"
                style={{ borderColor: 'var(--ck-line-soft)' }}
              >
                {bot.blockedByKillSwitch ? fa.fleet.bot.blocked : fa.fleet.bot.scanning}
              </div>
            )}

            <div className="ck-dim mt-1 flex items-center justify-between font-mono text-[9px] uppercase">
              <span>
                TODAY{' '}
                <span
                  className={`ck-num ${bot.realizedToday > 0 ? 'ck-mint' : bot.realizedToday < 0 ? 'ck-coral' : 'ck-muted'}`}
                >
                  {signedMoneyText(bot.realizedToday)}
                </span>
              </span>
              <span
                className="ck-num ck-tip ck-tip-end ck-tip-bare"
                data-tip={`${countText(bot.closedTrades)} معاملهٔ بسته · ${countText(bot.wins)} برد · نرخ برد ${shareText(bot.closedTrades ? bot.wins / bot.closedTrades : 0, 1)}`}
              >
                {countText(bot.closedTrades)}T · {countText(bot.wins)}W
              </span>
            </div>

            <div className="ck-dim mt-0.5 flex items-center justify-between font-mono text-[9px] uppercase">
              <span className="ck-num ck-tip ck-tip-bare" data-tip="فاصله از آخرین تیک موفق ربات">
                {age == null ? fa.fleet.bot.never : `${agoText(age)} AGO`}
              </span>
              {last ? (
                <span>
                  <span className={last.action === 'Open' ? 'ck-mint' : last.action === 'Close' ? 'ck-gold' : 'ck-muted'}>
                    {fa.fleet.actionShort[last.action]}
                  </span>{' '}
                  <span className="ck-num">{shareText(last.confidence, 0)}</span>
                </span>
              ) : (
                <span>—</span>
              )}
            </div>
          </article>
        )
      })}
    </CkPanel>
  )
}

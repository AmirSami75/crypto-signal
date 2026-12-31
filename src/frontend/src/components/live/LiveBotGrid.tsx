import { useCallback, useState } from 'react'
import { fa } from '../../i18n/fa'
import type { PortfolioLiveBot } from '../../lib/apiTypes'
import { priceText, signedMoneyText, signedPercentText } from '../../lib/tradingFormat'
import { BotChartModal } from './BotChartModal'

/** A move of this share of the position gives a tile its strongest colour. */
const FULL_COLOR_AT = 0.1

/** One tile per bot, always in the same place, so a glance shows which part of the wall changed. */
export function LiveBotGrid({ bots }: { bots: PortfolioLiveBot[] }) {
  const [charted, setCharted] = useState<PortfolioLiveBot | null>(null)
  const close = useCallback(() => setCharted(null), [])

  return (
    <>
      <ul className="grid grid-cols-2 gap-1 p-1.5 sm:grid-cols-4 md:grid-cols-5 xl:grid-cols-8 2xl:grid-cols-10">
        {bots.map((bot) => {
          const share = bot.pnl != null && bot.notional ? bot.pnl / bot.notional : 0
          const strength = 0.08 + Math.min(1, Math.abs(share) / FULL_COLOR_AT) * 0.4
          const stopped = bot.status !== 'Active'
          const direction = bot.direction ? fa.live.side[bot.direction] : null

          return (
            <li key={bot.id}>
              <button
                type="button"
                aria-haspopup="dialog"
                onClick={() => setCharted(bot)}
                title={
                  bot.symbol
                    ? `${bot.name} · ${fa.live.entry} ${priceText(bot.entryPrice)} · ${fa.live.price} ${priceText(bot.price)}`
                    : bot.name
                }
                className="block h-full w-full cursor-pointer border px-2 py-1.5 hover:brightness-125 focus-visible:outline-2"
                style={{
                  borderColor: stopped ? 'var(--ck-gold)' : 'var(--ck-line)',
                  background:
                    bot.pnl == null ? 'transparent' : `rgb(${bot.pnl >= 0 ? '46 220 125' : '255 82 96'} / ${strength.toFixed(2)})`,
                }}
              >
                <span className="flex items-baseline justify-between gap-1 text-[11px]">
                  <span className="ck-num truncate text-[13px] font-semibold">
                    {bot.symbol?.replace(/USDT$/, '') ?? '—'}
                  </span>
                  <span className="ck-muted shrink-0">
                    {stopped ? fa.trading.botStatus[bot.status] : (direction ?? fa.live.waiting)}
                  </span>
                </span>
                <span className="mt-0.5 flex items-baseline justify-between gap-1 text-[12px]">
                  <span className="ck-num font-semibold">{signedMoneyText(bot.pnl)}</span>
                  <span className="ck-num ck-muted">{bot.pnl == null ? '' : signedPercentText(share * 100, 1)}</span>
                </span>
              </button>
            </li>
          )
        })}
      </ul>
      {charted && <BotChartModal bot={charted} onClose={close} />}
    </>
  )
}

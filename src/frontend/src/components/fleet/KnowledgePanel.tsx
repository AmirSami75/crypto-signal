import { fa } from '../../i18n/fa'
import type { FleetKnowledgeRow } from '../../lib/apiTypes'
import { countText, ratioText, shareText, signedMoneyText } from '../../lib/tradingFormat'
import { CkPanel } from './ck'

/**
 * Shared-memory panel: the markets the fleet is most opinionated about (bars growing out of the 1.0
 * neutral line) beside a dense mono table of the board's top rows.
 */
export function KnowledgePanel({ rows, className = '' }: { rows: FleetKnowledgeRow[]; className?: string }) {
  const top = [...rows]
    .sort((a, b) => Math.abs(b.multiplier - 1) - Math.abs(a.multiplier - 1) || b.closedTrades - a.closedTrades)
    .slice(0, 9)

  const spread = Math.max(0.1, ...top.map((r) => Math.abs(r.multiplier - 1)))
  // Same markets as the bars, same order — one list, read twice (shape + numbers).
  const table = top

  return (
    <CkPanel
      title="SHARED KNOWLEDGE • CONVICTION"
      right={
        <>
          <span className="ck-dim">K-FACTOR</span>
          <span className="ck-num ck-teal">{countText(rows.length)} MKTS</span>
        </>
      }
      className={className}
      bodyClassName="grid gap-x-4 gap-y-2 px-2.5 py-2 lg:grid-cols-[0.9fr_1.1fr]"
      note={
        <>
          <b>ضریب K</b> = نرخ برد هموارشده (بیز، پیشین ۰.۵/۲) × جریمهٔ شلوغی (هر ربات هم‌زمان تا ±۱۲٪، کف
          ۰.۵) × ۰.۸۵ اگر ۳۰ دقیقهٔ اخیر ضرر داده باشد؛ محدود به بازهٔ ۰.۴ تا ۱.۵. K فقط ترتیب پیشنهادهای
          اسکنر را عوض می‌کند — وتو نمی‌کند؛ ریسک همچنان با موتور ریسک است. هر دو ستون همین ۹ بازار
          «بیشترین انحراف از ۱» را نشان می‌دهند.
        </>
      }
    >
      {/* bars */}
      <ul className="space-y-[5px]" aria-label={fa.fleet.knowledgeChartTitle}>
        {top.length === 0 && <li className="ck-label py-4 text-center">{fa.fleet.knowledgeChartEmpty}</li>}
        {top.map((row) => {
          const deviation = row.multiplier - 1
          const width = Math.min(50, (Math.abs(deviation) / spread) * 50)
          const up = deviation >= 0
          const start = up ? 50 : 50 - width
          return (
            <li key={row.symbol} className="flex items-center gap-2 font-mono text-[10px] tracking-[0.04em] uppercase">
              <span className="ck-num w-[5.4rem] shrink-0 truncate text-[color:var(--ck-muted)]">{row.symbol}</span>
              <span
                className="relative h-[6px] min-w-0 flex-1 bg-white/5"
                title={`${row.symbol} · ${fa.fleet.knowledgeColumns.winRate} ${shareText(row.winRate, 1)} · ${countText(row.wins)}/${countText(row.closedTrades)} · ${fa.fleet.knowledgeColumns.net} ${signedMoneyText(row.netPnl)} · ${fa.fleet.knowledgeColumns.open} ${countText(row.openNow)} · ${fa.fleet.knowledgeColumns.mult} ${ratioText(row.multiplier, 3)}`}
              >
                <span aria-hidden="true" className="absolute inset-y-0 w-px bg-white/15" style={{ insetInlineStart: '50%' }} />
                <span
                  aria-hidden="true"
                  className="absolute inset-y-0"
                  style={{
                    insetInlineStart: `${start}%`,
                    width: `${width}%`,
                    background: up ? 'var(--ck-mint)' : 'var(--ck-coral)',
                    boxShadow: `0 0 8px ${up ? 'rgb(63 243 164 / 0.5)' : 'rgb(255 82 96 / 0.5)'}`,
                    opacity: 0.85,
                  }}
                />
              </span>
              <span className={`ck-num w-8 shrink-0 text-end ${up ? 'ck-mint' : 'ck-coral'}`}>
                {ratioText(row.multiplier, 2)}
              </span>
            </li>
          )
        })}
      </ul>

      {/* table */}
      <div className="min-w-0">
        <div className="grid grid-cols-[1fr_2.2rem_3rem_4rem_2.4rem] gap-x-2 border-b ck-border-soft pb-1 font-mono text-[9px] tracking-[0.1em] uppercase ck-dim">
          <span>{fa.fleet.knowledgeColumns.symbol}</span>
          <span className="ck-tip ck-tip-end text-end" data-tip="تعداد معاملهٔ بستهٔ ناوگان روی این نماد">
            N
          </span>
          <span className="ck-tip ck-tip-end text-end" data-tip="نرخ برد روی معامله‌های بستهٔ این نماد">
            WIN
          </span>
          <span className="ck-tip ck-tip-end text-end" data-tip="سود/زیان خالص محقق‌شده روی این نماد (USDT)">
            NET
          </span>
          <span className="ck-tip ck-tip-end text-end" data-tip="ضریب اقتدار K (۰.۴ تا ۱.۵)">
            K
          </span>
        </div>
        <div className="divide-y divide-[rgb(14_39_36/0.75)]">
          {table.map((row) => (
            <div
              key={row.symbol}
              className="ck-tip-bare grid grid-cols-[1fr_2.2rem_3rem_4rem_2.4rem] items-center gap-x-2 py-[3px] font-mono text-[10px] tracking-[0.02em]"
              data-tip={`${row.symbol} · ${countText(row.wins)} برد از ${countText(row.closedTrades)} معامله (${shareText(row.winRate, 1)}) · خالص ${signedMoneyText(row.netPnl)} · باز ${countText(row.openNow)} · K ${ratioText(row.multiplier, 3)}`}
            >
              <span className="ck-num truncate font-semibold text-[color:var(--ck-ink)]" title={row.symbol}>
                {row.symbol}
              </span>
              <span className="ck-num text-end ck-muted">{countText(row.closedTrades)}</span>
              <span className="ck-num text-end ck-muted">{shareText(row.winRate, 0)}</span>
              <span className={`ck-num text-end ${row.netPnl >= 0 ? 'ck-mint' : 'ck-coral'}`}>
                {signedMoneyText(row.netPnl)}
              </span>
              <span className={`ck-num text-end ${row.multiplier >= 1 ? 'ck-teal' : 'ck-coral'}`}>
                {ratioText(row.multiplier, 2)}
              </span>
            </div>
          ))}
          {table.length === 0 && <p className="ck-label py-4 text-center">{fa.fleet.knowledgeEmptyBody}</p>}
        </div>
      </div>
    </CkPanel>
  )
}

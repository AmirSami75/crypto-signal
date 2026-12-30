import { useCallback, useEffect, useMemo, useState } from 'react'
import { BotStatusPanel } from '../components/fleet/BotStatusPanel'
import { BotWall } from '../components/fleet/BotWall'
import { CockpitTopBar } from '../components/fleet/CockpitTopBar'
import { DecisionFlowStrip } from '../components/fleet/DecisionFlowStrip'
import { EquityPanel } from '../components/fleet/EquityPanel'
import { FeedPanel } from '../components/fleet/FeedPanel'
import { FleetCore } from '../components/fleet/FleetCore'
import { KnowledgePanel } from '../components/fleet/KnowledgePanel'
import { PositionGridPanel } from '../components/fleet/PositionGridPanel'
import { Alert } from '../components/ui/Alert'
import { fa } from '../i18n/fa'
import { api } from '../lib/api'
import type { FleetOverview } from '../lib/apiTypes'
import { openFleetStream, type FleetStreamState } from '../lib/fleetStream'
import { countText, timeText } from '../lib/tradingFormat'
import { useInterval } from '../lib/useInterval'
import { useResource } from '../lib/useResource'

/**
 * چشم خدا — the fleet cockpit.
 *
 * The whole page is one instrument: a top ticker strip, a three-panel KPI row (bot status / equity
 * curve / position grid), the FLEET CORE particle sculpture, a daily-flow histogram, the shared
 * knowledge board, the live decision ledger and the 40-node bot wall — dressed in the terminal
 * grammar of the reference reel (teal-black field, hairline panels, mono uppercase micro-labels,
 * huge blooming numerals, data sculpture as the centrepiece).
 *
 * Data: `GET /api/v1/bot/fleet` for the first paint and as polling fallback; `/hubs/fleet` (SignalR)
 * pushes the same `FleetOverview` every 2.5 s while connected. The newer `generatedAt` wins.
 */

const POLL_MS = 3_000
/** A read older than this is no longer "live" — several missed pushes. */
const LIVE_WINDOW_MS = 12_000

export function FleetPage() {
  const fetcher = useCallback((signal: AbortSignal) => api.bots.fleet(signal), [])
  const fleet = useResource<FleetOverview>(fetcher)

  const [pushed, setPushed] = useState<FleetOverview | null>(null)
  const [streamState, setStreamState] = useState<FleetStreamState>('connecting')

  useEffect(() => {
    return openFleetStream({
      onSnapshot: (snapshot) => setPushed(snapshot),
      onState: (state) => setStreamState(state),
    })
  }, [])

  const data = useMemo(() => {
    const polled = fleet.data
    if (!pushed) return polled
    if (!polled) return pushed
    return Date.parse(polled.generatedAt) > Date.parse(pushed.generatedAt) ? polled : pushed
  }, [pushed, fleet.data])

  const [now, setNow] = useState(() => Date.now())
  useInterval(() => setNow(Date.now()), 1_000)

  const refetch = fleet.refetch
  useInterval(() => {
    if (streamState !== 'live') refetch()
  }, POLL_MS)

  useEffect(() => {
    const onVisible = () => {
      if (document.visibilityState === 'visible') refetch()
    }
    document.addEventListener('visibilitychange', onVisible)
    return () => document.removeEventListener('visibilitychange', onVisible)
  }, [refetch])

  const readAge = data ? Math.max(0, now - Date.parse(data.generatedAt)) : null
  const live = readAge != null && readAge < LIVE_WINDOW_MS

  return (
    <div dir="ltr" className="cockpit -mx-4 -my-6 px-2 py-2 sm:-mx-6 sm:px-3 lg:-mx-8 lg:-my-8 lg:px-4 lg:py-3">
      <div className="mx-auto w-full max-w-[96rem]">
        <h1 className="sr-only">{fa.fleet.title}</h1>

        {fleet.error && !data && (
          <Alert tone="error" className="mb-1.5">
            {fa.fleet.unreachable}
          </Alert>
        )}
        {fleet.error && data && (
          <Alert tone="warn" className="mb-1.5">
            {fa.fleet.unreachable}
          </Alert>
        )}

        {!data ? (
          <CockpitSkeleton />
        ) : (
          <div className="space-y-1.5">
            <CockpitTopBar overview={data} live={live} streamState={streamState} now={now} />

            <div className="grid gap-1.5 xl:grid-cols-[0.82fr_1.34fr_1.06fr]">
              <BotStatusPanel overview={data} />
              <EquityPanel overview={data} />
              <PositionGridPanel overview={data} />
            </div>

            <FleetCore overview={data} />

            <DecisionFlowStrip overview={data} />

            <div className="grid gap-1.5 xl:grid-cols-2">
              <KnowledgePanel rows={data.knowledge} />
              <FeedPanel items={data.feed} />
            </div>

            <BotWall bots={data.bots} now={now} />

            <footer className="ck-panel ck-dim flex flex-wrap items-center justify-between gap-x-4 gap-y-0.5 px-2.5 py-1 font-mono text-[9px] tracking-[0.1em] uppercase">
              <span>
                CRYPTOSIGNAL // GOD&apos;S-EYE WALL · {countText(data.totals.bots)} NODES ·{' '}
                {countText(data.totals.closedTrades)} CLOSED · {countText(data.manifold.length)} DECISIONS ON THE MANIFOLD
              </span>
              <span className="ck-num">
                READ {timeText(data.generatedAt)} · {countText(readAge == null ? 0 : Math.round(readAge / 1000))}s AGO ·{' '}
                {streamState === 'live' ? 'STREAM SIGNALR' : 'STREAM POLL'}
              </span>
            </footer>
          </div>
        )}
      </div>
    </div>
  )
}

function CockpitSkeleton() {
  return (
    <div className="space-y-1.5" aria-busy="true">
      <div className="ck-panel h-12 animate-pulse" />
      <div className="grid gap-1.5 xl:grid-cols-[0.82fr_1.34fr_1.06fr]">
        <div className="ck-panel h-72 animate-pulse" />
        <div className="ck-panel h-72 animate-pulse" />
        <div className="ck-panel h-72 animate-pulse" />
      </div>
      <div className="ck-panel h-[24rem] animate-pulse" />
      <div className="ck-panel h-32 animate-pulse" />
    </div>
  )
}

import { useCallback } from 'react'
import { Link } from 'react-router'
import { fa } from '../../i18n/fa'
import { api } from '../../lib/api'
import { useInterval } from '../../lib/useInterval'
import { useResource } from '../../lib/useResource'
import { botMonitorPath } from '../../routes'
import { PositionChart } from '../trading/PositionChart'
import { Alert } from '../ui/Alert'
import { Modal } from '../ui/Modal'

/** The position can close or be replaced while the chart is open. */
const POLL_MS = 10_000

/** One bot's live chart over the wall. `onClose` must keep its identity: the dialog takes focus when it changes. */
export function BotChartModal({ bot, onClose }: { bot: { id: string; name: string }; onClose: () => void }) {
  const { data, error, isLoading, isRefreshing, refetch } = useResource(
    useCallback((signal: AbortSignal) => api.bots.byId(bot.id, signal), [bot.id]),
  )
  useInterval(() => {
    if (!isLoading && !isRefreshing && document.visibilityState === 'visible') refetch()
  }, POLL_MS)

  return (
    <Modal
      isOpen
      onClose={onClose}
      title={`${fa.positionChart.title}: ${bot.name}`}
      size="xl"
      footer={
        <Link to={botMonitorPath(bot.id)} className="text-sm text-accent-ink underline">
          {fa.positionChart.toMonitor}
        </Link>
      }
    >
      {error && <Alert tone="error">{error}</Alert>}
      {data ? <PositionChart bot={data} /> : isLoading && <div className="h-96 animate-pulse" aria-busy="true" />}
    </Modal>
  )
}

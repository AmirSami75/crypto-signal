/**
 * What a viewer adds to the charts, kept in this browser: which indicators are on, and the lines drawn
 * on each market. Validated on the way in, because `localStorage` is user-editable and outlives deploys.
 */

export type Drawing = { name: string; points: { timestamp: number; value: number }[] }

const INDICATORS_KEY = 'crypto-signal.chart.indicators'
const drawingsKey = (symbol: string) => `crypto-signal.chart.drawings.${symbol}`

function read(key: string): unknown {
  try {
    return JSON.parse(window.localStorage.getItem(key) ?? 'null')
  } catch {
    return null
  }
}

function write(key: string, value: unknown[]): void {
  try {
    if (value.length > 0 || key === INDICATORS_KEY) window.localStorage.setItem(key, JSON.stringify(value))
    else window.localStorage.removeItem(key)
  } catch {
    // Storage is blocked or full: the chart still works, it just forgets on reload.
  }
}

export function parseDrawings(raw: unknown, tools: readonly string[]): Drawing[] {
  if (!Array.isArray(raw)) return []
  return raw.filter(
    (item): item is Drawing =>
      tools.includes(item?.name) &&
      Array.isArray(item.points) &&
      item.points.length > 0 &&
      item.points.every((p: Partial<Drawing['points'][number]> | null) => Number.isFinite(p?.timestamp) && Number.isFinite(p?.value)),
  )
}

export const readDrawings = (symbol: string, tools: readonly string[]) => parseDrawings(read(drawingsKey(symbol)), tools)
export const writeDrawings = (symbol: string, drawings: Drawing[]) => write(drawingsKey(symbol), drawings)

/** The stored choice, less any indicator this version no longer has; `fallback` until a choice is made. */
export function readIndicators(known: readonly string[], fallback: string[]): string[] {
  const raw = read(INDICATORS_KEY)
  return Array.isArray(raw) ? known.filter((name) => raw.includes(name)) : fallback
}
export const writeIndicators = (names: string[]) => write(INDICATORS_KEY, names)

import { registerOverlay, type AxisCreateRangeCallback, type OverlayFigure } from 'klinecharts'
import { priceText } from '../../lib/tradingFormat'

const BADGE = 17
/** A level this many times the candles' own range away is pinned to the edge, or it would flatten them. */
const MAX_STRETCH = 2

export type PlotLevel = { name: string; value: number; color: string }
/** Resolved colours: a canvas knows nothing of CSS variables. */
export type PlotLines = {
  levels: PlotLevel[]
  /** The first level is where the position was opened; whether it is in profit now colours the band. */
  band?: string
  ground: string
}

/** Holds as many levels as fit without squeezing the candles; the caller lists the important ones first. */
export function fitRange(low: number, high: number, levels: number[]): [number, number] {
  const span = high - low || high * 0.001
  let [min, max] = [low, high]
  for (const level of levels) {
    const [a, b] = [Math.min(min, level), Math.max(max, level)]
    if (b - a <= span * MAX_STRETCH) [min, max] = [a, b]
  }
  return [min, max]
}

export const rangeWith =
  (lines: () => PlotLines): AxisCreateRangeCallback =>
  ({ defaultRange }) => {
    const [from, to] = fitRange(defaultRange.from, defaultRange.to, lines().levels.map((l) => l.value))
    const range = to - from
    return {
      ...defaultRange,
      ...{ from, to, range, realFrom: from, realTo: to, realRange: range, displayFrom: from, displayTo: to, displayRange: range },
    }
  }

/** Moves labels apart so that none covers another, keeping their order and staying inside the plot. */
function spread(wanted: number[], top: number, bottom: number): number[] {
  const order = wanted.map((_, i) => i).sort((a, b) => wanted[a] - wanted[b])
  const y = wanted.map((at) => Math.min(bottom, Math.max(top, at)))
  order.forEach((i, n) => {
    y[i] = Math.max(y[i], n === 0 ? top : y[order[n - 1]] + BADGE)
  })
  for (let n = order.length - 1; n >= 0; n--) {
    y[order[n]] = Math.min(y[order[n]], n === order.length - 1 ? bottom : y[order[n + 1]] - BADGE)
  }
  return y
}

const label = { size: 11, weight: 600, paddingLeft: 4, paddingRight: 4, paddingTop: 2, paddingBottom: 2, borderRadius: 0 }

/**
 * The position on the chart: a line and a price badge for each level, the band between the entry and the
 * price now, and a dot where it was opened. One overlay rather than one per level, so that the badges
 * can make way for each other. The last level is always the price now.
 */
registerOverlay<() => PlotLines>({
  name: 'positionLevels',
  totalStep: 2,
  lock: true,
  createPointFigures: ({ overlay, coordinates, bounding }) => {
    const { levels, band, ground } = overlay.extendData()
    const badges = spread(coordinates.map((c) => c.y), BADGE / 2, bounding.height - BADGE / 2)
    const inside = (y: number) => Math.min(bounding.height, Math.max(0, y))
    const figures: OverlayFigure[] = []

    if (band) {
      const [entry, now] = [inside(coordinates[0].y), inside(coordinates[coordinates.length - 1].y)]
      const x = Math.max(0, coordinates[0].x)
      figures.push({
        type: 'rect',
        attrs: { x, y: Math.min(entry, now), width: Math.max(0, bounding.width - x), height: Math.abs(entry - now) },
        styles: { style: 'fill', color: `${band}1a` },
        ignoreEvent: true,
      })
    }
    levels.forEach(({ name, color }, i) => {
      const { y } = coordinates[i]
      if (y >= 0 && y <= bounding.height) {
        figures.push({
          type: 'line',
          attrs: { coordinates: [{ x: 0, y }, { x: bounding.width, y }] },
          styles: { style: 'dashed', dashedValue: name ? [6, 4] : [2, 3], color },
          ignoreEvent: true,
        })
      }
      if (name) {
        figures.push({
          type: 'text',
          // At the price's end: the other one holds the candle's figures and the indicators' names.
          attrs: { x: bounding.width - 2, y: badges[i], text: name, align: 'right', baseline: 'middle' },
          styles: { ...label, size: 12, color, backgroundColor: `${ground}cc` },
          ignoreEvent: true,
        })
      }
    })
    if (overlay.points[0].timestamp != null) {
      figures.push({
        type: 'circle',
        attrs: { ...coordinates[0], r: 5 },
        styles: { style: 'stroke_fill', color: levels[0].color, borderColor: ground, borderSize: 2 },
        ignoreEvent: true,
      })
    }
    return figures
  },
  createYAxisFigures: ({ overlay, coordinates, bounding }) => {
    const { levels, ground } = overlay.extendData()
    const badges = spread(coordinates.map((c) => c.y), BADGE / 2, bounding.height - BADGE / 2)
    return levels.map(({ value, color }, i) => {
      const { y } = coordinates[i]
      const edge = y < 0 ? '▲ ' : y > bounding.height ? '▼ ' : ''
      return {
        type: 'text',
        attrs: { x: 0, y: badges[i], width: bounding.width, text: edge + priceText(value), baseline: 'middle' },
        styles: { ...label, color: ground, backgroundColor: color },
        ignoreEvent: true,
      }
    })
  },
})

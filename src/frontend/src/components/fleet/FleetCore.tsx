import { useEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent } from 'react'
import { fa } from '../../i18n/fa'
import type { FleetManifoldPoint, FleetOverview } from '../../lib/apiTypes'
import { countText, moneyText, ratioText, shareText, signedMoneyText } from '../../lib/tradingFormat'
import { CkPanel } from './ck'

/**
 * FLEET CORE — the cockpit's data sculpture.
 *
 * Every recent decision becomes a luminous node on a rotating sphere inside a wireframe cage:
 * buys/longs mint, shorts coral, exits gold. Shell radius follows confidence, so the confident
 * decisions ride the outside. Three orbit rings and three filaments with travelling sparks keep the
 * object alive; the whole thing is one 2D canvas with additive blending (no WebGL dependency), drawn
 * from the SignalR snapshot stream.
 *
 * Motion stops under `prefers-reduced-motion` (the sphere is still drawn, just from a fixed angle)
 * and rAF pauses naturally while the tab is hidden.
 */

type Node = {
  vx: number
  vy: number
  vz: number
  rgb: [number, number, number]
  size: number
  bright: boolean
}

const MINT: [number, number, number] = [63, 243, 164]
const CORAL: [number, number, number] = [255, 82, 96]
const GOLD: [number, number, number] = [245, 200, 74]
const TEAL: [number, number, number] = [59, 223, 208]

function fibonacciDirections(count: number): [number, number, number][] {
  const golden = Math.PI * (3 - Math.sqrt(5))
  const out: [number, number, number][] = []
  for (let i = 0; i < count; i++) {
    const y = count === 1 ? 0 : 1 - (i / (count - 1)) * 2
    const radius = Math.sqrt(Math.max(0, 1 - y * y))
    const theta = golden * i
    out.push([Math.cos(theta) * radius, y, Math.sin(theta) * radius])
  }
  return out
}

function buildNodes(points: FleetManifoldPoint[]): Node[] {
  if (points.length === 0) return []
  const dirs = fibonacciDirections(points.length)

  return points.map((point, i) => {
    // Confidence lifts a node off the surface: the shell's outer edge is where the fleet is sure.
    const shell = 0.66 + 0.42 * Math.max(0, Math.min(1, point.confidence))
    const rgb = point.action === 'Close' ? GOLD : point.direction === 'Long' ? MINT : CORAL
    const size = point.action === 'Close' ? 2.1 : 1.5
    return {
      vx: dirs[i][0] * shell,
      vy: dirs[i][1] * shell,
      vz: dirs[i][2] * shell,
      rgb,
      size,
      bright: i % 9 === 0,
    }
  })
}

type Size = { w: number; h: number }

function paint(canvas: HTMLCanvasElement, size: Size, nodes: Node[], t: number, screens: Float32Array, hovered: number) {
  if (size.w < 10 || size.h < 10) return

  const dpr = Math.min(2, window.devicePixelRatio || 1)
  const cw = Math.round(size.w * dpr)
  const ch = Math.round(size.h * dpr)
  if (canvas.width !== cw || canvas.height !== ch) {
    canvas.width = cw
    canvas.height = ch
  }

  const ctx = canvas.getContext('2d')
  if (!ctx) return
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  ctx.clearRect(0, 0, size.w, size.h)

  const w = size.w
  const h = size.h
  const cx = w / 2
  const cy = h * 0.52
  const scale = Math.min(w * 0.3, h * 0.46) * 0.86
  const focal = 3.4

  const yaw = t * 0.16
  const pitch = -0.38
  const cyaw = Math.cos(yaw)
  const syaw = Math.sin(yaw)
  const cpitch = Math.cos(pitch)
  const spitch = Math.sin(pitch)

  type P2 = { x: number; y: number; z: number }
  const project = (x: number, y: number, z: number): P2 => {
    const x1 = x * cyaw + z * syaw
    const z1 = -x * syaw + z * cyaw
    const y2 = y * cpitch - z1 * spitch
    const z2 = y * spitch + z1 * cpitch
    const k = focal / (focal - z2 * 0.72)
    return { x: cx + x1 * k * scale, y: cy + y2 * k * scale, z: z2 }
  }

  // ── backdrop bloom ──────────────────────────────────────────────────────────────────────────────
  const glow = ctx.createRadialGradient(cx, cy, 0, cx, cy, scale * 2.3)
  glow.addColorStop(0, 'rgba(63, 243, 164, 0.10)')
  glow.addColorStop(0.45, 'rgba(63, 243, 164, 0.035)')
  glow.addColorStop(1, 'rgba(0, 0, 0, 0)')
  ctx.fillStyle = glow
  ctx.fillRect(0, 0, w, h)

  // ── wireframe cage ──────────────────────────────────────────────────────────────────────────────
  const c = 1.3
  const corners: [number, number, number][] = []
  for (const sx of [-c, c]) for (const sy of [-c, c]) for (const sz of [-c, c]) corners.push([sx, sy, sz])
  const pc = corners.map(([x, y, z]) => project(x, y, z))
  const edges: [number, number][] = [
    [0, 1], [2, 3], [4, 5], [6, 7],
    [0, 2], [1, 3], [4, 6], [5, 7],
    [0, 4], [1, 5], [2, 6], [3, 7],
  ]
  ctx.lineWidth = 1
  for (const [a, b] of edges) {
    const depth = Math.max(0, Math.min(1, ((pc[a].z + pc[b].z) / 2 + c) / (2 * c)))
    ctx.strokeStyle = `rgba(110, 190, 160, ${0.08 + depth * 0.2})`
    ctx.beginPath()
    ctx.moveTo(pc[a].x, pc[a].y)
    ctx.lineTo(pc[b].x, pc[b].y)
    ctx.stroke()
  }

  // corner labels — coordinate flavour from the reel
  ctx.font = '9px "JetBrains Mono", ui-monospace, monospace'
  ctx.fillStyle = 'rgba(95, 119, 112, 0.85)'
  ctx.fillText('◱ 40 NODES', pc[7].x + 6, pc[7].y - 6)
  ctx.fillText('LATENT f(θ,φ)', pc[0].x - 6, pc[0].y + 12)

  // ── orbit rings with a travelling spark ─────────────────────────────────────────────────────────
  const rings = [
    { radius: 1.62, tilt: 0.5, roll: 0.35, rgb: MINT, speed: 0.5 },
    { radius: 1.86, tilt: -0.45, roll: -0.5, rgb: TEAL, speed: -0.34 },
    { radius: 2.08, tilt: 0.2, roll: 1.1, rgb: GOLD, speed: 0.22 },
  ]
  for (const ring of rings) {
    const cr = Math.cos(ring.roll)
    const sr = Math.sin(ring.roll)
    const ct = Math.cos(ring.tilt)
    const st = Math.sin(ring.tilt)

    const ringPoint = (theta: number): P2 => {
      const x0 = Math.cos(theta) * ring.radius
      const z0 = Math.sin(theta) * ring.radius
      const y0 = 0
      // tilt about X, then roll about Z
      const y1 = y0 * ct - z0 * st
      const z1 = y0 * st + z0 * ct
      const x2 = x0 * cr - y1 * sr
      const y2 = x0 * sr + y1 * cr
      return project(x2, y2, z1)
    }

    ctx.beginPath()
    for (let i = 0; i <= 96; i++) {
      const p = ringPoint((i / 96) * Math.PI * 2)
      if (i === 0) ctx.moveTo(p.x, p.y)
      else ctx.lineTo(p.x, p.y)
    }
    ctx.strokeStyle = `rgba(${ring.rgb[0]}, ${ring.rgb[1]}, ${ring.rgb[2]}, 0.16)`
    ctx.stroke()

    const spark = ringPoint(t * ring.speed)
    ctx.globalCompositeOperation = 'lighter'
    ctx.fillStyle = `rgba(${ring.rgb[0]}, ${ring.rgb[1]}, ${ring.rgb[2]}, 0.25)`
    ctx.beginPath()
    ctx.arc(spark.x, spark.y, 6, 0, Math.PI * 2)
    ctx.fill()
    ctx.fillStyle = `rgba(240, 255, 250, 0.95)`
    ctx.beginPath()
    ctx.arc(spark.x, spark.y, 1.8, 0, Math.PI * 2)
    ctx.fill()
    ctx.globalCompositeOperation = 'source-over'
  }

  // ── filaments: three long exposure trails through the sphere ───────────────────────────────────
  const filaments = [
    { rgb: TEAL, phase: 0.2, amp: 0.55 },
    { rgb: MINT, phase: 1.9, amp: 0.7 },
    { rgb: GOLD, phase: 3.4, amp: 0.45 },
  ]
  for (const f of filaments) {
    ctx.beginPath()
    const steps = 80
    for (let i = 0; i <= steps; i++) {
      const u = (i / steps) * 2 - 1
      const x = u * 2.25
      const y = Math.sin(u * 2.6 + f.phase + t * 0.35) * f.amp
      const z = Math.cos(u * 2.1 + f.phase * 0.7 - t * 0.25) * 0.55
      const p = project(x, y, z)
      if (i === 0) ctx.moveTo(p.x, p.y)
      else ctx.lineTo(p.x, p.y)
    }
    ctx.strokeStyle = `rgba(${f.rgb[0]}, ${f.rgb[1]}, ${f.rgb[2]}, 0.22)`
    ctx.stroke()

    // spark riding the filament
    const u = (((t * 0.12 + f.phase * 0.31) % 1) + 1) % 1
    const uu = u * 2 - 1
    const p = project(
      uu * 2.25,
      Math.sin(uu * 2.6 + f.phase + t * 0.35) * f.amp,
      Math.cos(uu * 2.1 + f.phase * 0.7 - t * 0.25) * 0.55,
    )
    ctx.globalCompositeOperation = 'lighter'
    ctx.fillStyle = `rgba(${f.rgb[0]}, ${f.rgb[1]}, ${f.rgb[2]}, 0.32)`
    ctx.beginPath()
    ctx.arc(p.x, p.y, 7, 0, Math.PI * 2)
    ctx.fill()
    ctx.fillStyle = 'rgba(255,255,255,0.92)'
    ctx.beginPath()
    ctx.arc(p.x, p.y, 1.6, 0, Math.PI * 2)
    ctx.fill()
    ctx.globalCompositeOperation = 'source-over'
  }

  // ── nodes ───────────────────────────────────────────────────────────────────────────────────────
  ctx.globalCompositeOperation = 'lighter'
  for (let i = 0; i < nodes.length; i++) {
    const node = nodes[i]
    const p = project(node.vx, node.vy, node.vz)
    if (screens.length >= (i + 1) * 2) {
      screens[i * 2] = p.x
      screens[i * 2 + 1] = p.y
    }
    const depth = Math.max(0.18, Math.min(1, (p.z + 1.4) / 2.8))
    const radius = node.size * (0.75 + depth * 0.55)
    const [r, g, b] = node.rgb
    const highlighted = i === hovered

    ctx.fillStyle = `rgba(${r}, ${g}, ${b}, ${(highlighted ? 0.24 : 0.1) * depth})`
    ctx.beginPath()
    ctx.arc(p.x, p.y, radius * (highlighted ? 5.4 : 3.6), 0, Math.PI * 2)
    ctx.fill()

    ctx.fillStyle = `rgba(${r}, ${g}, ${b}, ${0.82 * depth})`
    ctx.beginPath()
    ctx.arc(p.x, p.y, radius, 0, Math.PI * 2)
    ctx.fill()

    if (node.bright) {
      ctx.fillStyle = `rgba(240, 255, 248, ${0.85 * depth})`
      ctx.beginPath()
      ctx.arc(p.x, p.y, radius * 0.5, 0, Math.PI * 2)
      ctx.fill()
    }

    if (highlighted) {
      ctx.strokeStyle = 'rgba(238, 242, 228, 0.92)'
      ctx.lineWidth = 1.3
      ctx.beginPath()
      ctx.arc(p.x, p.y, radius + 6, 0, Math.PI * 2)
      ctx.stroke()
    }
  }

  // ── core ────────────────────────────────────────────────────────────────────────────────────────
  const core = ctx.createRadialGradient(cx, cy, 0, cx, cy, scale * 0.62)
  core.addColorStop(0, 'rgba(235, 255, 244, 0.5)')
  core.addColorStop(0.28, 'rgba(63, 243, 164, 0.22)')
  core.addColorStop(1, 'rgba(63, 243, 164, 0)')
  ctx.fillStyle = core
  ctx.beginPath()
  ctx.arc(cx, cy, scale * 0.62, 0, Math.PI * 2)
  ctx.fill()
  ctx.globalCompositeOperation = 'source-over'
}

export function FleetCore({ overview, className = '' }: { overview: FleetOverview; className?: string }) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const wrapRef = useRef<HTMLDivElement | null>(null)
  const sizeRef = useRef<Size>({ w: 0, h: 0 })
  const nodes = useMemo(() => buildNodes(overview.manifold), [overview.manifold])
  const nodesRef = useRef<Node[]>(nodes)
  nodesRef.current = nodes

  const [tick, setTick] = useState(0)
  const [hoverIndex, setHoverIndex] = useState(-1)
  const hoverRef = useRef(-1)
  hoverRef.current = hoverIndex
  const screensRef = useRef<Float32Array>(new Float32Array(0))

  useEffect(() => {
    screensRef.current = new Float32Array(nodes.length * 2)
  }, [nodes.length])

  useEffect(() => {
    const element = wrapRef.current
    if (!element) return
    const observer = new ResizeObserver((entries) => {
      const rect = entries[0].contentRect
      sizeRef.current = { w: Math.round(rect.width), h: Math.round(rect.height) }
      setTick((value) => value + 1)
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [])

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return

    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    let raf = 0
    let last = 0

    if (reduced) {
      paint(canvas, sizeRef.current, nodesRef.current, 1.2, screensRef.current, hoverRef.current)
      return
    }

    const frame = (now: number) => {
      // ~30 fps is plenty for a slow rotation and halves the paint cost on big screens.
      if (now - last > 33) {
        paint(canvas, sizeRef.current, nodesRef.current, now / 1000, screensRef.current, hoverRef.current)
        last = now
      }
      raf = requestAnimationFrame(frame)
    }

    // One synchronous frame so the sculpture is there before the first rAF tick — and stays there
    // in environments where rAF is throttled (background tab, headless capture).
    paint(canvas, sizeRef.current, nodesRef.current, performance.now() / 1000, screensRef.current, hoverRef.current)
    raf = requestAnimationFrame(frame)
    return () => cancelAnimationFrame(raf)
  }, [tick, nodes])

  // Pointer picking against the last painted frame's screen positions.
  const handlePointerMove = (event: ReactPointerEvent<HTMLCanvasElement>) => {
    const screens = screensRef.current
    const count = Math.min(nodesRef.current.length, Math.floor(screens.length / 2))
    if (count === 0) return
    const rect = event.currentTarget.getBoundingClientRect()
    const mx = event.clientX - rect.left
    const my = event.clientY - rect.top
    let best = -1
    let bestDistance = 16 * 16
    for (let i = 0; i < count; i++) {
      const dx = screens[i * 2] - mx
      const dy = screens[i * 2 + 1] - my
      const distance = dx * dx + dy * dy
      if (distance < bestDistance) {
        bestDistance = distance
        best = i
      }
    }
    if (best !== hoverIndex) setHoverIndex(best)
  }

  const botNameById = useMemo(() => new Map(overview.bots.map((bot) => [bot.id, bot.name])), [overview.bots])
  const hoveredPoint = hoverIndex >= 0 && hoverIndex < overview.manifold.length ? overview.manifold[hoverIndex] : null

  const totals = overview.totals
  const strongest = overview.knowledge.reduce<FleetKnowledgeRowLike | null>(
    (best, row) => (!best || Math.abs(row.multiplier - 1) > Math.abs(best.multiplier - 1) ? row : best),
    null,
  )
  const bestWin = overview.knowledge
    .filter((row) => row.closedTrades >= 5)
    .reduce<FleetKnowledgeRowLike | null>((best, row) => (!best || row.winRate > best.winRate ? row : best), null)

  const callouts = [
    {
      side: 'start' as const,
      items: [
        { k: 'WIN RATE', v: shareText(totals.winRate, 1), cls: totals.winRate >= 0.5 ? 'ck-mint' : 'ck-gold' },
        { k: 'CLOSED', v: countText(totals.closedTrades), cls: 'ck-ink' },
        { k: 'OPEN', v: `${countText(totals.openPositions)} · ${moneyText(totals.openNotional)}`, cls: 'ck-gold' },
        { k: 'ACTIVE', v: `${countText(totals.active)}/${countText(totals.bots)}`, cls: 'ck-mint' },
      ],
    },
    {
      side: 'end' as const,
      items: [
        {
          k: 'TODAY',
          v: signedMoneyText(totals.realizedToday),
          cls: totals.realizedToday >= 0 ? 'ck-mint' : 'ck-coral',
        },
        {
          k: 'CONVICTION',
          v: strongest ? `${strongest.symbol} ${ratioText(strongest.multiplier, 2)}` : '—',
          cls: 'ck-teal',
        },
        {
          k: 'BEST WIN',
          v: bestWin ? `${bestWin.symbol} ${shareText(bestWin.winRate, 0)}` : '—',
          cls: 'ck-mint',
        },
        { k: 'DECISIONS', v: countText(overview.manifold.length), cls: 'ck-ink' },
      ],
    },
  ]

  return (
    <CkPanel
      title="FLEET CORE • LATENT DECISION PROJECTION"
      right={
        <>
          <span className="ck-dim">
            <span className="ck-num">{countText(overview.manifold.length)}</span> DECISIONS
          </span>
          <span className="ck-dim hidden sm:inline">θ(1.3) · φ(−0.38)</span>
        </>
      }
      className={className}
      bodyClassName="px-1.5 pb-1.5 pt-1"
      note={
        <>
          <b>هر نقطه یک تصمیم اخیر ناوگان است</b> روی کره‌ای چرخان داخل قفس سیمی؛ شعاع پوسته با اطمینان مدل
          بالا می‌رود (اطمینان بیشتر = دورتر از هسته). رنگ: سبز = لانگ، قرمز = شورت، طلایی = خروج. سه حلقهٔ
          مداری و سه رشتهٔ نوری فقط تزئین زمان‌اند. نشانگر را روی نقطه‌ها ببرید تا جزئیات همان تصمیم را ببینید.
        </>
      }
    >
      <div ref={wrapRef} className="relative h-[19rem] w-full sm:h-[21rem] xl:h-[20rem]">
        <canvas
          ref={canvasRef}
          className="absolute inset-0 size-full cursor-crosshair"
          role="img"
          aria-label={fa.fleet.manifoldSubtitle}
          onPointerMove={handlePointerMove}
          onPointerLeave={() => setHoverIndex(-1)}
        />

        {hoveredPoint && (
          <div
            className="ck-chart-tip pointer-events-none absolute top-1.5 z-10"
            style={{ insetInlineStart: '50%', transform: 'translateX(-50%)' }}
            role="status"
          >
            <span className="ck-num font-semibold text-[color:var(--ck-ink)]">{hoveredPoint.symbol}</span>{' '}
            <span className={hoveredPoint.action === 'Close' ? 'ck-gold' : hoveredPoint.action === 'Open' ? 'ck-mint' : 'ck-muted'}>
              {hoveredPoint.action}
            </span>{' '}
            <span className={hoveredPoint.direction === 'Long' ? 'ck-mint' : 'ck-coral'}>{hoveredPoint.direction}</span>
            {' · '}CONF <span className="ck-num">{shareText(hoveredPoint.confidence, 1)}</span>
            {' · '}EV <span className="ck-num">{ratioText(hoveredPoint.expectedValue, 2)}R</span>
            {' · '}BOT <span className="ck-num">{botNameById.get(hoveredPoint.botId) ?? '—'}</span>
          </div>
        )}

        {callouts.map((column) => (
          <ul
            key={column.side}
            className={`absolute inset-y-0 hidden w-[9.5rem] flex-col justify-center gap-1.5 xl:flex ${
              column.side === 'start' ? 'start-2' : 'end-2'
            }`}
          >
            {column.items.map((item) => (
              <li
                key={item.k}
                className="ck-tip-bare border px-1.5 py-1"
                data-tip={CALLOUT_TIPS[item.k]}
                style={{
                  borderColor: 'rgb(23 59 54 / 0.8)',
                  background: 'rgb(4 11 11 / 0.72)',
                  boxShadow: 'inset 0 0 0 1px rgb(63 243 164 / 0.03)',
                }}
              >
                <p className="ck-label">{item.k}</p>
                <p className={`ck-num text-[11px] font-semibold ${item.cls}`}>{item.v}</p>
              </li>
            ))}
          </ul>
        ))}

        {/* legend */}
        <div className="pointer-events-none absolute bottom-2 start-3 hidden items-center gap-3 font-mono text-[9px] tracking-[0.1em] uppercase sm:flex">
          <span className="pointer-events-auto ck-mint ck-tip-bare flex items-center gap-1" data-tip="تصمیم باز کردن پوزیشن لانگ">
            <span className="inline-block size-1.5 rotate-45 bg-current" /> LONG
          </span>
          <span className="pointer-events-auto ck-coral ck-tip-bare flex items-center gap-1" data-tip="تصمیم باز کردن پوزیشن شورت">
            <span className="inline-block size-1.5 rotate-45 bg-current" /> SHORT
          </span>
          <span className="pointer-events-auto ck-gold ck-tip-bare flex items-center gap-1" data-tip="تصمیم بستن پوزیشن">
            <span className="inline-block size-1.5 rotate-45 bg-current" /> EXIT
          </span>
        </div>

        {/* compass */}
        <svg
          viewBox="0 0 60 60"
          className="pointer-events-none absolute bottom-1 end-2 hidden size-14 opacity-70 sm:block"
          aria-hidden="true"
        >
          <circle cx="30" cy="30" r="22" fill="none" stroke="rgb(63 243 164 / 0.35)" strokeWidth="1" />
          <circle cx="30" cy="30" r="15" fill="none" stroke="rgb(63 243 164 / 0.18)" strokeWidth="1" />
          <line x1="30" y1="6" x2="30" y2="54" stroke="rgb(63 243 164 / 0.3)" strokeWidth="1" />
          <line x1="6" y1="30" x2="54" y2="30" stroke="rgb(63 243 164 / 0.3)" strokeWidth="1" />
          <text x="30" y="13" textAnchor="middle" fill="var(--ck-muted)" style={{ fontFamily: 'var(--font-mono)', fontSize: 7 }}>
            N
          </text>
        </svg>
      </div>
    </CkPanel>
  )
}

type FleetKnowledgeRowLike = { symbol: string; multiplier: number; winRate: number; closedTrades: number }

/** Read-me text behind each callout (hover), keyed by the callout's label. */
const CALLOUT_TIPS: Record<string, string> = {
  'WIN RATE': 'معامله‌های برنده ÷ معامله‌های بسته در کل ناوگان',
  CLOSED: 'کل معامله‌های بسته‌شده از ابتدا',
  OPEN: 'پوزیشن‌های باز · حجم ورود به USDT',
  ACTIVE: 'ربات‌های Active از کل ربات‌ها',
  TODAY: 'سود/زیان محقق‌شدهٔ امروز (مرز روز UTC)',
  CONVICTION: 'بازاری که ضریب K آن بیشترین فاصله را از ۱ دارد — قوی‌ترین نظر حافظهٔ مشترک',
  'BEST WIN': 'بالاترین نرخ برد بین نمادهایی با دست‌کم ۵ معاملهٔ بسته',
  DECISIONS: 'تعداد تصمیم‌های اخیر روی این کره (حداکثر ۱۸۰)',
}

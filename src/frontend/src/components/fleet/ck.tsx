import type { ReactNode } from 'react'

/**
 * Cockpit panel frame — the reel's panel grammar: square corners, hairline border, mono uppercase
 * header with a glowing bullet, interior content.
 */
export function CkPanel({
  title,
  right,
  children,
  className = '',
  bodyClassName = '',
  note,
  id,
}: {
  title: string
  right?: ReactNode
  children: ReactNode
  className?: string
  bodyClassName?: string
  /** Footnote explaining how to read the panel; rendered right-to-left (Persian prose). */
  note?: ReactNode
  id?: string
}) {
  return (
    <section className={`ck-panel ${className}`} id={id}>
      <header className="ck-head">
        <span className="flex min-w-0 items-center gap-1.5">
          <span className="ck-bullet" aria-hidden="true">
            •
          </span>
          <span className="truncate">{title}</span>
        </span>
        {right ? <span className="ck-num flex shrink-0 items-center gap-2">{right}</span> : null}
      </header>
      <div className={bodyClassName}>{children}</div>
      {note ? (
        <p className="ck-note" dir="rtl">
          {note}
        </p>
      ) : null}
    </section>
  )
}

/** A 2px meter used inside the cockpit KPI cards. */
export function CkMeter({
  label,
  value,
  fraction,
  tone,
  tip,
}: {
  label: string
  value: string
  fraction: number
  tone: 'mint' | 'gold' | 'coral' | 'teal'
  tip?: string
}) {
  const fill = {
    mint: 'var(--ck-mint)',
    gold: 'var(--ck-gold)',
    coral: 'var(--ck-coral)',
    teal: 'var(--ck-teal)',
  }[tone]
  const pct = Math.max(0, Math.min(1, fraction)) * 100

  return (
    <div>
      <div className="flex items-baseline justify-between gap-2">
        <span className="ck-label ck-tip" data-tip={tip}>
          {label}
        </span>
        <span className="ck-num ck-muted text-[11px]" style={{ fontFamily: 'var(--font-mono)' }}>
          {value}
        </span>
      </div>
      <div className="mt-1 h-[3px] w-full bg-white/5">
        <div className="h-full" style={{ width: `${pct}%`, background: fill, boxShadow: `0 0 8px ${fill}` }} />
      </div>
    </div>
  )
}

/**
 * The brand mark: a diamond terminal sigil inside a hairline HUD tile.
 *
 * It reads as an instrument rather than a logo sticker: acid-green stroke on a dark green tinted
 * square, with the same registration-tick motif used across the panels.
 */
export function BrandMark({ className = '' }: { className?: string }) {
  return (
    <span
      aria-hidden="true"
      className={`grid size-8 shrink-0 place-items-center rounded-md border border-accent/40 bg-accent/10 text-accent shadow-[0_0_18px_-8px_var(--brand)] ${className}`}
    >
      <svg viewBox="0 0 32 32" fill="none" stroke="currentColor" strokeWidth="1.4" className="size-[72%]">
        <path d="M16 2.5 29.5 16 16 29.5 2.5 16Z" />
        <path d="M16 8 24 16 16 24 8 16Z" opacity="0.55" />
        <circle cx="16" cy="16" r="2.2" fill="currentColor" stroke="none" />
        <path d="M16 0v5M16 27v5M0 16h5M27 16h5" opacity="0.75" />
      </svg>
    </span>
  )
}

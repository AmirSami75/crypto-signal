import { forwardRef, type InputHTMLAttributes } from 'react'

/**
 * 44px, 1rem radius, one hairline border — the same geometry as `Button`, so a field and the button
 * under it line up rather than nearly line up.
 *
 * No focus ring is declared here. `:focus-visible` in the base layer draws one outline for every
 * focusable thing in the product, and browsers always treat a text field as focus-visible, including
 * on a mouse click. Adding a ring as well would double it.
 */
export const inputClasses = [
  'hud-input h-11 rounded-md',
  'placeholder:text-ink-faint',
  'transition-colors',
  'disabled:cursor-not-allowed disabled:opacity-70',
].join(' ')

type InputProps = InputHTMLAttributes<HTMLInputElement> & { isInvalid?: boolean }

export const Input = forwardRef<HTMLInputElement, InputProps>(function Input(
  { isInvalid = false, className = '', ...rest },
  ref,
) {
  return (
    <input
      ref={ref}
      aria-invalid={isInvalid || undefined}
      className={[inputClasses, isInvalid ? 'border-danger' : '', className].join(' ')}
      {...rest}
    />
  )
})

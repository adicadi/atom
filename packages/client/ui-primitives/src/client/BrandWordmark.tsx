import type { IconProps } from './icons/props.ts'
import { FishLogo } from './FishLogo.tsx'

/** Display options for the official Atom brand wordmark. */
export interface BrandWordmarkProps extends IconProps {
  /** Whether to include the leading Atom mark; defaults to true. */
  includeMark?: boolean | undefined
}

/**
 * Render the flat Atom brand wordmark.
 * @param props.size - height in px (default 24).
 * @param props.className - extra class for layout placement.
 * @param props.includeMark - whether to include the leading Atom mark.
 * @returns the Atom wordmark element.
 */
export function BrandWordmark({ size = 24, className, includeMark = true }: BrandWordmarkProps) {
  return (
    <span
      className={className}
      style={{ display: 'inline-flex', alignItems: 'center', gap: Math.round(size * 0.35), lineHeight: 1 }}
      aria-hidden="true"
    >
      {includeMark && <FishLogo size={size} />}
      <span style={{ fontWeight: 600, fontSize: Math.round(size * 0.72), letterSpacing: '-0.02em' }}>Atom</span>
    </span>
  )
}

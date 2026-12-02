import type { IconProps } from './icons/props.ts'

/** Native viewBox of {@link FISH_LOGO_PATH} (square geometric Atom mark). */
export const FISH_LOGO_VIEWBOX = { width: 24, height: 24 }

/** Minimal geometric Atom nucleus path data for consumers that reuse the brand geometry. */
export const FISH_LOGO_PATH = 'M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20Zm0 2.2a7.8 7.8 0 1 1 0 15.6 7.8 7.8 0 0 1 0-15.6Zm0 5.3a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5Z'

/**
 * Render the flat geometric Atom mark (kept under the FishLogo export name for internal compatibility).
 * @param props.size - width and height in px (default 24).
 * @param props.className - extra class for layout placement.
 * @returns the Atom mark svg (aria-hidden; pair with the wordmark for accessibility).
 */
export function FishLogo({ size = 24, className }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
    >
      <circle cx="12" cy="12" r="2.2" fill="currentColor" />
      <ellipse cx="12" cy="12" rx="9.2" ry="3.8" stroke="currentColor" strokeWidth="1.6" />
      <ellipse cx="12" cy="12" rx="9.2" ry="3.8" transform="rotate(60 12 12)" stroke="currentColor" strokeWidth="1.6" />
      <ellipse cx="12" cy="12" rx="9.2" ry="3.8" transform="rotate(120 12 12)" stroke="currentColor" strokeWidth="1.6" />
    </svg>
  )
}

import type { IconProps } from './icons/props.ts'

/** Native viewBox of {@link FISH_LOGO_PATH} (square geometric Atom Hex-A mark). */
export const FISH_LOGO_VIEWBOX = { width: 24, height: 24 }

/** Geometric Atom Hex-A monogram path data for consumers that reuse the brand geometry. */
export const FISH_LOGO_PATH = 'M12 2.5L20.5 7.25V16.75L12 21.5L3.5 16.75V7.25L12 2.5ZM12 6.8L7.2 16.5H9.5L10.5 14.3H13.5L14.5 16.5H16.8L12 6.8ZM12 10.7L12.7 12.5H11.3L12 10.7Z'

/**
 * Render the flat geometric Atom Hex-A mark (kept under FishLogo export for internal compatibility).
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
      <polygon
        points="12,2.5 20.5,7.25 20.5,16.75 12,21.5 3.5,16.75 3.5,7.25"
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinejoin="round"
      />
      <path
        d="M12 6.8L16.8 16.5H14.5L13.5 14.3H10.5L9.5 16.5H7.2L12 6.8ZM11.3 12.5H12.7L12 10.7L11.3 12.5Z"
        fill="currentColor"
      />
    </svg>
  )
}

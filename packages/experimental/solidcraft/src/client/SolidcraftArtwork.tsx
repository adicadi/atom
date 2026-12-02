/** An original mark for the SolidCraft tab: a solid block with a drilled hole. SolidCraft's own app icon is brand material. */
import { useId, type ReactNode } from 'react'
import type { IconProps } from '@deepseek-ai/dsh-client-ui-primitives/client'

/**
 * Render the SolidCraft tab mark for the guide entry and the tab title.
 * @param props - rendered size and layout class.
 * @returns an ornamental SVG hidden from assistive technology.
 */
export function SolidcraftArtwork({ size = 36, className }: IconProps): ReactNode {
  const card = useId()
  return (
    <svg width={size} height={size} className={className} aria-hidden="true" viewBox="7 7 22 22" fill="none" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id={card} x1="18" y1="7" x2="18" y2="29" gradientUnits="userSpaceOnUse"><stop stopColor="#FFA23F" /><stop offset="1" stopColor="#E4572E" /></linearGradient>
      </defs>
      <rect x="7" y="7" width="22" height="22" rx="5" fill={`url(#${card})`} />
      <path d="M18 10.2L25.6 14.6L18 19L10.4 14.6L18 10.2Z" fill="#FFF7EE" />
      <path d="M10.4 14.6L18 19V27.4L10.4 23V14.6Z" fill="#FFD9B0" />
      <path d="M18 19L25.6 14.6V23L18 27.4V19Z" fill="#FFB877" />
      <path d="M18 10.2L25.6 14.6V23L18 27.4L10.4 23V14.6L18 10.2ZM10.4 14.6L18 19L25.6 14.6M18 19V27.4" stroke="#6B2A0C" strokeWidth="1.1" strokeLinejoin="round" />
      <ellipse cx="18" cy="14.6" rx="2.9" ry="1.65" fill="#6B2A0C" />
    </svg>
  )
}

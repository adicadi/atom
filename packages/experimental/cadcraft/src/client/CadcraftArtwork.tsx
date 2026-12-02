/** CadCraft's mark, redrawn from its MIT-licensed app icon (storytold/cadcraft `assets/app-icon/cadcraft-1024.png`). */
import { useId, type ReactNode } from 'react'
import type { IconProps } from '@deepseek-ai/dsh-client-ui-primitives/client'

/**
 * Render the CadCraft mark for the guide entry and the tab title.
 * @param props - rendered size and layout class.
 * @returns an ornamental SVG hidden from assistive technology.
 */
export function CadcraftArtwork({ size = 36, className }: IconProps): ReactNode {
  const card = useId()
  return (
    <svg width={size} height={size} className={className} aria-hidden="true" viewBox="7 7 22 22" fill="none" xmlns="http://www.w3.org/2000/svg">
      <defs><clipPath id={card}><rect x="7" y="7" width="22" height="22" rx="5" /></clipPath></defs>
      <rect x="7" y="7" width="22" height="22" rx="5" fill="#1FA3DB" />
      <path clipPath={`url(#${card})`} d="M11.4 7V29M15.8 7V29M20.2 7V29M24.6 7V29M7 11.4H29M7 15.8H29M7 20.2H29M7 24.6H29" stroke="#FFFFFF" strokeOpacity="0.45" strokeWidth="0.6" />
      <path d="M10.5 11V26.5H25L10.5 11Z" fill="#F3ECDC" stroke="#1B1B1B" strokeWidth="1.3" strokeLinejoin="round" />
      <path d="M13.2 17.6V23.8H19.4L13.2 17.6Z" fill="#1FA3DB" stroke="#1B1B1B" strokeWidth="1.1" strokeLinejoin="round" />
      <path d="M10.5 13.5H11.9M10.5 15.8H11.4M10.5 18.1H11.9M10.5 20.4H11.4M10.5 22.7H11.9" stroke="#1B1B1B" strokeWidth="0.7" />
      <path d="M19.6 10.3A7.4 7.4 0 0 1 26.6 17" stroke="#1B1B1B" strokeWidth="1.3" strokeLinecap="round" />
      <circle cx="20.4" cy="17.6" r="0.95" fill="#1B1B1B" />
      <circle cx="26.6" cy="18.6" r="1.15" fill="#F2803A" />
    </svg>
  )
}

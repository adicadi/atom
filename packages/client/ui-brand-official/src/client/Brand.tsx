import { FishLogo } from '@deepseek-ai/dsh-client-ui-primitives/client'
import type { SidebarBrandMarkOwnerProps } from '@deepseek-ai/dsh-client-ui-sidebar/client'

/**
 * Render the official mark with the presentation requested by its host surface.
 * @param props - Host-supplied mark presentation.
 * @returns the official brand mark.
 */
export function OfficialBrandMark({ size }: SidebarBrandMarkOwnerProps) {
  return <FishLogo size={size} />
}

/**
 * Render the official brand name without its independently slotted mark.
 * @returns the Atom brand name element.
 */
export function OfficialBrandName() {
  return (
    <span style={{ fontWeight: 600, fontSize: 16, letterSpacing: '-0.01em', lineHeight: 1 }}>
      Atom
    </span>
  )
}

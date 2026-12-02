/** The SolidCraft tab title: its mark and the tab's title. */
import type { ReactNode } from 'react'
import type { PropsRuntime } from '@deepseek-ai/dsh-client-ui-slots/client'
import type {} from '@deepseek-ai/dsh-client-ui-sidebar-right/client'
import { SolidcraftArtwork } from './SolidcraftArtwork.tsx'
import css from './SolidcraftBody.module.css'

/** Props the Sidebar title seat passes. */
export type SolidcraftTitleProps = PropsRuntime<'sidebar.right.pane.tab.title'>

/**
 * Render the SolidCraft mark before the tab title.
 * @param props - framework-bound tab identity.
 * @returns the mark and the title text.
 */
export function SolidcraftTitle({ useTabInfo }: SolidcraftTitleProps): ReactNode {
  const { tab } = useTabInfo()
  return <><SolidcraftArtwork size={16} className={css.titleIcon} />{tab.title}</>
}

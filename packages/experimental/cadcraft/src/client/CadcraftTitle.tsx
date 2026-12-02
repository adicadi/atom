/** The CadCraft tab title: the CadCraft mark and the tab's title. */
import type { ReactNode } from 'react'
import type { PropsRuntime } from '@deepseek-ai/dsh-client-ui-slots/client'
import type {} from '@deepseek-ai/dsh-client-ui-sidebar-right/client'
import { CadcraftArtwork } from './CadcraftArtwork.tsx'
import css from './CadcraftBody.module.css'

/** Props the Sidebar title seat passes. */
export type CadcraftTitleProps = PropsRuntime<'sidebar.right.pane.tab.title'>

/**
 * Render the CadCraft mark before the tab title.
 * @param props - framework-bound tab identity.
 * @returns the mark and the title text.
 */
export function CadcraftTitle({ useTabInfo }: CadcraftTitleProps): ReactNode {
  const { tab } = useTabInfo()
  return <><CadcraftArtwork size={16} className={css.titleIcon} />{tab.title}</>
}

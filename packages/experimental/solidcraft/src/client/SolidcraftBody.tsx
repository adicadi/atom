/** The SolidCraft tab body: one same-origin SolidCraft iframe in its editing embed, kept mounted across tab and Session switches. */
import { useEffect, useRef, type ReactNode } from 'react'
import type { InjectFace, PropsLocale, PropsRuntime } from '@deepseek-ai/dsh-client-ui-slots/client'
import type {} from '@deepseek-ai/dsh-client-ui-sidebar-right/client'
import type {} from './locales.ts'
import css from './SolidcraftBody.module.css'

/** Relative URL of the SolidCraft app the Host serves; `embed=editor` keeps designs with this page, not the browser. */
export const SOLIDCRAFT_FRAME_SRC = 'solidcraft/app/index.html?embed=editor'

/** Services the plugin injects into the body. */
export interface SolidcraftInjected {
  /** Register the mounted iframe for this tab's Session; returns the disposer run when it unmounts. */
  readonly attach: (iframe: HTMLIFrameElement) => () => void
}

/** Props of the SolidCraft tab body. */
export type SolidcraftBodyProps = PropsRuntime<'sidebar.right.pane.tab'> & PropsLocale<'solidcraft'> & InjectFace<SolidcraftInjected>

/**
 * Render the SolidCraft iframe and register it so the agent's requests reach it.
 * @param props - framework-bound tab identity, copy, and the frame registration.
 * @returns the iframe.
 */
export function SolidcraftBody({ attach, t }: SolidcraftBodyProps): ReactNode {
  const frame = useRef<HTMLIFrameElement>(null)
  useEffect(() => frame.current === null ? undefined : attach(frame.current), [attach])
  return <iframe ref={frame} className={css.frame} src={SOLIDCRAFT_FRAME_SRC} title={t('frame.title')} allow="clipboard-read; clipboard-write" />
}

/** The CadCraft tab body: one same-origin CadCraft iframe in host mode, kept mounted across tab and Session switches. */
import { useEffect, useRef, type ReactNode } from 'react'
import type { InjectFace, PropsLocale, PropsRuntime } from '@deepseek-ai/dsh-client-ui-slots/client'
import type {} from '@deepseek-ai/dsh-client-ui-sidebar-right/client'
import type {} from './locales.ts'
import css from './CadcraftBody.module.css'

/** Relative URL of the CadCraft app the Host serves; `host=parent` lets this page open drawings in it. */
export const CADCRAFT_FRAME_SRC = 'cadcraft/app/index.html?host=parent'

/** Services the plugin injects into the body. */
export interface CadcraftInjected {
  /** Register the mounted iframe for this tab's Session; returns the disposer run when it unmounts. */
  readonly attach: (iframe: HTMLIFrameElement) => () => void
}

/** Props of the CadCraft tab body. */
export type CadcraftBodyProps = PropsRuntime<'sidebar.right.pane.tab'> & PropsLocale<'cadcraft'> & InjectFace<CadcraftInjected>

/**
 * Render the CadCraft iframe and register it so the agent's requests reach it.
 * @param props - framework-bound tab identity, copy, and the frame registration.
 * @returns the iframe.
 */
export function CadcraftBody({ attach, t }: CadcraftBodyProps): ReactNode {
  const frame = useRef<HTMLIFrameElement>(null)
  useEffect(() => frame.current === null ? undefined : attach(frame.current), [attach])
  return <iframe ref={frame} className={css.frame} src={CADCRAFT_FRAME_SRC} title={t('frame.title')} allow="clipboard-read; clipboard-write" />
}

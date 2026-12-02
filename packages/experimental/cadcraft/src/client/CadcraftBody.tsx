/**
 * The CadCraft tab body: keeps the same-origin CadCraft iframe mounted across switches
 * and offers a live AtomLine 3D Factory view that activates automatically once CAD finishes.
 */
import { useEffect, useRef, useState, type ReactNode } from 'react'
import type { InjectFace, PropsLocale, PropsRuntime } from '@deepseek-ai/dsh-client-ui-slots/client'
import type {} from '@deepseek-ai/dsh-client-ui-sidebar-right/client'
import type {} from './locales.ts'
import css from './CadcraftBody.module.css'

/** Relative URL of the CadCraft app the Host serves; `host=parent` lets this page open drawings in it. */
export const CADCRAFT_FRAME_SRC = 'cadcraft/app/index.html?host=parent'

/** Local URL of the live AtomLine 3D factory dashboard. */
const ATOMLINE_DASHBOARD_SRC = 'http://127.0.0.1:8765/'

/** Services the plugin injects into the body. */
export interface CadcraftInjected {
  /** Register the mounted iframe for this tab's Session; returns the disposer run when it unmounts. */
  readonly attach: (iframe: HTMLIFrameElement) => () => void
}

/** Props of the CadCraft tab body. */
export type CadcraftBodyProps = PropsRuntime<'sidebar.right.pane.tab'> & PropsLocale<'cadcraft'> & InjectFace<CadcraftInjected>

/**
 * Render CadCraft beside a toggleable AtomLine 3D Factory dashboard that auto-switches once CAD completes.
 * @param props - framework-bound tab identity, copy, and the frame registration.
 * @returns the sidebar pane with CadCraft and live AtomLine 3D Factory views.
 */
export function CadcraftBody({ attach, t }: CadcraftBodyProps): ReactNode {
  const frame = useRef<HTMLIFrameElement>(null)
  const [view, setView] = useState<'cad' | 'factory'>('cad')
  const manualOverride = useRef(false)

  useEffect(() => frame.current === null ? undefined : attach(frame.current), [attach])

  useEffect(() => {
    let active = true
    const pollPassport = async (): Promise<void> => {
      if (manualOverride.current) return
      try {
        const res = await fetch(`${ATOMLINE_DASHBOARD_SRC}passport`)
        if (!res.ok) return
        const data = await res.json() as {
          stages?: {
            process_planner?: { status?: string }
            trial?: { status?: string }
            production?: { status?: string }
          }
        }
        const stg = data.stages
        const pastCad = stg?.process_planner?.status !== 'pending'
          || stg?.trial?.status !== 'pending'
          || stg?.production?.status !== 'pending'
        if (active && pastCad) setView('factory')
      } catch (_error) {
        // Local AtomLine bridge is optional and may not be running.
      }
    }
    void pollPassport()
    const id = window.setInterval(() => { void pollPassport() }, 2500)
    return () => { active = false; window.clearInterval(id) }
  }, [])

  const selectView = (next: 'cad' | 'factory'): void => {
    manualOverride.current = true
    setView(next)
  }

  return (
    <div className={css.root}>
      <div className={css.switcherBar} role="tablist" aria-label={t('type.label')}>
        <button
          type="button"
          role="tab"
          aria-selected={view === 'cad'}
          className={`${css.switchBtn} ${view === 'cad' ? css.switchBtnActive : ''}`}
          onClick={() => { selectView('cad') }}
        >
          {t('type.label')}
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={view === 'factory'}
          className={`${css.switchBtn} ${view === 'factory' ? css.switchBtnActive : ''}`}
          onClick={() => { selectView('factory') }}
        >
          {t('factory.label')}
        </button>
      </div>
      <div className={css.viewport}>
        <iframe
          ref={frame}
          className={`${css.frame} ${view === 'cad' ? '' : css.hidden}`}
          src={CADCRAFT_FRAME_SRC}
          title={t('frame.title')}
          allow="clipboard-read; clipboard-write"
        />
        {view === 'factory' && (
          <iframe
            className={css.frame}
            src={ATOMLINE_DASHBOARD_SRC}
            title={t('factory.title')}
          />
        )}
      </div>
    </div>
  )
}

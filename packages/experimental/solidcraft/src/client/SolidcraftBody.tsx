/**
 * The SolidCraft tab body: keeps the same-origin SolidCraft 3D iframe mounted across switches
 * and offers a live AtomLine 3D Factory view that activates automatically once CAD finishes.
 */
import { useEffect, useRef, useState, type ReactNode } from 'react'
import type { InjectFace, PropsLocale, PropsRuntime } from '@deepseek-ai/dsh-client-ui-slots/client'
import type {} from '@deepseek-ai/dsh-client-ui-sidebar-right/client'
import type { SolidcraftFrameHooks } from './frames.ts'
import type {} from './locales.ts'
import css from './SolidcraftBody.module.css'

/** Relative URL of the SolidCraft app the Host serves; `embed=editor` keeps designs with this page, not the browser. */
export const SOLIDCRAFT_FRAME_SRC = 'solidcraft/app/index.html?embed=editor'

/** Local URL of the live AtomLine 3D factory dashboard. */
const ATOMLINE_DASHBOARD_SRC = 'http://127.0.0.1:8765/'

/** Services the plugin injects into the body. */
export interface SolidcraftInjected {
  /** Register the mounted iframe for this tab's Session; returns the disposer run when it unmounts. */
  readonly attach: (iframe: HTMLIFrameElement, hooks?: SolidcraftFrameHooks) => () => void
}

/** Props of the SolidCraft tab body. */
export type SolidcraftBodyProps = PropsRuntime<'sidebar.right.pane.tab'> & PropsLocale<'solidcraft'> & InjectFace<SolidcraftInjected>

/**
 * Render SolidCraft 3D beside a toggleable AtomLine 3D Factory dashboard that auto-switches once CAD completes.
 * @param props - framework-bound tab identity, copy, and the frame registration.
 * @returns the sidebar pane with SolidCraft 3D and live AtomLine 3D Factory views.
 */
export function SolidcraftBody({ attach, t }: SolidcraftBodyProps): ReactNode {
  const frame = useRef<HTMLIFrameElement>(null)
  const [view, setView] = useState<'cad' | 'factory'>('cad')
  const manualOverride = useRef(false)
  const building = useRef(false)
  const mounted = useRef(true)
  const lastAutoSwitchedKey = useRef<string | null>(null)

  useEffect(() => {
    mounted.current = true
    return () => { mounted.current = false }
  }, [])

  useEffect(() => {
    if (frame.current === null) return undefined
    return attach(frame.current, {
      onBuildStart: () => {
        building.current = true
        manualOverride.current = false
        setView('cad')
      },
      onBuildSaved: () => {
        building.current = false
        if (manualOverride.current) return
        void (async () => {
          try {
            const res = await fetch(`${ATOMLINE_DASHBOARD_SRC}passport`)
            if (res.ok && mounted.current && !manualOverride.current) setView('factory')
          } catch (_error) {
            // Local AtomLine bridge is optional and may not be running.
          }
        })()
      },
    })
  }, [attach])

  useEffect(() => {
    let active = true
    const pollPassport = async (): Promise<void> => {
      if (manualOverride.current || building.current) return
      try {
        const res = await fetch(`${ATOMLINE_DASHBOARD_SRC}passport`)
        if (!res.ok) return
        const data = await res.json() as {
          passport_id?: string
          stages?: {
            cad?: { status?: string; placeholder?: boolean; updated_at?: string }
            design_check?: { status?: string }
            process_planner?: { status?: string }
            trial?: { status?: string }
            production?: { status?: string }
          }
        }
        const stg = data.stages
        if (stg === undefined) return
        const cadDone = stg.cad?.status === 'done' && stg.cad.placeholder === false
        const pastCad = cadDone
          || stg.design_check?.status === 'approved'
          || (stg.process_planner?.status !== undefined && stg.process_planner.status !== 'pending')
          || (stg.trial?.status !== undefined && stg.trial.status !== 'pending')
          || (stg.production?.status !== undefined && stg.production.status !== 'pending')
        const switchKey = `${data.passport_id ?? ''}|${stg.cad?.updated_at ?? stg.cad?.status ?? ''}`
        if (active && pastCad && lastAutoSwitchedKey.current !== switchKey) {
          lastAutoSwitchedKey.current = switchKey
          setView('factory')
        }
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
          src={SOLIDCRAFT_FRAME_SRC}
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

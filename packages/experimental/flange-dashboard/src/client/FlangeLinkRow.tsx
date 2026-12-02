/**
 * Tool row for the flange agent's run-level MCP tools. When a live call settles with a loopback
 * dashboard or report URL, the row opens it once in the right Sidebar Browser tab; replayed history
 * (a row that mounts already settled) only offers the button, so reloading a Session opens nothing.
 */
import { useEffect, useRef, type ReactNode } from 'react'
import type { InjectFace } from '@deepseek-ai/dsh-client-ui-slots/client'
import type { StartedToolCallViewProps, ToolCallViewProps } from '@deepseek-ai/dsh-client-ui-tool/client'
import css from './FlangeLinkRow.module.css'

/** Which result field a registered tool name carries, and its row copy. */
export interface FlangeLinkSpec {
  readonly field: 'dashboard_url' | 'report_url'
  readonly running: string
  readonly done: string
  readonly button: string
}

/** Per-registration services the plugin injects. */
export interface FlangeLinkInjected {
  readonly spec: FlangeLinkSpec
  /** Open `url` in a Browser tab of the row's Session. */
  readonly openInSidebar: (url: string) => void
}

export type FlangeLinkRowProps = ToolCallViewProps & InjectFace<FlangeLinkInjected>

/** Only the agent's own local dashboard server is opened automatically. */
const LOOPBACK = /^http:\/\/(127\.0\.0\.1|localhost):\d{2,5}\//

function resultText(block: StartedToolCallViewProps['block']): string {
  if (!('kind' in block)) return ''
  return block.content.map(item => item.type === 'text' ? item.text : JSON.stringify(item)).join('\n')
}

/** Read `field` from the tool's JSON result (structured or text); tolerate wrapped output. */
export function resultUrl(text: string, field: string): string | null {
  const candidates: unknown[] = []
  try { candidates.push(JSON.parse(text)) } catch (_notJson) { /* fall through to the pattern */ }
  for (const value of candidates) {
    if (typeof value === 'object' && value !== null) {
      const record = value as Record<string, unknown>
      const direct = record[field] ?? (record.result as Record<string, unknown> | undefined)?.[field]
      if (typeof direct === 'string' && LOOPBACK.test(direct)) return direct
    }
  }
  const found = new RegExp(`"${field}"\\s*:\\s*"([^"]+)"`).exec(text)?.[1]
  return found !== undefined && LOOPBACK.test(found) ? found : null
}

/**
 * Render the compact row and auto-open the link for a call observed live.
 * @param props - tool call phase/block plus the injected spec and opener.
 * @returns the row.
 */
export function FlangeLinkRow(props: FlangeLinkRowProps): ReactNode {
  const { phase, spec, openInSidebar } = props
  const mountedPhase = useRef(phase)
  const opened = useRef(false)
  const settled = phase === 'result'
  const text = settled ? resultText(props.block) : ''
  const failed = settled && 'kind' in props.block && props.block.isError === true
  const url = settled && !failed ? resultUrl(text, spec.field) : null

  useEffect(() => {
    if (url === null || opened.current || mountedPhase.current === 'result') return
    opened.current = true
    openInSidebar(url)
  }, [url, openInSidebar])

  return (
    <div className={css.row}>
      <span className={css.title}>{settled ? spec.done : spec.running}</span>
      {failed ? <span className={css.error}>{text.split('\n')[0]}</span> : null}
      {url !== null ? (
        <button type="button" className={css.button} onClick={() => { openInSidebar(url) }}>{spec.button}</button>
      ) : null}
      {url !== null ? <span className={css.muted}>{url}</span> : null}
      {settled && text !== '' ? (
        <details className={css.details}>
          <summary className={css.muted}>Tool result</summary>
          <pre>{text}</pre>
        </details>
      ) : null}
    </div>
  )
}

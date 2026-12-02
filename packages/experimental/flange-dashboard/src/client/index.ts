/**
 * Browser entry: tool rows for the flange design agent's MCP server (`serverName: flange`).
 * `start_flange_run` opens the live design-test loop dashboard and `finalize_flange_run` opens the
 * final report card, each in a right Sidebar Browser tab of the calling Session.
 */
import type { Context } from '@deepseek-ai/cordis'
import { brandString } from '@deepseek-ai/dsh-brand'
import type {} from '@deepseek-ai/dsh-client-ui-renderer/client'
import type {} from '@deepseek-ai/dsh-client-ui-sidebar-browser/client'
import type {} from '@deepseek-ai/dsh-client-ui-sidebar-right/client'
import type {} from '@deepseek-ai/dsh-client-ui-tool/client'
import type { SessionId } from '@deepseek-ai/dsh-session/types'
import { FlangeLinkRow, type FlangeLinkInjected, type FlangeLinkSpec } from './FlangeLinkRow.tsx'

export { FlangeLinkRow, resultUrl } from './FlangeLinkRow.tsx'
export type { FlangeLinkInjected, FlangeLinkRowProps, FlangeLinkSpec } from './FlangeLinkRow.tsx'

/** Wire tool names (MCP server `flange`) and the link each one carries. */
export const FLANGE_TOOLS: Readonly<Record<string, FlangeLinkSpec>> = {
  'mcp__flange__start_flange_run': {
    field: 'dashboard_url', running: 'Starting flange design run…', done: 'Flange design run started - live test-loop dashboard', button: 'Open dashboard in sidebar',
  },
  'mcp__flange__finalize_flange_run': {
    field: 'report_url', running: 'Finalizing flange design…', done: 'Flange design finalized - report card', button: 'Open report in sidebar',
  },
}

/** Services the rows need. */
export const inject = ['slots', 'sidebarRight']

/**
 * Register one keyed tool view per flange tool.
 * @param ctx - browser plugin context.
 */
export function apply(ctx: Context): void {
  for (const [tool, spec] of Object.entries(FLANGE_TOOLS)) {
    ctx.slots.inject('tool.call.toolview', () => ctx.slots.register({
      name: 'tool.call.toolview',
      key: tool,
      inject: (sessionId: string): FlangeLinkInjected => ({
        spec,
        openInSidebar: (url: string) => { ctx.sidebarRight.openTabIn(brandString<SessionId>(sessionId), 'browser', { params: { url } }) },
      }),
    }, FlangeLinkRow))
  }
}

/**
 * Browser entry: the CadCraft tab type, its iframe body, and the relay that runs the agent's
 * CadCraft requests in the tab of their Session. The relay follows the on-screen Session and every
 * Session with a CadCraft tab open, and opens the tab when a request arrives for a Session without one.
 */
import type { Context } from '@deepseek-ai/cordis'
import remote from '@deepseek-ai/dsh-cadcraft/remote'
import { brandString } from '@deepseek-ai/dsh-brand'
import type {} from '@deepseek-ai/dsh-api-remotes/client'
import type {} from '@deepseek-ai/dsh-api-session-controller/client'
import type {} from '@deepseek-ai/dsh-client-locale/client'
import type {} from '@deepseek-ai/dsh-client-ui-renderer/client'
import type {} from '@deepseek-ai/dsh-client-ui-sidebar-right/client'
import type { SessionId } from '@deepseek-ai/dsh-session/types'
import type {} from '@deepseek-ai/dsh-cadcraft/remote'
import type { CadcraftReply, CadcraftRequest } from '../types.ts'
import { CadcraftArtwork } from './CadcraftArtwork.tsx'
import { CadcraftBody, type CadcraftInjected } from './CadcraftBody.tsx'
import { CadcraftTitle } from './CadcraftTitle.tsx'
import { CadcraftFrames } from './frames.ts'
import { de, en, es, fr, ja, NS, pt, ru, zh } from './locales.ts'

export type { CadcraftBodyProps, CadcraftInjected } from './CadcraftBody.tsx'
export type { CadcraftTitleProps } from './CadcraftTitle.tsx'
export type { CadcraftKey } from './locales.ts'

declare module '@deepseek-ai/dsh-api-session-controller/client' {
  interface SessionReferenceSourceMap {
    /** A CadCraft relay stream, held from its opening until it ends. */
    cadcraft: unknown
  }
}

/** CadCraft tab kind. */
export const CADCRAFT_KIND = 'cadcraft'

/** CadCraft implementation identity and keyed Slot dispatch key. */
export const CADCRAFT_ID = '@deepseek-ai/dsh-cadcraft'

/* jscpd:ignore-start */
// Each app's browser relay is its own: client bundles may not share runtime code across plugins (dsh-client-bundle-purity).
/** Delay before a failed relay stream is opened again. */
const RETRY_MS = 2000

/** Services the plugin needs once its Remote is mounted. */
export const inject = ['remote', 'slots', 'locale', 'sessions', 'sidebarRight', 'sidebarRightTabs']

/**
 * Mount the CadCraft Remote, then the tab type and the relay.
 * @param ctx - browser plugin context.
 * @returns disposer that withdraws the UI before the Remote.
 */
export async function apply(ctx: Context): Promise<() => Promise<void>> {
  const unmountRemote = await ctx.remote.$mount(remote)
  const ui = ctx.inject(['remote.cadcraft', ...inject.slice(1)], registerUi)
  try { await ui } catch (error) { await ui.dispose(); await unmountRemote(); throw error }
  return async () => { await ui.dispose(); await unmountRemote() }
}

function registerUi(ctx: Context): void {
  const t = ctx.locale.bind(NS)
  const frames = new CadcraftFrames()
  ctx.effect(() => ctx.locale.register(NS, { en, zh, ja, es, fr, de, ru, pt }), 'cadcraft: dictionaries')
  ctx.effect(() => ctx.sidebarRightTabs.register({
    id: CADCRAFT_ID, kind: CADCRAFT_KIND, multiple: false, keepMounted: true, priority: 'builtin',
    title: () => t('type.label'),
    guide: [{ id: 'open', order: 60, title: () => t('guide.title'), description: () => t('guide.description'), icon: CadcraftArtwork }],
  }), 'cadcraft: tab type')
  ctx.effect(() => ctx.slots.inject('sidebar.right.pane.tab', () => ctx.slots.register({
    name: 'sidebar.right.pane.tab', key: CADCRAFT_ID, locale: NS,
    inject: (sessionId: string): CadcraftInjected => ({ attach: iframe => frames.attach(brandString<SessionId>(sessionId), iframe) }),
  }, CadcraftBody)), 'cadcraft: tab body')
  ctx.effect(() => ctx.slots.inject('sidebar.right.pane.tab.title', () => ctx.slots.register({
    name: 'sidebar.right.pane.tab.title', key: CADCRAFT_ID,
  }, CadcraftTitle)), 'cadcraft: tab title')
  ctx.effect(() => followSessions(ctx, frames), 'cadcraft: relay')
}

/** The Sessions to relay for: the one on screen and every one with a CadCraft tab open. */
function wantedSessions(ctx: Context): Set<SessionId> {
  const wanted = new Set<SessionId>()
  const mounted = ctx.sidebarRight.mounted.getSnapshot()
  if (mounted !== undefined) wanted.add(mounted)
  for (const tab of ctx.sidebarRight.openTabs.getSnapshot()) if (tab.kind === CADCRAFT_KIND) wanted.add(tab.sessionId)
  return wanted
}

function followSessions(ctx: Context, frames: CadcraftFrames): () => void {
  const streams = new Map<SessionId, AbortController>()
  const reconcile = () => {
    const wanted = wantedSessions(ctx)
    for (const [sessionId, controller] of streams) {
      if (!wanted.has(sessionId)) { controller.abort(); streams.delete(sessionId) }
    }
    for (const sessionId of wanted) {
      if (streams.has(sessionId)) continue
      const controller = new AbortController()
      streams.set(sessionId, controller)
      void relay(ctx, frames, sessionId, controller.signal)
    }
  }
  const unsubscribe = [ctx.sidebarRight.mounted.subscribe(reconcile), ctx.sidebarRight.openTabs.subscribe(reconcile)]
  reconcile()
  return () => {
    for (const stop of unsubscribe) stop()
    for (const controller of streams.values()) controller.abort()
    streams.clear()
  }
}

/** Follow one Session's request stream until `signal` aborts, opening it again after a failure. */
async function relay(ctx: Context, frames: CadcraftFrames, sessionId: SessionId, signal: AbortSignal): Promise<void> {
  const stopped = () => signal.aborted
  while (!stopped()) {
    const reference = ctx.sessions.retain(sessionId, { source: 'cadcraft', signal })
    try {
      const state = (await reference.ready).session.getSnapshot()
      if (state.openState !== 'open') return
      for await (const request of ctx.remote.cadcraft.follow(sessionId, signal)) {
        await answer(ctx, frames, sessionId, request, signal)
      }
    } catch (error) {
      if (stopped()) return
      console.warn(`cadcraft: relay for Session ${sessionId} failed; reopening`, error)
    } finally {
      reference.release()
    }
    await new Promise(resolve => setTimeout(resolve, RETRY_MS))
  }
}

async function answer(
  ctx: Context, frames: CadcraftFrames, sessionId: SessionId, request: CadcraftRequest, signal: AbortSignal,
): Promise<void> {
  const open = ctx.sidebarRight.openTabs.getSnapshot().some(tab => tab.sessionId === sessionId && tab.kind === CADCRAFT_KIND)
  if (!open) ctx.sidebarRight.openTabIn(sessionId, CADCRAFT_KIND)
  let reply: CadcraftReply
  try {
    const wait = AbortSignal.any([signal, AbortSignal.timeout(request.timeoutMs)])
    const target = await frames.ready(sessionId, wait)
    reply = { requestId: request.requestId, ok: true, result: await frames.run(target, request) }
  } catch (error) {
    if (signal.aborted) return
    reply = { requestId: request.requestId, ok: false, error: error instanceof Error ? error.message : String(error) }
  }
  const result = await ctx.remote.cadcraft.resolve(sessionId, reply, signal)
  if (!result.ok && result.error.code !== 'cadcraft/unknown-request') console.warn('cadcraft: reply was not delivered', result.error)
}
/* jscpd:ignore-end */

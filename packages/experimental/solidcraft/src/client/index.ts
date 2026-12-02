/**
 * Browser entry: the SolidCraft tab type, its iframe body, and the relay that runs the agent's
 * SolidCraft requests in the tab of their Session. The relay follows the on-screen Session and every
 * Session with a SolidCraft tab open, and opens the tab when a request arrives for a Session without one.
 */
import type { Context } from '@deepseek-ai/cordis'
import remote from '@deepseek-ai/dsh-solidcraft/remote'
import { brandString } from '@deepseek-ai/dsh-brand'
import type {} from '@deepseek-ai/dsh-api-remotes/client'
import type {} from '@deepseek-ai/dsh-api-session-controller/client'
import type {} from '@deepseek-ai/dsh-client-locale/client'
import type {} from '@deepseek-ai/dsh-client-ui-renderer/client'
import type {} from '@deepseek-ai/dsh-client-ui-sidebar-right/client'
import type { SessionId } from '@deepseek-ai/dsh-session/types'
import type {} from '@deepseek-ai/dsh-solidcraft/remote'
import type { SolidcraftReply, SolidcraftRequest } from '../types.ts'
import { SolidcraftArtwork } from './SolidcraftArtwork.tsx'
import { SolidcraftBody, type SolidcraftInjected } from './SolidcraftBody.tsx'
import { SolidcraftTitle } from './SolidcraftTitle.tsx'
import { SolidcraftFrames } from './frames.ts'
import { de, en, es, fr, ja, NS, pt, ru, zh } from './locales.ts'

export type { SolidcraftBodyProps, SolidcraftInjected } from './SolidcraftBody.tsx'
export type { SolidcraftTitleProps } from './SolidcraftTitle.tsx'
export type { SolidcraftKey } from './locales.ts'

declare module '@deepseek-ai/dsh-api-session-controller/client' {
  interface SessionReferenceSourceMap {
    /** A SolidCraft relay stream, held from its opening until it ends. */
    solidcraft: unknown
  }
}

/** SolidCraft tab kind. */
export const SOLIDCRAFT_KIND = 'solidcraft'

/** SolidCraft implementation identity and keyed Slot dispatch key. */
export const SOLIDCRAFT_ID = '@deepseek-ai/dsh-solidcraft'

/* jscpd:ignore-start */
// Each app's browser relay is its own: client bundles may not share runtime code across plugins (dsh-client-bundle-purity).
/** Delay before a failed relay stream is opened again. */
const RETRY_MS = 2000

/** Services the plugin needs once its Remote is mounted. */
export const inject = ['remote', 'slots', 'locale', 'sessions', 'sidebarRight', 'sidebarRightTabs']

/**
 * Mount the SolidCraft Remote, then the tab type and the relay.
 * @param ctx - browser plugin context.
 * @returns disposer that withdraws the UI before the Remote.
 */
export async function apply(ctx: Context): Promise<() => Promise<void>> {
  const unmountRemote = await ctx.remote.$mount(remote)
  const ui = ctx.inject(['remote.solidcraft', ...inject.slice(1)], registerUi)
  try { await ui } catch (error) { await ui.dispose(); await unmountRemote(); throw error }
  return async () => { await ui.dispose(); await unmountRemote() }
}

function registerUi(ctx: Context): void {
  const t = ctx.locale.bind(NS)
  const frames = new SolidcraftFrames()
  ctx.effect(() => ctx.locale.register(NS, { en, zh, ja, es, fr, de, ru, pt }), 'solidcraft: dictionaries')
  ctx.effect(() => ctx.sidebarRightTabs.register({
    id: SOLIDCRAFT_ID, kind: SOLIDCRAFT_KIND, multiple: false, keepMounted: true, priority: 'builtin',
    title: () => t('type.label'),
    guide: [{ id: 'open', order: 61, title: () => t('guide.title'), description: () => t('guide.description'), icon: SolidcraftArtwork }],
  }), 'solidcraft: tab type')
  ctx.effect(() => ctx.slots.inject('sidebar.right.pane.tab', () => ctx.slots.register({
    name: 'sidebar.right.pane.tab', key: SOLIDCRAFT_ID, locale: NS,
    inject: (sessionId: string): SolidcraftInjected => ({
      attach: (iframe, hooks) => frames.attach(brandString<SessionId>(sessionId), iframe, hooks),
    }),
  }, SolidcraftBody)), 'solidcraft: tab body')
  ctx.effect(() => ctx.slots.inject('sidebar.right.pane.tab.title', () => ctx.slots.register({
    name: 'sidebar.right.pane.tab.title', key: SOLIDCRAFT_ID,
  }, SolidcraftTitle)), 'solidcraft: tab title')
  ctx.effect(() => followSessions(ctx, frames), 'solidcraft: relay')
}

/** The Sessions to relay for: the one on screen and every one with a SolidCraft tab open. */
function wantedSessions(ctx: Context): Set<SessionId> {
  const wanted = new Set<SessionId>()
  const mounted = ctx.sidebarRight.mounted.getSnapshot()
  if (mounted !== undefined) wanted.add(mounted)
  for (const tab of ctx.sidebarRight.openTabs.getSnapshot()) if (tab.kind === SOLIDCRAFT_KIND) wanted.add(tab.sessionId)
  return wanted
}

function followSessions(ctx: Context, frames: SolidcraftFrames): () => void {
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
async function relay(ctx: Context, frames: SolidcraftFrames, sessionId: SessionId, signal: AbortSignal): Promise<void> {
  const stopped = () => signal.aborted
  while (!stopped()) {
    const reference = ctx.sessions.retain(sessionId, { source: 'solidcraft', signal })
    try {
      const state = (await reference.ready).session.getSnapshot()
      if (state.openState !== 'open') return
      for await (const request of ctx.remote.solidcraft.follow(sessionId, signal)) {
        await answer(ctx, frames, sessionId, request, signal)
      }
    } catch (error) {
      if (stopped()) return
      console.warn(`solidcraft: relay for Session ${sessionId} failed; reopening`, error)
    } finally {
      reference.release()
    }
    await new Promise(resolve => setTimeout(resolve, RETRY_MS))
  }
}

async function answer(
  ctx: Context, frames: SolidcraftFrames, sessionId: SessionId, request: SolidcraftRequest, signal: AbortSignal,
): Promise<void> {
  const open = ctx.sidebarRight.openTabs.getSnapshot().some(tab => tab.sessionId === sessionId && tab.kind === SOLIDCRAFT_KIND)
  const focusTab = !open || (request.method === 'engine.execute'
    && (request.params.command === 'file.new' || request.params.command === 'sketch.insert_dxf'))
  if (focusTab) ctx.sidebarRight.openTabIn(sessionId, SOLIDCRAFT_KIND)
  let reply: SolidcraftReply
  try {
    const wait = AbortSignal.any([signal, AbortSignal.timeout(request.timeoutMs)])
    const target = await frames.ready(sessionId, wait)
    reply = { requestId: request.requestId, ok: true, result: await frames.run(target, request) }
  } catch (error) {
    if (signal.aborted) return
    reply = { requestId: request.requestId, ok: false, error: error instanceof Error ? error.message : String(error) }
  }
  const result = await ctx.remote.solidcraft.resolve(sessionId, reply, signal)
  if (!result.ok && result.error.code !== 'solidcraft/unknown-request') console.warn('solidcraft: reply was not delivered', result.error)
}
/* jscpd:ignore-end */

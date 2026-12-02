/** The CadCraft iframes of mounted tabs, one per Session, and their readiness. */
import type { SessionId } from '@deepseek-ai/dsh-session/types'
import type { JsonValue } from '@deepseek-ai/dsh-util-values'
import type { CadcraftRequest } from '../types.ts'

/** The page API every CadCraft web build installs as `window.cadcraft`. */
export interface CadcraftPageApi {
  request(method: string, params: { readonly [key: string]: JsonValue }): Promise<JsonValue>
}

/** UI state applied when CadCraft starts in a tab: the canvas, toolbar, and command line fit a narrow column. */
export const COMPACT_UI = { showPalettes: false, showToolsets: false, showViewcube: false } as const

interface Frame {
  readonly iframe: HTMLIFrameElement
  ready: boolean
}

/**
 * Tracks the CadCraft iframe of each Session's tab. A frame is ready after it posts
 * `cadcraft:ready` from this origin and its `window.cadcraft` exists; a reload makes it wait again.
 */
export class CadcraftFrames {
  private readonly frames = new Map<SessionId, Frame>()
  private readonly waiters = new Map<SessionId, Set<() => void>>()

  /**
   * Register the iframe a Session's tab mounted.
   * @param sessionId - the tab's Session.
   * @param iframe - the CadCraft iframe.
   * @returns disposer that forgets the iframe.
   */
  attach(sessionId: SessionId, iframe: HTMLIFrameElement): () => void {
    const frame: Frame = { iframe, ready: false }
    this.frames.set(sessionId, frame)
    const onMessage = (event: MessageEvent<unknown>) => {
      if (event.origin !== location.origin || event.source !== iframe.contentWindow) return
      const type = typeof event.data === 'object' && event.data !== null ? (event.data as { type?: unknown }).type : undefined
      if (type !== 'cadcraft:ready') return
      void this.prepare(iframe).then(() => {
        frame.ready = true
        this.notify(sessionId)
      }, (error: unknown) => { console.error('cadcraft: the CadCraft tab could not start a drawing', error) })
    }
    const onLoad = () => { frame.ready = false }
    window.addEventListener('message', onMessage)
    iframe.addEventListener('load', onLoad)
    return () => {
      window.removeEventListener('message', onMessage)
      iframe.removeEventListener('load', onLoad)
      if (this.frames.get(sessionId) === frame) this.frames.delete(sessionId)
    }
  }

  /* jscpd:ignore-start */
  /**
   * Wait until the Session's CadCraft frame is ready.
   * @param sessionId - the Session.
   * @param signal - ends the wait.
   * @returns the frame's window.
   */
  async ready(sessionId: SessionId, signal: AbortSignal): Promise<Window> {
    while (true) {
      signal.throwIfAborted()
      const frame = this.frames.get(sessionId)
      const target = frame?.ready === true ? frame.iframe.contentWindow : null
      if (target !== null && pageApi(target) !== undefined) return target
      const { promise, resolve } = Promise.withResolvers<void>()
      const set = this.waiters.get(sessionId) ?? new Set()
      set.add(resolve)
      this.waiters.set(sessionId, set)
      const onAbort = () => { resolve() }
      signal.addEventListener('abort', onAbort, { once: true })
      try { await promise } finally {
        set.delete(resolve)
        signal.removeEventListener('abort', onAbort)
      }
    }
  }
  /* jscpd:ignore-end */

  /**
   * Run one request in a ready frame.
   * @param target - the frame's window.
   * @param request - the Host's request.
   * @returns CadCraft's result.
   */
  async run(target: Window, request: CadcraftRequest): Promise<JsonValue> {
    if (request.method === 'host.open') {
      const { name, data } = request.params
      if (typeof name !== 'string' || typeof data !== 'string') throw new Error('host.open needs name and data')
      const bytes = Uint8Array.from(atob(data), char => char.charCodeAt(0))
      target.postMessage({ type: 'cadcraft:open', name, bytes }, location.origin)
      return null
    }
    const api = pageApi(target)
    if (api === undefined) throw new Error('CadCraft is not running in this tab')
    return await api.request(request.method, request.params)
  }

  private notify(sessionId: SessionId): void {
    for (const resolve of this.waiters.get(sessionId) ?? []) resolve()
  }

  /** Compact the UI and make sure a drawing is open: in host mode CadCraft starts on its Start tab. */
  private async prepare(iframe: HTMLIFrameElement): Promise<void> {
    const api = iframe.contentWindow === null ? undefined : pageApi(iframe.contentWindow)
    if (api === undefined) throw new Error('CadCraft posted ready without window.cadcraft')
    await api.request('ui.set', COMPACT_UI)
    try {
      await api.request('drawing.inspect', {})
    } catch (_noDrawing) {
      // `drawing.inspect` refuses only while no drawing is open; start one so commands have a target.
      await api.request('engine.execute', { command: 'new', params: {} })
    }
  }
}

function pageApi(target: Window): CadcraftPageApi | undefined {
  const api = (target as Window & { cadcraft?: CadcraftPageApi }).cadcraft
  return typeof api?.request === 'function' ? api : undefined
}

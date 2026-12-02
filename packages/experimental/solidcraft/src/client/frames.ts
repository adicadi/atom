/** The SolidCraft iframes of mounted tabs, one per Session, and their readiness. */
import type { SessionId } from '@deepseek-ai/dsh-session/types'
import type { JsonValue } from '@deepseek-ai/dsh-util-values'
import type { SolidcraftRequest } from '../types.ts'

/** The page API every SolidCraft web build installs as `window.solidcraft`. */
export interface SolidcraftPageApi {
  request(method: string, params: { readonly [key: string]: JsonValue }): Promise<JsonValue>
}

/** How often a starting frame is checked for readiness, in milliseconds. */
const POLL_MS = 250

interface Frame {
  readonly iframe: HTMLIFrameElement
  /** The window that passed readiness and `prepare`; a reload replaces the document and clears it. */
  ready: Document | undefined
}

/**
 * Tracks the SolidCraft iframe of each Session's tab. SolidCraft posts no ready message, so a frame
 * is ready once its document has `window.solidcraft` and no `#solidcraft_loading` element, and a
 * design is open; a reload makes it wait again.
 */
export class SolidcraftFrames {
  private readonly frames = new Map<SessionId, Frame>()

  /**
   * Register the iframe a Session's tab mounted.
   * @param sessionId - the tab's Session.
   * @param iframe - the SolidCraft iframe.
   * @returns disposer that forgets the iframe.
   */
  attach(sessionId: SessionId, iframe: HTMLIFrameElement): () => void {
    const frame: Frame = { iframe, ready: undefined }
    this.frames.set(sessionId, frame)
    return () => {
      if (this.frames.get(sessionId) === frame) this.frames.delete(sessionId)
    }
  }

  /* jscpd:ignore-start */
  /**
   * Wait until the Session's SolidCraft frame is ready, preparing it the first time.
   * @param sessionId - the Session.
   * @param signal - ends the wait.
   * @returns the frame's window.
   */
  async ready(sessionId: SessionId, signal: AbortSignal): Promise<Window> {
    while (true) {
      signal.throwIfAborted()
      const frame = this.frames.get(sessionId)
      const target = frame?.iframe.contentWindow ?? null
      const document = frame?.iframe.contentDocument ?? null
      const api = target === null ? undefined : pageApi(target)
      if (frame !== undefined && target !== null && document !== null && api !== undefined
        && document.getElementById('solidcraft_loading') === null) {
        if (frame.ready !== document) {
          await prepare(api)
          frame.ready = document
        }
        return target
      }
      await new Promise<void>((resolve) => {
        const timer = setTimeout(resolve, POLL_MS)
        signal.addEventListener('abort', () => { clearTimeout(timer); resolve() }, { once: true })
      })
    }
  }
  /* jscpd:ignore-end */

  /**
   * Run one request in a ready frame.
   * @param target - the frame's window.
   * @param request - the Host's request.
   * @returns SolidCraft's result.
   */
  async run(target: Window, request: SolidcraftRequest): Promise<JsonValue> {
    const api = pageApi(target)
    if (api === undefined) throw new Error('SolidCraft is not running in this tab')
    return await api.request(request.method, request.params)
  }
}

/** Make sure a design is open: the editing embed has no start page, but a reload can leave none. */
async function prepare(api: SolidcraftPageApi): Promise<void> {
  try {
    await api.request('document.inspect', { measure: false })
  } catch (_noDesign) {
    // `document.inspect` refuses only while no design is open; start one so commands have a target.
    await api.request('engine.execute', { command: 'file.new', params: {} })
  }
}

function pageApi(target: Window): SolidcraftPageApi | undefined {
  const api = (target as Window & { solidcraft?: SolidcraftPageApi }).solidcraft
  return typeof api?.request === 'function' ? api : undefined
}

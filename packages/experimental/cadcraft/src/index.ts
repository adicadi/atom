/**
 * Host side of the CadCraft tab: serves the pinned CadCraft web build, registers CadCraft's tool
 * set, and relays each tool call to the CadCraft tab of the calling Agent's Session, where it runs
 * against the live drawing. The drawing lives only in that tab; this service holds no drawing state.
 * @module @deepseek-ai/dsh-cadcraft
 */
import type { Context } from '@deepseek-ai/cordis'
import z from '@deepseek-ai/schemastery'
import type { Agent } from '@deepseek-ai/dsh-agent'
import { CraftRelay, pinnedWebBuild, serveWebBuild, type JsonObject } from '@deepseek-ai/dsh-craft-embed'
import type { Session } from '@deepseek-ai/dsh-session'
import { Remote, RemoteError, TypertRemoteService } from '@deepseek-ai/dsh-typert-protocol'
import type { JsonValue } from '@deepseek-ai/dsh-util-values'
import { cadcraftTools } from './tools.ts'
import type { CadcraftReply, CadcraftRequest, CadcraftRequestId } from './types.ts'

export type * from './types.ts'
export { CadcraftError, CADCRAFT_TOOL_NAMES } from './tools.ts'

/** Path the CadCraft web build is served under; the tab loads `cadcraft/app/index.html` relative to the app. */
export const CADCRAFT_APP_PATH = '/cadcraft/app'

/** Deployment configuration. */
export interface Config {
  /** Directory this plugin owns; the downloaded web build is unpacked under it. */
  dataRoot: string
  /** An already-unpacked CadCraft web build (the directory holding `index.html`); skips the download. */
  webBuildDirectory?: string
  /** How long one tool call waits for the tab to answer, in milliseconds; the first call includes CadCraft's startup. */
  requestTimeoutMs: number
  /** Largest drawing, in bytes, that `cadcraft_open` reads or `cadcraft_save` writes. */
  maxDrawingBytes: number
}

declare module '@deepseek-ai/cordis' {
  interface Context {
    /** Relay between CadCraft tools and the CadCraft tabs that run them. */
    cadcraft: CadcraftBridge
  }
}

/**
 * Relays CadCraft tool calls to the Session's newest CadCraft tab. Each request goes to one tab
 * only, is never resent, and fails when that tab disconnects, when the call is cancelled, or after
 * `requestTimeoutMs`; a reply that arrives later is refused.
 */
export default class CadcraftBridge extends TypertRemoteService {
  static inject = ['tools', 'webServer', 'fs', 'workingDirectory', 'typert']

  /* jscpd:ignore-start */
  // Each app's Remote service must live in its own Loader entry package; the shared logic is in CraftRelay.
  static Config: z<Config> = z.object({
    dataRoot: z.string().min(1).required(),
    webBuildDirectory: z.string().min(1),
    requestTimeoutMs: z.natural().min(1000).default(60_000),
    maxDrawingBytes: z.natural().min(1).default(64 * 1024 * 1024),
  })

  private readonly relay: CraftRelay<CadcraftRequestId>

  constructor(ctx: Context, config: Config) {
    super(ctx, 'cadcraft', { namespace: 'cadcraft' })
    this.relay = new CraftRelay({ app: 'CadCraft', code: 'CADCRAFT', document: 'drawing', timeoutMs: config.requestTimeoutMs })
    const call = (agent: Agent, method: string, params: JsonObject, signal: AbortSignal) => this.request(agent, method, params, signal)
    for (const tool of cadcraftTools(ctx, call, { maxDrawingBytes: config.maxDrawingBytes })) {
      ctx.effect(() => ctx.tools.register(tool), `cadcraft: tool ${tool.name}`)
    }
    const root = pinnedWebBuild('CadCraft', config, new URL('../runtime/asset.json', import.meta.url))
    ctx.effect(() => serveWebBuild(ctx, { app: 'CadCraft', path: CADCRAFT_APP_PATH, root }), 'cadcraft: web build route')
    ctx.effect(() => () => { this.relay.dispose() }, 'cadcraft: pending requests')
  }

  /**
   * Run one CadCraft control method in the newest CadCraft tab following the Agent's Session.
   * @param agent - the calling Agent.
   * @param method - control method, or `host.open`.
   * @param params - its parameters.
   * @param signal - cancels the wait; CadCraft may already have run the call.
   * @returns CadCraft's result.
   * @throws ToolContextUnavailableError when no GUI shows the Session; CadcraftError when the tab fails, disconnects, or times out.
   */
  async request(agent: Agent, method: string, params: JsonObject, signal: AbortSignal): Promise<JsonValue> {
    return await this.relay.request(agent, method, params, signal)
  }

  /**
   * Stream the CadCraft requests of one Session to its tab. A newer stream for the same Session takes
   * over new requests; requests already sent to this stream fail when it ends.
   * @param session - the Session whose tab follows.
   * @param signal - ends the stream.
   * @returns the requests, in dispatch order.
   */
  @Remote({ mode: 'stream' })
  async *follow(session: Session, signal: AbortSignal): AsyncIterable<CadcraftRequest> {
    yield* this.relay.follow(session.id, signal)
  }

  /**
   * Settle one pending request with the tab's reply.
   * @param session - the Session the request belongs to.
   * @param reply - CadCraft's result or error for that request.
   * @param signal - Remote cancellation.
   * @returns when the waiting tool call has its answer.
   * @throws RemoteError `cadcraft/unknown-request` when nothing in this Session waits for that request id.
   */
  @Remote
  // oxlint-disable-next-line typescript/require-await -- async keeps a refused reply a rejection, as Remote callers expect
  async resolve(session: Session, reply: CadcraftReply, signal: AbortSignal): Promise<void> {
    signal.throwIfAborted()
    if (!this.relay.resolve(session.id, reply)) {
      throw new RemoteError('cadcraft/unknown-request', 'No CadCraft request with that id is waiting in this Session', { requestId: reply.requestId })
    }
  }
  /* jscpd:ignore-end */
}

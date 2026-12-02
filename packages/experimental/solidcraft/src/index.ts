/**
 * Host side of the SolidCraft tab: serves the SolidCraft web build, registers SolidCraft's tool set,
 * and relays each tool call to the SolidCraft tab of the calling Agent's Session, where it runs
 * against the live design. The design lives only in that tab; this service holds no design state.
 * @module @deepseek-ai/dsh-solidcraft
 */
import { Buffer } from 'node:buffer'
import type { Context } from '@deepseek-ai/cordis'
import z from '@deepseek-ai/schemastery'
import type { Agent } from '@deepseek-ai/dsh-agent'
import type {} from '@deepseek-ai/dsh-cadcraft'
import { base64Field, CraftRelay, pinnedWebBuild, serveWebBuild, type JsonObject } from '@deepseek-ai/dsh-craft-embed'
import type { Session } from '@deepseek-ai/dsh-session'
import { Remote, RemoteError, TypertRemoteService } from '@deepseek-ai/dsh-typert-protocol'
import type { JsonValue } from '@deepseek-ai/dsh-util-values'
import { insertCadcraftDrawingTool, solidcraftTools } from './tools.ts'
import type { SolidcraftReply, SolidcraftRequest, SolidcraftRequestId } from './types.ts'

export type * from './types.ts'
export { findCommands, SOLIDCRAFT_TOOL_NAMES } from './tools.ts'

/** Path the SolidCraft web build is served under; the tab loads `solidcraft/app/index.html` relative to the app. */
export const SOLIDCRAFT_APP_PATH = '/solidcraft/app'

/** Deployment configuration. */
export interface Config {
  /** Directory this plugin owns; a downloaded web build is unpacked under it. */
  dataRoot: string
  /**
   * An unpacked SolidCraft web build with the `file.read` and `file.write` control methods (the directory holding
   * `index.html`); skips the download. Without those methods screenshots, export, and model import fail.
   */
  webBuildDirectory?: string
  /** How long one tool call waits for the tab to answer, in milliseconds; the first call includes SolidCraft's startup. */
  requestTimeoutMs: number
  /** Largest design or model file, in bytes, that the file tools read or write. */
  maxModelBytes: number
}

declare module '@deepseek-ai/cordis' {
  interface Context {
    /** Relay between SolidCraft tools and the SolidCraft tabs that run them. */
    solidcraft: SolidcraftBridge
  }
}

/**
 * Relays SolidCraft tool calls to the Session's newest SolidCraft tab. Each request goes to one tab
 * only, is never resent, and fails when that tab disconnects, when the call is cancelled, or after
 * `requestTimeoutMs`; a reply that arrives later is refused.
 */
export default class SolidcraftBridge extends TypertRemoteService {
  static inject = ['tools', 'webServer', 'fs', 'workingDirectory', 'typert']

  /* jscpd:ignore-start */
  // Each app's Remote service must live in its own Loader entry package; the shared logic is in CraftRelay.
  static Config: z<Config> = z.object({
    dataRoot: z.string().min(1).required(),
    webBuildDirectory: z.string().min(1),
    requestTimeoutMs: z.natural().min(1000).default(120_000),
    maxModelBytes: z.natural().min(1).default(256 * 1024 * 1024),
  })

  private readonly relay: CraftRelay<SolidcraftRequestId>

  constructor(ctx: Context, config: Config) {
    super(ctx, 'solidcraft', { namespace: 'solidcraft' })
    this.relay = new CraftRelay({ app: 'SolidCraft', code: 'SOLIDCRAFT', document: 'design', timeoutMs: config.requestTimeoutMs })
    const call = (agent: Agent, method: string, params: JsonObject, signal: AbortSignal) => this.request(agent, method, params, signal)
    for (const tool of solidcraftTools(ctx, call, { maxModelBytes: config.maxModelBytes })) {
      ctx.effect(() => ctx.tools.register(tool), `solidcraft: tool ${tool.name}`)
    }
    ctx.inject(['cadcraft'], (scope) => {
      const dxf = async (agent: Agent, signal: AbortSignal) => {
        const result = await scope.cadcraft.request(agent, 'engine.execute', { command: 'document.bytes', params: {} }, signal)
        return Buffer.from(base64Field(result, 'data'), 'base64').toString('utf8')
      }
      scope.effect(() => scope.tools.register(insertCadcraftDrawingTool(call, dxf)), 'solidcraft: CadCraft drawing tool')
    })
    const root = pinnedWebBuild('SolidCraft', config, new URL('../runtime/asset.json', import.meta.url))
    ctx.effect(() => serveWebBuild(ctx, { app: 'SolidCraft', path: SOLIDCRAFT_APP_PATH, root }), 'solidcraft: web build route')
    ctx.effect(() => () => { this.relay.dispose() }, 'solidcraft: pending requests')
  }

  /**
   * Run one SolidCraft control method in the newest SolidCraft tab following the Agent's Session.
   * @param agent - the calling Agent.
   * @param method - control method.
   * @param params - its parameters.
   * @param signal - cancels the wait; SolidCraft may already have run the call.
   * @returns SolidCraft's result.
   */
  async request(agent: Agent, method: string, params: JsonObject, signal: AbortSignal): Promise<JsonValue> {
    return await this.relay.request(agent, method, params, signal)
  }

  /**
   * Stream the SolidCraft requests of one Session to its tab. A newer stream for the same Session takes
   * over new requests; requests already sent to this stream fail when it ends.
   * @param session - the Session whose tab follows.
   * @param signal - ends the stream.
   * @returns the requests, in dispatch order.
   */
  @Remote({ mode: 'stream' })
  async *follow(session: Session, signal: AbortSignal): AsyncIterable<SolidcraftRequest> {
    yield* this.relay.follow(session.id, signal)
  }

  /**
   * Settle one pending request with the tab's reply.
   * @param session - the Session the request belongs to.
   * @param reply - SolidCraft's result or error for that request.
   * @param signal - Remote cancellation.
   * @returns when the waiting tool call has its answer.
   * @throws RemoteError `solidcraft/unknown-request` when nothing in this Session waits for that request id.
   */
  @Remote
  // oxlint-disable-next-line typescript/require-await -- async keeps a refused reply a rejection, as Remote callers expect
  async resolve(session: Session, reply: SolidcraftReply, signal: AbortSignal): Promise<void> {
    signal.throwIfAborted()
    if (!this.relay.resolve(session.id, reply)) {
      throw new RemoteError('solidcraft/unknown-request', 'No SolidCraft request with that id is waiting in this Session', { requestId: reply.requestId })
    }
  }
  /* jscpd:ignore-end */
}

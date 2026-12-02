/**
 * Host side of the CadCraft tab: serves the pinned CadCraft web build, registers CadCraft's tool
 * set, and relays each tool call to the CadCraft tab of the calling Agent's Session, where it runs
 * against the live drawing. The drawing lives only in that tab; this service holds no drawing state.
 * @module @deepseek-ai/dsh-cadcraft
 */
import { randomUUID } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { addAbortListener } from 'node:events'
import type { Context } from '@deepseek-ai/cordis'
import z from '@deepseek-ai/schemastery'
import { brandString } from '@deepseek-ai/dsh-brand'
import type { Agent } from '@deepseek-ai/dsh-agent'
import type {} from '@deepseek-ai/dsh-host-webserver'
import type { Session, SessionId } from '@deepseek-ai/dsh-session'
import { ToolContextUnavailableError } from '@deepseek-ai/dsh-tools'
import { Remote, RemoteError, TypertRemoteService } from '@deepseek-ai/dsh-typert-protocol'
import type { JsonValue } from '@deepseek-ai/dsh-util-values'
import { CadcraftError, cadcraftTools, type JsonObject } from './tools.ts'
import type { CadcraftReply, CadcraftRequest, CadcraftRequestId } from './types.ts'
import { ensureWebBuild, type CadcraftWebAsset } from './web-build.ts'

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

/** One open `follow` stream: a CadCraft tab ready to run this Session's requests. */
class Follower {
  private readonly queue: CadcraftRequest[] = []
  private wake: (() => void) | undefined

  push(request: CadcraftRequest): void {
    this.queue.push(request)
    this.wake?.()
  }

  /**
   * Wait for the next request.
   * @param signal - ends the wait.
   * @returns the request, or undefined once `signal` aborts.
   */
  async take(signal: AbortSignal): Promise<CadcraftRequest | undefined> {
    while (this.queue.length === 0) {
      if (signal.aborted) return undefined
      const { promise, resolve } = Promise.withResolvers<void>()
      this.wake = resolve
      using _listener = addAbortListener(signal, () => { resolve() })
      await promise
      this.wake = undefined
    }
    return this.queue.shift()
  }
}

/** A dispatched request waiting for its reply. */
interface Pending {
  readonly sessionId: SessionId
  readonly follower: Follower
  resolve(result: JsonValue): void
  reject(error: Error): void
}

/**
 * Relays CadCraft tool calls to the Session's newest CadCraft tab. Each request goes to one tab
 * only, is never resent, and fails when that tab disconnects, when the call is cancelled, or after
 * `requestTimeoutMs`; a reply that arrives later is refused.
 */
export default class CadcraftBridge extends TypertRemoteService {
  static inject = ['tools', 'webServer', 'fs', 'workingDirectory', 'typert']

  static Config: z<Config> = z.object({
    dataRoot: z.string().min(1).required(),
    webBuildDirectory: z.string().min(1),
    requestTimeoutMs: z.natural().min(1000).default(60_000),
    maxDrawingBytes: z.natural().min(1).default(64 * 1024 * 1024),
  })

  private readonly followers = new Map<SessionId, Follower[]>()
  private readonly pending = new Map<CadcraftRequestId, Pending>()
  private build: Promise<string> | undefined

  constructor(ctx: Context, private readonly config: Config) {
    super(ctx, 'cadcraft', { namespace: 'cadcraft' })
    const call = (agent: Agent, method: string, params: JsonObject, signal: AbortSignal) => this.request(agent, method, params, signal)
    for (const tool of cadcraftTools(ctx, call, { maxDrawingBytes: config.maxDrawingBytes })) {
      ctx.effect(() => ctx.tools.register(tool), `cadcraft: tool ${tool.name}`)
    }
    ctx.effect(() => this.serveWebBuild(), 'cadcraft: web build route')
    ctx.effect(() => () => {
      for (const pending of this.pending.values()) pending.reject(new CadcraftError('CADCRAFT_DISCONNECTED', 'CadCraft was unloaded'))
      this.pending.clear()
    }, 'cadcraft: pending requests')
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
    signal.throwIfAborted()
    const sessionId = agent.session.id
    const follower = this.followers.get(sessionId)?.at(-1)
    if (follower === undefined) {
      throw new ToolContextUnavailableError('CadCraft runs in the harness GUI: open this Session in the GUI (Web or Desktop) and call the tool again')
    }
    const requestId = brandString<CadcraftRequestId>(randomUUID())
    const { promise, resolve, reject } = Promise.withResolvers<JsonValue>()
    this.pending.set(requestId, { sessionId, follower, resolve, reject })
    const timer = setTimeout(() => {
      reject(new CadcraftError('CADCRAFT_TIMEOUT', `CadCraft did not answer ${method} within ${this.config.requestTimeoutMs} ms; check the CadCraft tab, then inspect the drawing before retrying`))
    }, this.config.requestTimeoutMs)
    using _listener = addAbortListener(signal, () => { reject(signal.reason) })
    try {
      follower.push({ requestId, method, params, timeoutMs: this.config.requestTimeoutMs })
      return await promise
    } finally {
      clearTimeout(timer)
      this.pending.delete(requestId)
    }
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
    const follower = new Follower()
    const list = this.followers.get(session.id) ?? []
    this.followers.set(session.id, [...list, follower])
    try {
      while (true) {
        const request = await follower.take(signal)
        if (request === undefined) return
        yield request
      }
    } finally {
      const remaining = (this.followers.get(session.id) ?? []).filter(entry => entry !== follower)
      if (remaining.length === 0) this.followers.delete(session.id)
      else this.followers.set(session.id, remaining)
      for (const pending of this.pending.values()) {
        if (pending.follower === follower) pending.reject(new CadcraftError('CADCRAFT_DISCONNECTED', 'The CadCraft tab disconnected before answering; inspect the drawing before retrying'))
      }
    }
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
  async resolve(session: Session, reply: CadcraftReply, signal: AbortSignal): Promise<void> {
    signal.throwIfAborted()
    const pending = this.pending.get(reply.requestId)
    if (pending === undefined || pending.sessionId !== session.id) {
      throw new RemoteError('cadcraft/unknown-request', 'No CadCraft request with that id is waiting in this Session', { requestId: reply.requestId })
    }
    if (reply.ok) pending.resolve(reply.result)
    else pending.reject(new CadcraftError('CADCRAFT_COMMAND_FAILED', reply.error))
  }

  private webBuild(): Promise<string> {
    if (this.config.webBuildDirectory !== undefined) return Promise.resolve(this.config.webBuildDirectory)
    const asset = JSON.parse(readFileSync(new URL('../runtime/asset.json', import.meta.url), 'utf8')) as CadcraftWebAsset
    this.build ??= ensureWebBuild(this.config.dataRoot, asset, AbortSignal.timeout(10 * 60_000)).catch((error: unknown) => {
      this.build = undefined
      throw error
    })
    return this.build
  }

  private serveWebBuild(): () => void {
    let assets: Promise<(req: import('node:http').IncomingMessage, res: import('node:http').ServerResponse, next: (error?: unknown) => void) => void> | undefined
    const load = async () => {
      const root = await this.webBuild()
      const { default: serveStatic } = await import('serve-static')
      return serveStatic(root, {
        index: false, redirect: false, fallthrough: true, dotfiles: 'ignore',
        setHeaders: (res, path) => {
          res.setHeader('X-Content-Type-Options', 'nosniff')
          if (path.endsWith('.wasm')) res.setHeader('Content-Type', 'application/wasm')
          res.setHeader('Cache-Control', path.endsWith('.html') ? 'no-cache' : 'public, max-age=31536000, immutable')
        },
      })
    }
    return this.ctx.webServer.register({
      kind: 'prefix', path: CADCRAFT_APP_PATH, auth: 'required',
      handler: async (req, res, peer) => {
        if (peer?.principal.kind !== 'owner') {
          res.writeHead(403, { 'cache-control': 'no-store' }).end('forbidden')
          return
        }
        if (req.method !== 'GET' && req.method !== 'HEAD') {
          res.writeHead(405, { allow: 'GET, HEAD' }).end()
          return
        }
        let serve
        try {
          assets ??= load().catch((error: unknown) => { assets = undefined; throw error })
          serve = await assets
        } catch (error) {
          this.ctx.logger.warn('cadcraft: the CadCraft web build is unavailable', error)
          res.writeHead(503, { 'content-type': 'text/plain; charset=utf-8', 'cache-control': 'no-store' })
            .end('The CadCraft web build could not be downloaded. Check the network, or set webBuildDirectory to an unpacked build.')
          return
        }
        const url = new URL(req.url ?? '/', 'http://cadcraft.invalid')
        req.url = `${url.pathname.slice(CADCRAFT_APP_PATH.length) || '/'}${url.search}`
        serve(req, res, (error?: unknown) => {
          if (error !== undefined) {
            this.ctx.logger.warn('cadcraft: asset request failed', error)
            if (res.headersSent) res.destroy()
            else res.writeHead(500).end()
          } else res.writeHead(404).end()
        })
      },
    })
  }
}

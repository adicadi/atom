/** Request relay between an embedded app's tools on the Host and the app tab that runs them. */
import { randomUUID } from 'node:crypto'
import { addAbortListener } from 'node:events'
import type { Agent } from '@deepseek-ai/dsh-agent'
import { brandString, type Branded } from '@deepseek-ai/dsh-brand'
import { HarnessError } from '@deepseek-ai/dsh-llm'
import type { SessionId } from '@deepseek-ai/dsh-session'
import { ToolContextUnavailableError } from '@deepseek-ai/dsh-tools'
import type { JsonValue } from '@deepseek-ai/dsh-util-values'

/** JSON object of tool arguments or control-method parameters. */
export type JsonObject = { [key: string]: JsonValue }

/** One control call the Host asks an app tab to run; only the follower it was sent to learns its id. */
export interface CraftRequest<Id extends Branded<string>> {
  readonly requestId: Id
  readonly method: string
  readonly params: { readonly [key: string]: JsonValue }
  /** Milliseconds the Host waits for the reply; the tab stops waiting for the app after this too. */
  readonly timeoutMs: number
}

/** The tab's answer to one {@link CraftRequest}: the app's result or its error text. */
export type CraftReply<Id extends Branded<string>> =
  | { readonly requestId: Id; readonly ok: true; readonly result: JsonValue }
  | { readonly requestId: Id; readonly ok: false; readonly error: string }

/** An embedded-app failure the model can read and act on; `code` routes it. */
export class CraftError extends HarnessError {
  /**
   * @param code - failure class, such as `CADCRAFT_TIMEOUT` or `MODEL_DOES_NOT_SUPPORT_IMAGES`.
   * @param message - what failed and what to do next.
   * @param options - standard `cause` chaining.
   */
  constructor(code: string, message: string, options?: ErrorOptions) {
    super(message, code, options)
  }
}

/** How one app names itself in relay failures. */
export interface CraftRelayOptions {
  /** App name the model reads, such as `CadCraft`. */
  readonly app: string
  /** Upper-case failure-code prefix, such as `CADCRAFT`. */
  readonly code: string
  /** What the app works on, such as `drawing` or `design`, named in retry advice. */
  readonly document: string
  /** How long one request waits for its reply, in milliseconds. */
  readonly timeoutMs: number
}

/** One open follow stream: an app tab ready to run its Session's requests. */
class Follower<Id extends Branded<string>> {
  private readonly queue: CraftRequest<Id>[] = []
  private wake: (() => void) | undefined

  push(request: CraftRequest<Id>): void {
    this.queue.push(request)
    this.wake?.()
  }

  async take(signal: AbortSignal): Promise<CraftRequest<Id> | undefined> {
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
interface Pending<Id extends Branded<string>> {
  readonly sessionId: SessionId
  readonly follower: Follower<Id>
  resolve(result: JsonValue): void
  reject(error: Error): void
}

/**
 * Relays tool calls to the Session's newest app tab. Each request goes to one tab only, is never
 * resent, and fails when that tab disconnects, when the call is cancelled, or after the timeout;
 * a reply that arrives later is refused.
 */
export class CraftRelay<Id extends Branded<string>> {
  private readonly followers = new Map<SessionId, Follower<Id>[]>()
  private readonly pending = new Map<Id, Pending<Id>>()

  /** @param options - app naming and the request timeout. */
  constructor(private readonly options: CraftRelayOptions) {}

  /**
   * Run one control method in the newest tab following the Agent's Session.
   * @param agent - the calling Agent.
   * @param method - control method.
   * @param params - its parameters.
   * @param signal - cancels the wait; the app may already have run the call.
   * @returns the app's result.
   * @throws ToolContextUnavailableError when no GUI shows the Session; CraftError when the tab fails, disconnects, or times out.
   */
  async request(agent: Agent, method: string, params: JsonObject, signal: AbortSignal): Promise<JsonValue> {
    signal.throwIfAborted()
    const { app, code, document, timeoutMs } = this.options
    const sessionId = agent.session.id
    const follower = this.followers.get(sessionId)?.at(-1)
    if (follower === undefined) {
      throw new ToolContextUnavailableError(`${app} runs in the harness GUI: open this Session in the GUI (Web or Desktop) and call the tool again`)
    }
    const requestId = brandString<Id>(randomUUID())
    const { promise, resolve, reject } = Promise.withResolvers<JsonValue>()
    this.pending.set(requestId, { sessionId, follower, resolve, reject })
    const timer = setTimeout(() => {
      reject(new CraftError(`${code}_TIMEOUT`, `${app} did not answer ${method} within ${timeoutMs} ms; check the ${app} tab, then inspect the ${document} before retrying`))
    }, timeoutMs)
    using _listener = addAbortListener(signal, () => { reject(signal.reason) })
    try {
      follower.push({ requestId, method, params, timeoutMs })
      return await promise
    } finally {
      clearTimeout(timer)
      this.pending.delete(requestId)
    }
  }

  /**
   * Stream a Session's requests to one tab. A newer stream for the same Session takes over new
   * requests; requests already sent to this stream fail when it ends.
   * @param sessionId - the Session whose tab follows.
   * @param signal - ends the stream.
   * @returns the requests, in dispatch order.
   */
  async *follow(sessionId: SessionId, signal: AbortSignal): AsyncIterable<CraftRequest<Id>> {
    const follower = new Follower<Id>()
    this.followers.set(sessionId, [...this.followers.get(sessionId) ?? [], follower])
    try {
      while (true) {
        const request = await follower.take(signal)
        if (request === undefined) return
        yield request
      }
    } finally {
      const remaining = (this.followers.get(sessionId) ?? []).filter(entry => entry !== follower)
      if (remaining.length === 0) this.followers.delete(sessionId)
      else this.followers.set(sessionId, remaining)
      const { app, code, document } = this.options
      for (const pending of this.pending.values()) {
        if (pending.follower === follower) {
          pending.reject(new CraftError(`${code}_DISCONNECTED`, `The ${app} tab disconnected before answering; inspect the ${document} before retrying`))
        }
      }
    }
  }

  /**
   * Settle one pending request with the tab's reply.
   * @param sessionId - the Session the reply comes from.
   * @param reply - the app's result or error for that request.
   * @returns false when nothing in this Session waits for that request id.
   */
  resolve(sessionId: SessionId, reply: CraftReply<Id>): boolean {
    const pending = this.pending.get(reply.requestId)
    if (pending === undefined || pending.sessionId !== sessionId) return false
    if (reply.ok) pending.resolve(reply.result)
    else pending.reject(new CraftError(`${this.options.code}_COMMAND_FAILED`, reply.error))
    return true
  }

  /** Fail every waiting request because the plugin is unloading. */
  dispose(): void {
    for (const pending of this.pending.values()) {
      pending.reject(new CraftError(`${this.options.code}_DISCONNECTED`, `${this.options.app} was unloaded`))
    }
    this.pending.clear()
  }
}

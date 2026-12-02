/** Wire types shared by the CadCraft Host bridge and its browser tab. */
import type { Branded } from '@deepseek-ai/dsh-brand'
import type { JsonValue } from '@deepseek-ai/dsh-util-values'
import type {} from '@deepseek-ai/dsh-typert-protocol'

/** One dispatched CadCraft control call; only the follower it was sent to learns it. */
export type CadcraftRequestId = Branded<'CadcraftRequestId'>

/**
 * A CadCraft control call the Host asks the Session's CadCraft tab to run. `method` is a
 * `window.cadcraft.request` control method (`engine.execute`, `drawing.inspect`, `ui.render`, …),
 * or `host.open`, which the tab turns into a `cadcraft:open` message carrying `params.name` and
 * the base64 drawing in `params.data`.
 */
export interface CadcraftRequest {
  readonly requestId: CadcraftRequestId
  readonly method: string
  readonly params: { readonly [key: string]: JsonValue }
  /** Milliseconds the Host waits for the reply; the tab stops waiting for CadCraft after this too. */
  readonly timeoutMs: number
}

/** The tab's answer to one {@link CadcraftRequest}: CadCraft's result or its error text. */
export type CadcraftReply =
  | { readonly requestId: CadcraftRequestId; readonly ok: true; readonly result: JsonValue }
  | { readonly requestId: CadcraftRequestId; readonly ok: false; readonly error: string }

declare module '@deepseek-ai/dsh-typert-protocol' {
  interface RemoteErrorDetailsMap {
    /** The reply names no request pending for this Session (answered, timed out, or never sent). */
    'cadcraft/unknown-request': { readonly requestId: string }
  }
}

/** Wire types shared by the SolidCraft Host bridge and its browser tab. */
import type { Branded } from '@deepseek-ai/dsh-brand'
import type { JsonValue } from '@deepseek-ai/dsh-util-values'
import type {} from '@deepseek-ai/dsh-typert-protocol'

/** One dispatched SolidCraft control call; only the follower it was sent to learns it. */
export type SolidcraftRequestId = Branded<'SolidcraftRequestId'>

/** A SolidCraft control call the Host asks the Session's SolidCraft tab to run through `window.solidcraft.request`. */
export interface SolidcraftRequest {
  readonly requestId: SolidcraftRequestId
  readonly method: string
  readonly params: { readonly [key: string]: JsonValue }
  /** Milliseconds the Host waits for the reply; the tab stops waiting for SolidCraft after this too. */
  readonly timeoutMs: number
}

/** The tab's answer to one {@link SolidcraftRequest}: SolidCraft's result or its error text. */
export type SolidcraftReply =
  | { readonly requestId: SolidcraftRequestId; readonly ok: true; readonly result: JsonValue }
  | { readonly requestId: SolidcraftRequestId; readonly ok: false; readonly error: string }

declare module '@deepseek-ai/dsh-typert-protocol' {
  interface RemoteErrorDetailsMap {
    /** The reply names no request pending for this Session (answered, timed out, or never sent). */
    'solidcraft/unknown-request': { readonly requestId: string }
  }
}

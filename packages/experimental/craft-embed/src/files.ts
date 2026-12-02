/** Workspace files and images for embedded-app tools. */
import { posix, win32 } from 'node:path'
import type { Context } from '@deepseek-ai/cordis'
import type { Agent } from '@deepseek-ai/dsh-agent'
import { admitEncodedImages } from '@deepseek-ai/dsh-attachment'
import type { ImageAttachmentRef } from '@deepseek-ai/dsh-attachment'
import type { FsTarget } from '@deepseek-ai/dsh-fs'
import type { ContentBlock } from '@deepseek-ai/dsh-llm'
import type {} from '@deepseek-ai/dsh-sandbox-policy'
import { ToolArgsError, ToolContextUnavailableError } from '@deepseek-ai/dsh-tools'
import type { JsonValue } from '@deepseek-ai/dsh-util-values'
import type {} from '@deepseek-ai/dsh-working-directory'
import { CraftError } from './relay.ts'

/**
 * Resolve a workspace path with one of `extensions` inside the Agent's working directory.
 * @param ctx - Host context holding `fs` and `workingDirectory`.
 * @param agent - the calling Agent.
 * @param path - the model's path argument.
 * @param extensions - accepted lower-case extensions, such as `['.dxf']`.
 * @param signal - cancels the resolution.
 * @returns the filesystem target.
 * @throws ToolArgsError for another extension or a path outside the working directory.
 */
export async function workspaceTarget(
  ctx: Context, agent: Agent, path: string, extensions: readonly string[], signal: AbortSignal,
): Promise<FsTarget> {
  if (!extensions.some(extension => path.toLowerCase().endsWith(extension))) {
    throw new ToolArgsError([`path must end with ${extensions.join(', ')}; got ${JSON.stringify(path)}`])
  }
  const cwd = await ctx.workingDirectory.ensure(agent, signal)
  const target = await ctx.fs.resolve(path, { cwd, signal })
  // shortcut: lexical containment only; a symlink inside the working directory can still point out.
  // Rely on the sandbox policy when one is configured.
  const paths = /^[A-Za-z]:[\\/]|^\\\\/.test(cwd) ? win32 : posix
  const relative = paths.relative(cwd, ctx.fs.processPath(target))
  if (relative === '' || relative === '..' || relative.startsWith(`..${paths.sep}`) || paths.isAbsolute(relative)) {
    throw new ToolArgsError([`path must stay inside the working directory ${cwd}; got ${JSON.stringify(path)}`])
  }
  return target
}

/**
 * Read a workspace file of at most `maxBytes`.
 * @param ctx - Host context holding `fs`.
 * @param target - resolved file.
 * @param maxBytes - size limit.
 * @param signal - cancels the read.
 * @returns the bytes.
 * @throws ToolArgsError when the target is not a file or is too large.
 */
export async function readWorkspaceFile(ctx: Context, target: FsTarget, maxBytes: number, signal: AbortSignal): Promise<Uint8Array> {
  const info = await ctx.fs.stat(target, signal)
  if (info === undefined || info.type !== 'file') throw new ToolArgsError([`${target.displayPath} is not a file`])
  if (info.size !== undefined && info.size > maxBytes) throw new ToolArgsError([`${target.displayPath} is larger than ${maxBytes} bytes`])
  return await ctx.fs.readBytes(target, signal, maxBytes)
}

/**
 * Write bytes to a workspace file under the Session's standing sandbox policy.
 * @param ctx - Host context holding `fs` and the optional `sandboxPolicy`.
 * @param agent - the calling Agent.
 * @param target - resolved file.
 * @param bytes - content to write.
 * @param signal - cancels the write.
 * @returns when the file is written.
 */
export async function writeWorkspaceFile(
  ctx: Context, agent: Agent, target: FsTarget, bytes: Uint8Array, signal: AbortSignal,
): Promise<void> {
  const policy = ctx.get('sandboxPolicy')?.resolve({ session: agent.session })
  await ctx.fs.writeBytes(target, bytes, undefined, signal, policy)
}

/**
 * The base64 `data` (or `pngBase64`) field and pixel size of an app reply.
 * @param result - the control method's result.
 * @param field - the field holding base64 data.
 * @returns the base64 text.
 * @throws CraftError when the field is missing.
 */
export function base64Field(result: JsonValue, field: string): string {
  const value = result !== null && typeof result === 'object' && !Array.isArray(result) ? result[field] : undefined
  if (typeof value !== 'string') throw new CraftError('CRAFT_PROTOCOL', `the app returned no ${field}`)
  return value
}

/**
 * Fail unless the calling Agent's model reads images.
 * @param ctx - Host context holding the optional `llm` service.
 * @param agent - the calling Agent.
 * @param signal - cancels the model lookup.
 * @param fallback - tools the model can use instead, named in the failure.
 * @returns when the model accepts image input.
 */
export async function requireImageInput(ctx: Context, agent: Agent, signal: AbortSignal, fallback: string): Promise<void> {
  const llm = ctx.get('llm')
  const routed = agent.session.requestHeader()?.config
  const provider = routed?.provider ?? agent.options.provider
  const model = routed?.model ?? agent.options.model
  if (llm === undefined || provider === undefined || model === undefined) {
    throw new ToolContextUnavailableError('The model route for app images could not be resolved')
  }
  const info = await llm.resolveModelInfo(provider, model, signal)
  if (!info.inputModalities?.includes('image')) {
    throw new CraftError('MODEL_DOES_NOT_SUPPORT_IMAGES', `Model "${model}" does not read images; use ${fallback} instead`)
  }
}

/** An image tool's result value: pixel size and the stored image. */
export type ImageValue = { width: number; height: number; attachment: { [K in keyof ImageAttachmentRef]: ImageAttachmentRef[K] } }

/**
 * Store a base64 PNG as an image attachment.
 * @param ctx - Host context holding the optional `attachments` store.
 * @param png - base64 PNG.
 * @param width - pixel width.
 * @param height - pixel height.
 * @returns the tool result value.
 */
export async function admitPng(ctx: Context, png: string, width: number, height: number): Promise<ImageValue> {
  const attachments = ctx.get('attachments')
  if (attachments === undefined) throw new ToolContextUnavailableError('App images require an attachment store')
  const [attachment] = await admitEncodedImages(attachments, [{ data: png, mediaType: 'image/png' }])
  if (attachment === undefined) throw new CraftError('CRAFT_PROTOCOL', 'The app image was not stored')
  return { width, height, attachment: { ...attachment } }
}

/**
 * Render an image tool's result for the model: its size as text, then the image.
 * @param _args - tool arguments.
 * @param value - an {@link ImageValue}.
 * @returns the content blocks.
 */
export function renderImage(_args: unknown, value: JsonValue): ContentBlock[] {
  const { attachment, ...metadata } = value as ImageValue
  return [{ type: 'text', text: JSON.stringify(metadata) }, { type: 'image', attachment }]
}

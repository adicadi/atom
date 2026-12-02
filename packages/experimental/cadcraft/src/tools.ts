/**
 * The model-facing CadCraft tools: CadCraft's own MCP tool set (`crates/mcp/src/tools.rs`,
 * CadCraft 0.21.0) with a `cadcraft_` prefix, each routed to one control method of the live tab.
 * Descriptions keep CadCraft's wording; `open`, `save`, `render`, and `screenshot` are adapted
 * where the web build has no filesystem and the drawing lives in the user's workspace.
 */
import type { Context } from '@deepseek-ai/cordis'
import { posix, win32 } from 'node:path'
import { Buffer } from 'node:buffer'
import { admitEncodedImages } from '@deepseek-ai/dsh-attachment'
import type { ImageAttachmentRef } from '@deepseek-ai/dsh-attachment'
import type { FsTarget } from '@deepseek-ai/dsh-fs'
import { HarnessError } from '@deepseek-ai/dsh-llm'
import type { ContentBlock } from '@deepseek-ai/dsh-llm'
import type {} from '@deepseek-ai/dsh-sandbox-policy'
import { defineTool, ToolArgsError, ToolContextUnavailableError } from '@deepseek-ai/dsh-tools'
import type { ParameterSchemaSpec, ToolDefinition, ToolExecution, ValueSchemaSpec } from '@deepseek-ai/dsh-tools'
import type { JsonValue } from '@deepseek-ai/dsh-util-values'
import type {} from '@deepseek-ai/dsh-working-directory'
import type { Agent } from '@deepseek-ai/dsh-agent'

/** JSON object of tool arguments or control-method parameters. */
export type JsonObject = { [key: string]: JsonValue }

/** Run one control method in the calling Agent's CadCraft tab and return its result. */
export type CadcraftCall = (agent: Agent, method: string, params: JsonObject, signal: AbortSignal) => Promise<JsonValue>

/** A CadCraft failure the model can read and act on; `code` routes it. */
export class CadcraftError extends HarnessError {
  /**
   * @param code - `CADCRAFT_*` failure class, or `MODEL_DOES_NOT_SUPPORT_IMAGES`.
   * @param message - what failed and what to do next.
   * @param options - standard `cause` chaining.
   */
  constructor(code: string, message: string, options?: ErrorOptions) {
    super(message, code, options)
  }
}

/** Limits the deployment sets for the file tools. */
export interface CadcraftToolLimits {
  /** Largest drawing, in bytes, that `cadcraft_open` reads or `cadcraft_save` writes. */
  readonly maxDrawingBytes: number
}

const point: ValueSchemaSpec = { type: 'array', items: { type: 'number' } }
const area: ValueSchemaSpec = { type: 'array', items: point, description: 'Two corners [[x0,y0],[x1,y1]] in drawing units.' }
const text = { text: { type: 'string', required: true } } as const satisfies ParameterSchemaSpec

/** How one plain tool reaches CadCraft: the control method and the parameters it sends. */
interface PlainTool {
  readonly name: string
  readonly description: string
  readonly parameters: ParameterSchemaSpec
  route(args: JsonObject): { method: string; params: JsonObject }
  finish?(result: JsonValue, args: JsonObject): JsonValue
}

const engine = (command: string) => (args: JsonObject) => ({ method: 'engine.execute', params: { command, params: args } })
const direct = (method: string) => (args: JsonObject) => ({ method, params: args })

/**
 * Whether a catalog entry's id, label, or an alias contains `filter`, as CadCraft's MCP filter does.
 * @param entry - one `engine.commands` entry.
 * @param filter - lower-case substring.
 * @returns whether the entry matches.
 */
export function commandMatches(entry: JsonValue, filter: string): boolean {
  if (entry === null || typeof entry !== 'object' || Array.isArray(entry)) return false
  const has = (value: JsonValue | undefined) => typeof value === 'string' && value.toLowerCase().includes(filter)
  return has(entry.id) || has(entry.label) || (Array.isArray(entry.aliases) && entry.aliases.some(has))
}

/** The tools that pass their arguments to one control method and return its result unchanged (except the catalog filter). */
export const PLAIN_TOOLS: readonly PlainTool[] = [
  {
    name: 'cadcraft_command_line',
    description: 'Type one line at the CADCraft command line, exactly as a user would at an AutoCAD-style prompt. Starts commands by name or alias (LINE, L, CIRCLE, C, PLINE, RECTANG, MOVE, TRIM, OFFSET, ZOOM…) and answers the active prompt: points `x,y`, relative `@dx,dy`, polar `@dist<angle`, distances, keywords (e.g. `c` for Close), empty text = Enter. Spaces act as Enter, so `circle 0,0 5` works in one call. Returns the new prompt and command-line output, and `error` when the line was refused.',
    parameters: text,
    route: direct('cmdline.input'),
  },
  {
    name: 'cadcraft_script',
    description: 'Run a multi-line script (like an AutoCAD .scr file): one or more inputs per line, blank line = Enter.',
    parameters: text,
    route: direct('cmdline.script'),
  },
  {
    name: 'cadcraft_execute',
    description: 'Run any command with JSON parameters (no prompts or dialogs). Use cadcraft_list_commands to find ids and parameter docs. Examples: line {points:[[0,0],[10,0]]}, circle {center:[0,0], radius:5}, layer.new {name:"Walls", color:"red", current:true}, move {handles:["10A"], delta:[5,0]}, zoom {mode:"extents"}.',
    parameters: {
      command: { type: 'string', required: true },
      params: { type: 'object', additionalProperties: true },
    },
    route: args => ({ method: 'engine.execute', params: { command: args.command ?? null, params: args.params ?? {} } }),
  },
  {
    name: 'cadcraft_list_commands',
    description: 'List commands with ids, labels, menu paths, aliases and parameter docs. Optional filter: a substring of the command id, label or an alias.',
    parameters: { filter: { type: 'string' } },
    route: () => ({ method: 'engine.commands', params: {} }),
    finish: (result, args) => typeof args.filter === 'string' && Array.isArray(result)
      ? result.filter(entry => commandMatches(entry, (args.filter as string).toLowerCase()))
      : result,
  },
  {
    name: 'cadcraft_inspect_drawing',
    description: 'Summary of the active drawing: entity counts, extents, layers, styles, blocks, layouts, selection, undo history and (optionally) entities with handles and geometry.',
    parameters: { entities: { type: 'boolean' }, limit: { type: 'integer' } },
    route: direct('drawing.inspect'),
  },
  {
    name: 'cadcraft_query_entities',
    description: 'Entities filtered by type (Line, Circle, Polyline…), layer, current selection (selected:true; active space only) and/or a window [[x0,y0],[x1,y1]] (objects whose geometry is inside or crosses it; crossing:false = entirely inside). xdata:true adds each entity\'s extended data {APP: [[code, value], …]}; an application name (or a list of names) keeps only the entities carrying that application\'s data and shows it. Returns count (all matches), returned (this page) and entities; page with offset and limit (default 500).',
    parameters: {
      type: { type: 'string' }, layer: { type: 'string' }, selected: { type: 'boolean' }, window: area, crossing: { type: 'boolean' },
      xdata: { oneOf: [{ type: 'boolean' }, { type: 'string' }, { type: 'array', items: { type: 'string' } }] },
      limit: { type: 'integer' }, offset: { type: 'integer' },
    },
    route: engine('entities'),
  },
  {
    name: 'cadcraft_find_text',
    description: 'Read the drawing\'s texts: TEXT, MTEXT (formatting removed), block attributes and multileaders, each with its text, insertion point `at`, height, rotation, style, layer and handle. Filter by `contains` (any case; `query` is the same filter), `layer` and/or `window` [[x0,y0],[x1,y1]] around the insertion points; page with offset and limit (default 200). Use it to find room names, sheet titles and notes without reading all the geometry.',
    parameters: {
      contains: { type: 'string' }, query: { type: 'string' }, layer: { type: 'string' }, window: area,
      limit: { type: 'integer' }, offset: { type: 'integer' },
    },
    route: engine('texts'),
  },
  {
    name: 'cadcraft_new_drawing',
    description: 'Create a new drawing (imperial by default, or metric).',
    parameters: { metric: { type: 'boolean' } },
    route: engine('new'),
  },
  {
    name: 'cadcraft_cancel',
    description: 'Press Escape: cancel the running command (or clear the selection).',
    parameters: {},
    route: () => ({ method: 'cmdline.key', params: { key: 'escape' } }),
  },
  {
    name: 'cadcraft_ui_inspect',
    description: 'UI state: panels, canvas rect, view, cursor and snap, performance.',
    parameters: {},
    route: () => ({ method: 'ui.inspect', params: {} }),
  },
  {
    name: 'cadcraft_ui_click',
    description: 'Click in the drawing area at world coordinates (or screen with space:"screen"). Right button = Enter.',
    parameters: { x: { type: 'number', required: true }, y: { type: 'number', required: true }, space: { type: 'string' }, button: { type: 'string' } },
    route: direct('ui.pointer'),
  },
]

const RENDER_DESCRIPTION = 'Render the active drawing to a PNG and return it as an image: fitted to the extents by default, or just the area `window` [[x0,y0],[x1,y1]] (drawing units), e.g. one sheet or one room of a large drawing. With a window and no size the image is 1600 px wide with the window\'s shape. `background`: "dark" (the canvas; the default without a plot style), "white" (the default with one, as a plot prints on paper), "paper" or "#rrggbb"; colour 7 is drawn white on a dark background and black on a light one, as on a plot. `plot_style`: a plot style table, e.g. "monochrome.ctb" (every colour black, as most plots) or "grayscale.ctb", which make light colours readable on white; "none" (or "") draws every object with its own properties. An unknown background or plot style is refused. Needs a model that reads images; otherwise use cadcraft_inspect_drawing or cadcraft_query_entities.'

/** The image tools: a control method that answers `pngBase64`, returned to the model as an image. */
const IMAGE_TOOLS = [
  {
    name: 'cadcraft_render',
    description: RENDER_DESCRIPTION,
    parameters: {
      width: { type: 'integer' }, height: { type: 'integer' }, fit: { type: 'boolean' }, window: area,
      background: { type: 'string', description: '"dark" (default without plot_style), "white" (default with one), "paper" or "#rrggbb"' },
      plot_style: { type: 'string', description: 'a plot style table: monochrome.ctb, grayscale.ctb, default.ctb, default.stb, monochrome.stb, or one the drawing holds; "none" or "" for the objects\' own properties' },
    },
    method: 'ui.render',
  },
  {
    name: 'cadcraft_screenshot',
    description: 'Screenshot the CADCraft window (PNG), as the user sees it. Needs a model that reads images.',
    parameters: {},
    method: 'ui.screenshot',
  },
] as const satisfies readonly { name: string; description: string; parameters: ParameterSchemaSpec; method: string }[]

/** Every tool name this package registers, in registration order. */
export const CADCRAFT_TOOL_NAMES: readonly string[] = [
  ...PLAIN_TOOLS.map(tool => tool.name), ...IMAGE_TOOLS.map(tool => tool.name), 'cadcraft_open', 'cadcraft_save',
]

const json = { type: 'json' } as const satisfies ValueSchemaSpec

function agentOf(exec: ToolExecution, tool: string): Agent {
  if (exec.agent === undefined) throw new ToolContextUnavailableError(`${tool} requires an Agent whose Session shows the CadCraft tab`)
  return exec.agent
}

function present(title: string, args: JsonObject) {
  return { card: 'generic' as const, title, kind: 'other' as const, rawInput: args }
}

/**
 * Build every CadCraft tool definition.
 * @param ctx - Host context holding `fs`, `workingDirectory`, and the optional `attachments`, `llm`, and `sandboxPolicy` services.
 * @param call - runs one control method in the calling Agent's tab.
 * @param limits - deployment limits for the file tools.
 * @returns the tool definitions, ready for `ctx.tools.register`.
 */
export function cadcraftTools(ctx: Context, call: CadcraftCall, limits: CadcraftToolLimits): ToolDefinition[] {
  const plain = PLAIN_TOOLS.map(tool => defineTool({
    name: tool.name,
    description: tool.description,
    parameters: tool.parameters,
    output: { schema: json, render: (_args, value) => [{ type: 'text', text: JSON.stringify(value, null, 2) }] },
    async execute(args, exec) {
      const input = args as JsonObject
      const { method, params } = tool.route(input)
      const result = await call(agentOf(exec, tool.name), method, params, exec.signal)
      return tool.finish === undefined ? result : tool.finish(result, input)
    },
    presentCall: args => present(callTitle(tool.name, args as JsonObject), args as JsonObject),
  }))
  const images = IMAGE_TOOLS.map(tool => defineTool({
    name: tool.name,
    description: tool.description,
    parameters: tool.parameters,
    output: { schema: json, render: renderImage },
    async execute(args, exec) {
      const agent = agentOf(exec, tool.name)
      await requireImageInput(ctx, agent, exec.signal)
      const result = await call(agent, tool.method, args as JsonObject, exec.signal)
      const png = imageData(result)
      const attachments = ctx.get('attachments')
      if (attachments === undefined) throw new ToolContextUnavailableError(`${tool.name} requires an attachment store`)
      const [attachment] = await admitEncodedImages(attachments, [{ data: png.data, mediaType: 'image/png' }])
      if (attachment === undefined) throw new CadcraftError('CADCRAFT_PROTOCOL', 'The CadCraft image was not stored')
      return { width: png.width, height: png.height, attachment: { ...attachment } }
    },
    presentCall: args => present(tool.name === 'cadcraft_render' ? 'CadCraft: render' : 'CadCraft: screenshot', args as JsonObject),
  }))
  const open = defineTool({
    name: 'cadcraft_open',
    description: 'Open a DXF drawing from the workspace in CADCraft, as File › Open does. `path` is relative to the working directory.',
    parameters: { path: { type: 'string', required: true } },
    output: { schema: json, render: (_args, value) => [{ type: 'text', text: JSON.stringify(value) }] },
    async execute(args, exec) {
      const agent = agentOf(exec, 'cadcraft_open')
      const target = await drawingTarget(ctx, agent, args.path, exec.signal)
      const info = await ctx.fs.stat(target, exec.signal)
      if (info === undefined || info.type !== 'file') throw new ToolArgsError([`${target.displayPath} is not a file`])
      if (info.size !== undefined && info.size > limits.maxDrawingBytes) {
        throw new ToolArgsError([`${target.displayPath} is larger than ${limits.maxDrawingBytes} bytes`])
      }
      const bytes = await ctx.fs.readBytes(target, exec.signal, limits.maxDrawingBytes)
      const name = target.displayPath.split(/[\\/]/).pop() ?? 'Drawing.dxf'
      await call(agent, 'host.open', { name, data: Buffer.from(bytes).toString('base64') }, exec.signal)
      return { opened: target.displayPath, bytes: bytes.byteLength }
    },
    presentCall: args => present(`CadCraft: open ${args.path}`, args as JsonObject),
  })
  const save = defineTool({
    name: 'cadcraft_save',
    description: 'Save the active drawing as DXF to a workspace path (relative to the working directory), replacing any file there.',
    parameters: { path: { type: 'string', required: true } },
    output: { schema: json, render: (_args, value) => [{ type: 'text', text: JSON.stringify(value) }] },
    async execute(args, exec) {
      const agent = agentOf(exec, 'cadcraft_save')
      const target = await drawingTarget(ctx, agent, args.path, exec.signal)
      const result = await call(agent, 'engine.execute', { command: 'document.bytes', params: {} }, exec.signal)
      const data = result !== null && typeof result === 'object' && !Array.isArray(result) ? result.data : undefined
      if (typeof data !== 'string') throw new CadcraftError('CADCRAFT_PROTOCOL', 'CadCraft returned no drawing bytes')
      const bytes = Buffer.from(data, 'base64')
      if (bytes.byteLength > limits.maxDrawingBytes) {
        throw new CadcraftError('CADCRAFT_DRAWING_TOO_LARGE', `The drawing is ${bytes.byteLength} bytes, over the ${limits.maxDrawingBytes}-byte limit`)
      }
      const policy = ctx.get('sandboxPolicy')?.resolve({ session: agent.session })
      await ctx.fs.writeBytes(target, bytes, undefined, exec.signal, policy)
      return { saved: target.displayPath, bytes: bytes.byteLength }
    },
    presentCall: args => present(`CadCraft: save ${args.path}`, args as JsonObject),
  })
  return [...plain, ...images, open, save]
}

function callTitle(name: string, args: JsonObject): string {
  if (name === 'cadcraft_execute' && typeof args.command === 'string') return `CadCraft: ${args.command}`
  if ((name === 'cadcraft_command_line' || name === 'cadcraft_script') && typeof args.text === 'string') {
    return `CadCraft: ${args.text.split('\n')[0]?.slice(0, 60) ?? ''}`
  }
  return `CadCraft: ${name.slice('cadcraft_'.length).replaceAll('_', ' ')}`
}

/** The image tools' result value: pixel size and the stored image. */
type ImageValue = { width: number; height: number; attachment: { [K in keyof ImageAttachmentRef]: ImageAttachmentRef[K] } }

function renderImage(_args: unknown, value: JsonValue): ContentBlock[] {
  const { attachment, ...metadata } = value as ImageValue
  return [{ type: 'text', text: JSON.stringify(metadata) }, { type: 'image', attachment }]
}

/**
 * Read the PNG of a `ui.render` or `ui.screenshot` reply.
 * @param result - the control method's result.
 * @returns base64 PNG and its pixel size.
 */
export function imageData(result: JsonValue): { data: string; width: number; height: number } {
  if (result !== null && typeof result === 'object' && !Array.isArray(result)
    && typeof result.pngBase64 === 'string' && typeof result.width === 'number' && typeof result.height === 'number') {
    return { data: result.pngBase64, width: result.width, height: result.height }
  }
  throw new CadcraftError('CADCRAFT_PROTOCOL', 'CadCraft returned no PNG image')
}

async function requireImageInput(ctx: Context, agent: Agent, signal: AbortSignal): Promise<void> {
  const llm = ctx.get('llm')
  const routed = agent.session.requestHeader()?.config
  const provider = routed?.provider ?? agent.options.provider
  const model = routed?.model ?? agent.options.model
  if (llm === undefined || provider === undefined || model === undefined) {
    throw new ToolContextUnavailableError('The model route for CadCraft images could not be resolved')
  }
  const info = await llm.resolveModelInfo(provider, model, signal)
  if (!info.inputModalities?.includes('image')) {
    throw new CadcraftError('MODEL_DOES_NOT_SUPPORT_IMAGES',
      `Model "${model}" does not read images; use cadcraft_inspect_drawing or cadcraft_query_entities to check the drawing`)
  }
}

/**
 * Resolve a `.dxf` path inside the Agent's working directory.
 * @param ctx - Host context holding `fs` and `workingDirectory`.
 * @param agent - the calling Agent.
 * @param path - the model's path argument.
 * @param signal - cancels the resolution.
 * @returns the filesystem target.
 * @throws ToolArgsError for another extension or a path outside the working directory.
 */
export async function drawingTarget(ctx: Context, agent: Agent, path: string, signal: AbortSignal): Promise<FsTarget> {
  if (!path.toLowerCase().endsWith('.dxf')) throw new ToolArgsError([`path must name a .dxf file; got ${JSON.stringify(path)}`])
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

/**
 * The model-facing SolidCraft tools: SolidCraft's MCP core tool set (`crates/mcp/src/tools.rs`,
 * SolidCraft 0.53.0) plus its file and view tools, with a `solidcraft_` prefix, each routed to the
 * control methods of the live tab. Descriptions keep SolidCraft's wording, shortened where they
 * describe desktop-only options, and adapted where a path becomes a workspace path.
 */
import { Buffer } from 'node:buffer'
import type { Context } from '@deepseek-ai/cordis'
import type { Agent } from '@deepseek-ai/dsh-agent'
import {
  admitPng, base64Field, CraftError, readWorkspaceFile, renderImage, requireImageInput, workspaceTarget, writeWorkspaceFile,
  type JsonObject,
} from '@deepseek-ai/dsh-craft-embed'
import { defineTool, ToolArgsError, ToolContextUnavailableError } from '@deepseek-ai/dsh-tools'
import type { ToolDefinition, ToolExecution, ValueSchemaSpec } from '@deepseek-ai/dsh-tools'
import type { JsonValue } from '@deepseek-ai/dsh-util-values'

/** Run one control method in the calling Agent's SolidCraft tab and return its result. */
export type SolidcraftCall = (agent: Agent, method: string, params: JsonObject, signal: AbortSignal) => Promise<JsonValue>

/** Read the active CadCraft drawing as DXF text for the calling Agent, when CadCraft is loaded. */
export type CadcraftDxf = (agent: Agent, signal: AbortSignal) => Promise<string>

/** Limits the deployment sets for the file tools. */
export interface SolidcraftToolLimits {
  /** Largest design or model file, in bytes, that the file tools read or write. */
  readonly maxModelBytes: number
}

/** The in-memory SolidCraft folder that `file.read` / `file.write` move bytes through. */
const HOST_DIR = '/dsh/'

/** Export formats and the extension each writes. */
const EXPORT_FORMATS: Readonly<Record<string, string>> = { step: '.step', stp: '.stp', iges: '.iges', igs: '.igs', '3mf': '.3mf', stl: '.stl', stla: '.stl', obj: '.obj', glb: '.glb' }

/** Model files `solidcraft_open` imports through SolidCraft's `doc.open`. */
const IMPORT_EXTENSIONS = ['.step', '.stp', '.3mf', '.stl', '.obj', '.glb']

const json = { type: 'json' } as const satisfies ValueSchemaSpec
const text = (_args: unknown, value: JsonValue) => [{ type: 'text' as const, text: JSON.stringify(value, null, 2) }]

function agentOf(exec: ToolExecution, tool: string): Agent {
  if (exec.agent === undefined) throw new ToolContextUnavailableError(`${tool} requires an Agent whose Session shows the SolidCraft tab`)
  return exec.agent
}

function present(title: string, args: JsonObject) {
  return { card: 'generic' as const, title, kind: 'other' as const, rawInput: args }
}

function pick(args: JsonObject, keys: readonly string[]): JsonObject {
  return Object.fromEntries(keys.filter(key => args[key] !== undefined).map(key => [key, args[key] as JsonValue]))
}

const engine = (command: string, params: JsonObject) => ({ method: 'engine.execute', params: { command, params } })

/** One command-catalog entry as `solidcraft_find_commands` returns it. */
type CommandMatch = { id: string; label: string; doc: string }

/**
 * Rank `engine.commands` entries by the query's words, as SolidCraft's MCP search does: words in the
 * id count most, then the label, then the parameter notes; the shorter id wins a tie.
 * @param catalog - the `engine.commands` result.
 * @param query - the model's words.
 * @param limit - most matches to return.
 * @param detail - whether to return the full parameter notes.
 * @returns the matches and how many commands matched.
 */
export function findCommands(
  catalog: JsonValue, query: string, limit: number, detail: boolean,
): { matches: CommandMatch[]; total: number } {
  const words = query.toLowerCase().split(/[^a-z0-9]+/).filter(Boolean)
  const entries = Array.isArray(catalog) ? catalog : catalog !== null && typeof catalog === 'object' && !Array.isArray(catalog) && Array.isArray(catalog.commands) ? catalog.commands : []
  const ranked: { score: number; match: CommandMatch }[] = []
  for (const entry of entries) {
    if (entry === null || typeof entry !== 'object' || Array.isArray(entry) || typeof entry.id !== 'string') continue
    const id = entry.id.toLowerCase()
    const label = typeof entry.label === 'string' ? entry.label : ''
    const notes = [entry.params, entry.doc, entry.input].find((value): value is string => typeof value === 'string') ?? ''
    const lowerLabel = label.toLowerCase(), lowerNotes = notes.toLowerCase()
    const weigh = (word: string) => (id.includes(word) ? 3 : 0) + (lowerLabel.includes(word) ? 2 : 0) + (lowerNotes.includes(word) ? 1 : 0)
    const score = words.reduce((sum, word) => sum + weigh(word), 0)
    if (score > 0) ranked.push({ score, match: { id: entry.id, label, doc: detail ? notes : notes.slice(0, 200) } })
  }
  ranked.sort((a, b) => b.score - a.score || a.match.id.length - b.match.id.length || a.match.id.localeCompare(b.match.id))
  return { matches: ranked.slice(0, limit).map(entry => entry.match), total: ranked.length }
}

/**
 * Build every SolidCraft tool definition.
 * @param ctx - Host context holding `fs`, `workingDirectory`, and the optional `attachments`, `llm`, and `sandboxPolicy` services.
 * @param call - runs one control method in the calling Agent's tab.
 * @param limits - deployment limits for the file tools.
 * @returns the tool definitions, ready for `ctx.tools.register`.
 */
export function solidcraftTools(ctx: Context, call: SolidcraftCall, limits: SolidcraftToolLimits): ToolDefinition[] {
  const run = async (exec: ToolExecution, name: string, route: { method: string; params: JsonObject }) =>
    await call(agentOf(exec, name), route.method, route.params, exec.signal)
  const tools: ToolDefinition[] = [
    defineTool({
      name: 'solidcraft_find_commands',
      description: 'Search SolidCraft\'s commands (sketch, solid, surface, sheet metal, assembly joints, parameters, file, view…) by words. Returns the best matches, each {id, label, doc}: `doc` is the start of its parameter notes (`detail: true` for all of them). Run one with solidcraft_call_command or as a solidcraft_batch step; solidcraft_describe_command gives its full parameter schema.',
      parameters: {
        query: { type: 'string', required: true, description: 'Words to look for in command ids, labels and notes, e.g. "fillet", "sketch circle", "revolute joint"' },
        limit: { type: 'integer', description: 'At most this many matches (default 5)' },
        detail: { type: 'boolean', description: 'Each match\'s full parameter notes (default false)' },
      },
      output: { schema: json, render: text },
      async execute(args, exec) {
        const catalog = await run(exec, 'solidcraft_find_commands', { method: 'engine.commands', params: {} })
        return findCommands(catalog, args.query, Math.min(Math.max(args.limit ?? 5, 1), 50), args.detail ?? false)
      },
      presentCall: args => present(`SolidCraft: find ${args.query}`, args as JsonObject),
    }),
    defineTool({
      name: 'solidcraft_describe_command',
      description: 'One command\'s parameter docs and, for commands with a typed contract, the JSON Schemas (2020-12) of its parameters (`input`) and of a successful result (`output`); null for the others.',
      parameters: { id: { type: 'string', required: true, description: 'Command id, e.g. "solid.extrude"' } },
      output: { schema: json, render: text },
      execute: async (args, exec) => await run(exec, 'solidcraft_describe_command', engine('engine.describe', { command: args.id })),
      presentCall: args => present(`SolidCraft: describe ${args.id}`, args as JsonObject),
    }),
    defineTool({
      name: 'solidcraft_call_command',
      description: 'Run any SolidCraft command by id (solidcraft_find_commands finds it) with JSON params, exactly as the toolbar does; never opens a dialog. The params are checked against the command\'s schema first: a mismatch is refused, naming the field, and nothing runs. Lengths are mm; numbers may be expressions ("w / 2", "30 deg"). Feature commands return the feature\'s id and the bodies it created, changed and removed; sketch commands return the ids they created, usable right away. A failure leaves the design unchanged. Examples: sketch.create {plane: "XY"}; sketch.rectangle.two_point {p0: [0,0], p1: [40,30]}; sketch.circle.center {center: [20,15], radius: 5}; sketch.finish {}; solid.extrude {distance: 20, operation: "cut"}; solid.fillet {edges: [[0,0,10]], radius: 3}; solid.hole {position: [x,y,z], diameter: 6}.',
      parameters: {
        id: { type: 'string', required: true, description: 'Command id, e.g. "solid.box"' },
        params: { type: 'object', additionalProperties: true, description: 'The command\'s parameters' },
      },
      output: { schema: json, render: text },
      execute: async (args, exec) => await run(exec, 'solidcraft_call_command', engine(args.id, (args.params ?? {}) as JsonObject)),
      presentCall: args => present(`SolidCraft: ${args.id}`, args as JsonObject),
    }),
    defineTool({
      name: 'solidcraft_batch',
      description: 'Run commands in order, stopping at the first error. Each step is {command, params}: an engine command id. On an error the steps already run are undone (unless rollback: false). The reply names the failing step (index from 0), its error, every result before it, whether the design really went back (rolled_back), the steps whose changes are in the design (applied) and those never sent (not_run). The usual way to build a part: sketch, draw, dimension, finish, extrude, fillet… in one call. With `dry_run: true`, every step runs and then all changes are rolled back. `report: true` adds what the batch changed, measured before and after. `coalesce_parameters: true` rebuilds once per run of parameter edits.',
      parameters: {
        commands: {
          type: 'array', required: true, description: 'Steps: [{"command": id, "params": {...}}, ...]',
          items: { type: 'object', additionalProperties: false, properties: { command: { type: 'string', required: true }, params: { type: 'object', additionalProperties: true } } },
        },
        rollback: { type: 'boolean', description: 'Undo completed steps when one fails (default true)' },
        dry_run: { type: 'boolean', description: 'Run all steps, then roll every change back (default false)' },
        report: { type: 'boolean', description: 'Add `report`: what the batch changed (default false)' },
        coalesce_parameters: { type: 'boolean', description: 'Rebuild once per run of consecutive parameter edits (default false)' },
      },
      output: { schema: json, render: text },
      execute: async (args, exec) => await run(exec, 'solidcraft_batch', { method: 'engine.batch', params: pick(args as JsonObject, ['commands', 'rollback', 'dry_run', 'report', 'coalesce_parameters']) }),
      presentCall: args => present(`SolidCraft: batch of ${args.commands.length}`, args as JsonObject),
    }),
    defineTool({
      name: 'solidcraft_inspect_design',
      description: 'The whole design: user parameters (expression, value, errors), the timeline (features with type, suppressed, rolled back, error, warning), bodies (volume, area, centre of mass, bounding box, face/edge/vertex counts), sketches (curves with ids and coordinates, points, constraints, profiles, degrees of freedom, solve status), the active sketch, selection and undo depth. On a large design keep the reply small with `timeline: "summary"` or false, `bodies: "names"` or false, and `sketches: false`.',
      parameters: {
        measure: { type: 'boolean', description: 'Measure bodies (default true)' },
        sketches: { type: 'boolean', description: 'Full sketch contents (default true; false = summary only)' },
        timeline: { oneOf: [{ type: 'boolean' }, { type: 'string' }], description: 'true (default), "summary", or false' },
        bodies: { oneOf: [{ type: 'boolean' }, { type: 'string' }], description: 'true (default), "names", or false' },
      },
      output: { schema: json, render: text },
      async execute(args, exec) {
        const design = await run(exec, 'solidcraft_inspect_design', { method: 'document.inspect', params: { measure: args.measure ?? true, ...pick(args as JsonObject, ['timeline', 'bodies']) } })
        if (args.sketches === false || design === null || typeof design !== 'object' || Array.isArray(design) || !Array.isArray(design.sketches)) return design
        const sketches: JsonValue[] = []
        for (const sketch of design.sketches) {
          const id = sketch !== null && typeof sketch === 'object' && !Array.isArray(sketch) ? sketch.id ?? null : null
          sketches.push(await run(exec, 'solidcraft_inspect_design', engine('sketch.inspect', { sketch: id })).catch((error: unknown) => ({ id, error: String(error) })))
        }
        return { ...design, sketches }
      },
      presentCall: args => present('SolidCraft: inspect design', args as JsonObject),
    }),
    defineTool({
      name: 'solidcraft_measure',
      description: 'Volume (mm³), surface area (mm²), centre of mass, bounding box and face/edge/vertex counts of one body or all bodies, with totals. With `items` (one or two selections: faces, edges, vertices, sketch curves, profiles): one item\'s length, area or position, a circle\'s diameter and radius; two items\' min and max distance. `summary: true` keeps one short object per body.',
      parameters: {
        body: { type: 'string', description: 'Body name (default: all bodies)' },
        items: { type: 'array', items: { type: 'object', additionalProperties: true }, description: 'One or two selections to measure instead of bodies' },
        summary: { type: 'boolean', description: 'Per body only name, volume_mm3, bbox, faces and closed (default false)' },
        names_only: { type: 'boolean', description: 'Only each body\'s name, without measuring (default false)' },
      },
      output: { schema: json, render: text },
      execute: async (args, exec) => await run(exec, 'solidcraft_measure', engine('inspect.measure', pick(args as JsonObject, ['body', 'items', 'summary', 'names_only']))),
      presentCall: args => present('SolidCraft: measure', args as JsonObject),
    }),
    defineTool({
      name: 'solidcraft_body_topology',
      description: 'The edges (index, midpoint, length, endpoints) and faces (index, name, area, centroid, plane normal, a `point` on the face, and for a cylindrical face its `cylinder`: origin, axis, radius; `surface_type`) of a body. Use an edge midpoint as the [x,y,z] point that picks the edge for fillet and chamfer; a face\'s point or its name picks the face for the face commands.',
      parameters: { body: { type: 'string', required: true, description: 'Body name, e.g. "Body1"' } },
      output: { schema: json, render: text },
      async execute(args, exec) {
        const edges = await run(exec, 'solidcraft_body_topology', engine('model.edges', { body: args.body }))
        const faces = await run(exec, 'solidcraft_body_topology', engine('model.faces', { body: args.body }))
        const field = (value: JsonValue, key: string) => value !== null && typeof value === 'object' && !Array.isArray(value) ? value[key] ?? null : null
        return { body: args.body, edges: field(edges, 'edges'), faces: field(faces, 'faces') }
      },
      presentCall: args => present(`SolidCraft: topology of ${args.body}`, args as JsonObject),
    }),
    defineTool({
      name: 'solidcraft_set_parameter',
      description: 'Create or change a user parameter and re-evaluate the timeline. `value` is a number (mm) or an expression ("40 mm", "width * 2", "30 deg"). Returns the new value, the features recomputed and any features that now fail.',
      parameters: {
        name: { type: 'string', required: true, description: 'Parameter name' },
        value: { oneOf: [{ type: 'number' }, { type: 'string' }], required: true, description: 'Number or expression' },
        unit: { type: 'string', description: 'mm, deg or "" (unitless); default from the expression' },
        comment: { type: 'string', description: 'Comment shown in the parameters table' },
      },
      output: { schema: json, render: text },
      execute: async (args, exec) => await run(exec, 'solidcraft_set_parameter', engine('parameters.change', { ...pick(args as JsonObject, ['name', 'unit', 'comment']), expression: args.value })),
      presentCall: args => present(`SolidCraft: ${args.name} = ${args.value}`, args as JsonObject),
    }),
    defineTool({
      name: 'solidcraft_undo', description: 'Undo the last change to the design.', parameters: {},
      output: { schema: json, render: text },
      execute: async (_args, exec) => await run(exec, 'solidcraft_undo', engine('edit.undo', {})),
      presentCall: () => present('SolidCraft: undo', {}),
    }),
    defineTool({
      name: 'solidcraft_redo', description: 'Redo the last undone change.', parameters: {},
      output: { schema: json, render: text },
      execute: async (_args, exec) => await run(exec, 'solidcraft_redo', engine('edit.redo', {})),
      presentCall: () => present('SolidCraft: redo', {}),
    }),
    defineTool({
      name: 'solidcraft_new_design',
      description: 'Start a new, empty design (unsaved changes to the current one are discarded).',
      parameters: { name: { type: 'string', description: 'Design name (default Untitled)' } },
      output: { schema: json, render: text },
      execute: async (args, exec) => await run(exec, 'solidcraft_new_design', engine('file.new', pick(args as JsonObject, ['name']))),
      presentCall: args => present('SolidCraft: new design', args as JsonObject),
    }),
    defineTool({
      name: 'solidcraft_screenshot',
      description: 'Look at the design: a PNG of the SolidCraft tab as the user sees it. `view` first turns the camera to a standard view (iso, home, front, back, top, bottom, left, right, fit). Needs a model that reads images; otherwise use solidcraft_inspect_design or solidcraft_measure.',
      parameters: { view: { type: 'string', description: 'Standard view: iso, home, front, back, top, bottom, left, right, fit' } },
      output: { schema: json, render: renderImage },
      async execute(args, exec) {
        const agent = agentOf(exec, 'solidcraft_screenshot')
        await requireImageInput(ctx, agent, exec.signal, 'solidcraft_inspect_design or solidcraft_measure')
        if (args.view !== undefined) {
          await call(agent, 'ui.view', { view: args.view }, exec.signal)
          if (args.view !== 'fit' && args.view !== 'home') await call(agent, 'ui.view', { view: 'fit' }, exec.signal)
        }
        const path = `${HOST_DIR}screenshot.png`
        const shot = await call(agent, 'ui.screenshot', { path }, exec.signal)
        const file = await readHostFile(call, agent, path, undefined, exec.signal, 'solidcraft_screenshot', 'Use solidcraft_inspect_design or solidcraft_measure to verify the model instead of retrying solidcraft_screenshot.')
        const size = (key: string) => shot !== null && typeof shot === 'object' && !Array.isArray(shot) && typeof shot[key] === 'number' ? shot[key] : 0
        return await admitPng(ctx, base64Field(file, 'data'), size('width'), size('height'))
      },
      presentCall: args => present('SolidCraft: screenshot', args as JsonObject),
    }),
    defineTool({
      name: 'solidcraft_export',
      description: 'Export bodies to a workspace file: STEP (.step/.stp), IGES (.iges/.igs), 3MF (.3mf), binary STL (.stl), ASCII STL (format stla), OBJ or GLB (.glb: binary glTF). The format comes from the extension unless given. `path` is relative to the working directory.',
      parameters: {
        path: { type: 'string', required: true, description: 'Output file in the workspace' },
        format: { type: 'string', enum: Object.keys(EXPORT_FORMATS), description: 'Default: from the extension' },
        bodies: { type: 'array', items: { type: 'string' }, description: 'Body names (default: all)' },
        quality: { type: 'string', enum: ['standard', 'fine', 'finest'], description: 'Mesh formats: how closely the mesh follows curved faces (default standard)' },
      },
      output: { schema: json, render: text },
      async execute(args, exec) {
        const agent = agentOf(exec, 'solidcraft_export')
        const lower = args.path.toLowerCase()
        const format = args.format ?? Object.keys(EXPORT_FORMATS).find(key => lower.endsWith(EXPORT_FORMATS[key] ?? '\0'))
        if (format === undefined) throw new ToolArgsError([`path must end with one of ${[...new Set(Object.values(EXPORT_FORMATS))].join(', ')}, or give format`])
        const target = await workspaceTarget(ctx, agent, args.path, [...new Set(Object.values(EXPORT_FORMATS))], exec.signal)
        const scratch = `${HOST_DIR}export${EXPORT_FORMATS[format] ?? '.bin'}`
        const result = await call(agent, 'engine.execute', { command: 'file.export', params: { path: scratch, format, ...pick(args as JsonObject, ['bodies', 'quality']) } }, exec.signal)
        const file = await readHostFile(call, agent, scratch, limits.maxModelBytes, exec.signal, 'solidcraft_export', 'Save the design as .sc with solidcraft_save instead; do not retry solidcraft_export.')
        const bytes = Buffer.from(base64Field(file, 'data'), 'base64')
        await writeWorkspaceFile(ctx, agent, target, bytes, exec.signal)
        return { exported: target.displayPath, format, bytes: bytes.byteLength, result }
      },
      presentCall: args => present(`SolidCraft: export ${args.path}`, args as JsonObject),
    }),
    defineTool({
      name: 'solidcraft_open',
      description: 'Open a workspace file in SolidCraft, replacing the current design: a .sc design (as saved by solidcraft_save), a STEP file (.step/.stp: a new design whose bodies come from the file) or a mesh (.3mf/.stl/.obj/.glb: mesh bodies). `path` is relative to the working directory.',
      parameters: { path: { type: 'string', required: true, description: 'Workspace file to open' } },
      output: { schema: json, render: text },
      async execute(args, exec) {
        const agent = agentOf(exec, 'solidcraft_open')
        const target = await workspaceTarget(ctx, agent, args.path, ['.sc', ...IMPORT_EXTENSIONS], exec.signal)
        const bytes = await readWorkspaceFile(ctx, target, limits.maxModelBytes, exec.signal)
        const name = target.displayPath.split(/[\\/]/).pop() ?? 'Design'
        if (args.path.toLowerCase().endsWith('.sc')) {
          return await call(agent, 'document.import', { text: Buffer.from(bytes).toString('utf8'), name: name.replace(/\.sc$/i, '') }, exec.signal)
        }
        const scratch = `${HOST_DIR}open-${name.replace(/[^\w.-]/g, '_')}`
        await call(agent, 'file.write', { path: scratch, data: Buffer.from(bytes).toString('base64') }, exec.signal)
        return await call(agent, 'engine.execute', { command: 'doc.open', params: { path: scratch } }, exec.signal)
      },
      presentCall: args => present(`SolidCraft: open ${args.path}`, args as JsonObject),
    }),
    defineTool({
      name: 'solidcraft_save',
      description: 'Save the design, with its timeline and parameters, as a .sc design file in the workspace (relative to the working directory), replacing any file there. solidcraft_open reopens it.',
      parameters: { path: { type: 'string', required: true, description: 'Workspace .sc file' } },
      output: { schema: json, render: text },
      async execute(args, exec) {
        const agent = agentOf(exec, 'solidcraft_save')
        const target = await workspaceTarget(ctx, agent, args.path, ['.sc'], exec.signal)
        const kept = await call(agent, 'document.export', {}, exec.signal)
        const bytes = Buffer.from(designText(kept), 'utf8')
        if (bytes.byteLength > limits.maxModelBytes) throw new CraftError('SOLIDCRAFT_DESIGN_TOO_LARGE', `The design is ${bytes.byteLength} bytes, over the ${limits.maxModelBytes}-byte limit`)
        await writeWorkspaceFile(ctx, agent, target, bytes, exec.signal)
        const revision = kept !== null && typeof kept === 'object' && !Array.isArray(kept) ? kept.revision ?? null : null
        if (revision !== null) await call(agent, 'document.saved', { revision }, exec.signal)
        return { saved: target.displayPath, bytes: bytes.byteLength }
      },
      presentCall: args => present(`SolidCraft: save ${args.path}`, args as JsonObject),
    }),
  ]
  return tools
}

/**
 * Build `solidcraft_insert_cadcraft_drawing`, registered only while CadCraft is loaded.
 * @param call - runs one control method in the calling Agent's SolidCraft tab.
 * @param cadcraft - reads the calling Agent's CadCraft drawing as DXF text.
 * @returns the tool definition.
 */
export function insertCadcraftDrawingTool(call: SolidcraftCall, cadcraft: CadcraftDxf): ToolDefinition {
  return defineTool({
    name: 'solidcraft_insert_cadcraft_drawing',
    description: 'Bring the drawing open in the CadCraft tab into SolidCraft as a sketch (lines, arcs, circles and polylines; text, dimensions and hatches are left out), ready to extrude. `plane` is the sketch plane (default XY); `at` moves the drawing\'s origin and `scale` resizes it.',
    parameters: {
      plane: { type: 'string', description: 'XY (default), XZ or YZ' },
      at: { type: 'array', items: { type: 'number' }, description: '[x, y] offset of the drawing in mm' },
      scale: { type: 'number', description: 'Scale factor (default 1)' },
    },
    output: { schema: json, render: text },
    async execute(args, exec) {
      const agent = agentOf(exec, 'solidcraft_insert_cadcraft_drawing')
      const dxf = await cadcraft(agent, exec.signal)
      return await call(agent, 'engine.execute', { command: 'sketch.insert_dxf', params: { text: dxf, ...pick(args as JsonObject, ['plane', 'at', 'scale']) } }, exec.signal)
    },
    presentCall: args => present('SolidCraft: insert CadCraft drawing', args as JsonObject),
  })
}

async function readHostFile(
  call: SolidcraftCall,
  agent: Agent,
  path: string,
  max: number | undefined,
  signal: AbortSignal,
  toolName: string,
  guidance: string,
): Promise<JsonValue> {
  try {
    const params: JsonObject = max === undefined ? { path } : { path, max }
    return await call(agent, 'file.read', params, signal)
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error)
    if (message.includes('unknown method') && message.includes('file.read')) {
      throw new CraftError('SOLIDCRAFT_UNSUPPORTED', `${toolName} is unavailable in the bundled SolidCraft 0.53.0 web build (no file.read method). ${guidance}`)
    }
    throw error
  }
}

function designText(kept: JsonValue): string {
  const value = kept !== null && typeof kept === 'object' && !Array.isArray(kept) ? kept.text : undefined
  if (typeof value !== 'string') throw new CraftError('SOLIDCRAFT_PROTOCOL', 'SolidCraft returned no design text')
  return value
}

/** Every tool name this package registers without CadCraft, in registration order. */
export const SOLIDCRAFT_TOOL_NAMES: readonly string[] = [
  'solidcraft_find_commands', 'solidcraft_describe_command', 'solidcraft_call_command', 'solidcraft_batch', 'solidcraft_inspect_design',
  'solidcraft_measure', 'solidcraft_body_topology', 'solidcraft_set_parameter', 'solidcraft_undo', 'solidcraft_redo',
  'solidcraft_new_design', 'solidcraft_screenshot', 'solidcraft_export', 'solidcraft_open', 'solidcraft_save',
]

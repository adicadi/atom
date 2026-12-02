/** SolidCraft tools route to its control methods, move files through `/dsh/`, and bring CadCraft drawings in. */
import { Buffer } from 'node:buffer'
import { resolve } from 'node:path'
import { afterEach, describe, expect, it } from 'vitest'
import { Context } from '@deepseek-ai/cordis'
import { brandString } from '@deepseek-ai/dsh-brand'
import { Session, type SessionId } from '@deepseek-ai/dsh-session'
import type { ToolDefinition } from '@deepseek-ai/dsh-tools'
import type { JsonValue } from '@deepseek-ai/dsh-util-values'
import SolidcraftBridge, { findCommands, SOLIDCRAFT_TOOL_NAMES } from '../src/index.ts'
import type { SolidcraftRequest } from '../src/types.ts'

const roots: Context[] = []
afterEach(async () => { await Promise.all(roots.splice(0).map(ctx => ctx.fiber.dispose())) })

function fixture(options: { cadcraft?: boolean } = {}) {
  const ctx = new Context(); roots.push(ctx)
  const tools = new Map<string, ToolDefinition>()
  ctx.provide('tools', { register: (tool: ToolDefinition) => { tools.set(tool.name, tool); return () => { tools.delete(tool.name) } } } as never)
  ctx.provide('webServer', { register: () => () => {} } as never)
  const cwd = resolve('/work')
  const files = new Map<string, Uint8Array>([[resolve(cwd, 'part.step'), Buffer.from('ISO-10303-21;')]])
  ctx.provide('workingDirectory', { ensure: async () => cwd } as never)
  ctx.provide('fs', {
    resolve: async (path: string, opts: { cwd: string }) => ({ targetKey: path, displayPath: path, absolute: resolve(opts.cwd, path) }),
    processPath: (target: { absolute: string }) => target.absolute,
    stat: async (target: { absolute: string }) => files.has(target.absolute) ? { type: 'file', size: files.get(target.absolute)?.byteLength, version: '1' } : undefined,
    readBytes: async (target: { absolute: string }) => files.get(target.absolute),
    writeBytes: async (target: { absolute: string }, data: Uint8Array) => { files.set(target.absolute, data) },
  } as never)
  if (options.cadcraft === true) {
    ctx.provide('cadcraft', { request: async () => ({ data: Buffer.from('0\nSECTION\n2\nENTITIES\n0\nENDSEC\n0\nEOF\n').toString('base64') }) } as never)
  }
  const bridge = new SolidcraftBridge(ctx, SolidcraftBridge.Config({ dataRoot: '/unused', requestTimeoutMs: 60_000, maxModelBytes: 1024 * 1024 }))
  const session = Session.create(brandString<SessionId>('s1'))
  const agent = { session, options: {} } as never
  /** Answer every request the tab receives with `answer(request)`, recording each one. */
  const tab = (answer: (request: SolidcraftRequest) => JsonValue) => {
    const seen: SolidcraftRequest[] = []
    const stop = new AbortController()
    void (async () => {
      for await (const request of bridge.follow(session, stop.signal)) {
        seen.push(request)
        await bridge.resolve(session, { requestId: request.requestId, ok: true, result: answer(request) }, stop.signal)
      }
    })()
    return { seen, stop }
  }
  const exec = { agent, signal: new AbortController().signal } as never
  return { ctx, bridge, tools, files, cwd, tab, exec }
}

describe('SolidCraft tools', () => {
  it('registers SolidCraft\'s tool set and routes a command to engine.execute', async () => {
    const { tools, tab, exec } = fixture()
    expect([...tools.keys()]).toEqual(SOLIDCRAFT_TOOL_NAMES)
    const { seen, stop } = tab(() => ({ feature: 'Extrude1' }))
    await expect(tools.get('solidcraft_call_command')!.execute({ id: 'solid.extrude', params: { distance: 3 } }, exec)).resolves.toEqual({ feature: 'Extrude1' })
    expect(seen.map(r => [r.method, r.params])).toEqual([['engine.execute', { command: 'solid.extrude', params: { distance: 3 } }]])
    stop.abort()
  })

  it('exports through /dsh/ into the workspace and opens STEP through file.write and doc.open', async () => {
    const { tools, tab, exec, files, cwd } = fixture()
    const step = Buffer.from('ISO-10303-21;\nEND-ISO-10303-21;\n')
    const { seen, stop } = tab(request => request.method === 'file.read' ? { data: step.toString('base64'), bytes: step.byteLength } : null)
    await tools.get('solidcraft_export')!.execute({ path: 'out/bracket.step' }, exec)
    expect(seen.map(r => r.method)).toEqual(['engine.execute', 'file.read'])
    expect(seen[0]?.params).toMatchObject({ command: 'file.export', params: { path: '/dsh/export.step', format: 'step' } })
    expect(Buffer.from(files.get(resolve(cwd, 'out/bracket.step')) ?? []).toString()).toContain('ISO-10303-21')
    seen.length = 0
    await tools.get('solidcraft_open')!.execute({ path: 'part.step' }, exec)
    expect(seen.map(r => r.method)).toEqual(['file.write', 'engine.execute'])
    expect(seen[1]?.params).toEqual({ command: 'doc.open', params: { path: '/dsh/open-part.step' } })
    stop.abort()
  })

  it('refuses an export path with an unknown extension or outside the working directory', async () => {
    const { tools, exec } = fixture()
    await expect(tools.get('solidcraft_export')!.execute({ path: 'bracket.dwg' }, exec)).rejects.toMatchObject({ name: 'ToolArgsError' })
    await expect(tools.get('solidcraft_export')!.execute({ path: '../bracket.step' }, exec)).rejects.toMatchObject({ name: 'ToolArgsError' })
  })

  it('offers the CadCraft drawing tool only while CadCraft is loaded, and inserts its DXF text', async () => {
    expect(fixture().tools.has('solidcraft_insert_cadcraft_drawing')).toBe(false)
    const { tools, tab, exec } = fixture({ cadcraft: true })
    await new Promise(resolve => setTimeout(resolve, 0))
    const insert = tools.get('solidcraft_insert_cadcraft_drawing')
    expect(insert).toBeDefined()
    const { seen, stop } = tab(() => ({ sketch: 'Sketch1' }))
    await insert!.execute({ plane: 'XY' }, exec)
    expect(seen[0]?.params).toMatchObject({ command: 'sketch.insert_dxf', params: { plane: 'XY' } })
    expect(String((seen[0]?.params.params as { text?: string }).text)).toContain('ENTITIES')
    stop.abort()
  })

  it('ranks commands by words in the id, then the label, then the notes', () => {
    const catalog = [
      { id: 'solid.fillet', label: 'Fillet', params: '{edges, radius}' },
      { id: 'sketch.fillet', label: 'Sketch fillet', params: '{curves, radius}' },
      { id: 'solid.extrude', label: 'Extrude', params: '{distance}' },
    ]
    expect(findCommands(catalog, 'fillet', 5, false).matches.map(m => m.id)).toEqual(['solid.fillet', 'sketch.fillet'])
    expect(findCommands(catalog, 'sketch fillet', 1, false)).toMatchObject({ matches: [{ id: 'sketch.fillet' }], total: 2 })
    expect(findCommands({ commands: catalog }, 'nothing', 5, false).total).toBe(0)
  })
})

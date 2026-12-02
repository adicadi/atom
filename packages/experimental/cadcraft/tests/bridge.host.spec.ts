/** The CadCraft bridge relays each tool call to one tab, and the tools route to CadCraft's control methods. */
import { createHash } from 'node:crypto'
import { mkdtemp, readFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { zipSync, strToU8 } from 'fflate'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Context } from '@deepseek-ai/cordis'
import { brandString } from '@deepseek-ai/dsh-brand'
import { Session, type SessionId } from '@deepseek-ai/dsh-session'
import type { ToolDefinition } from '@deepseek-ai/dsh-tools'
import CadcraftBridge, { CADCRAFT_TOOL_NAMES } from '../src/index.ts'
import { commandMatches, drawingTarget } from '../src/tools.ts'
import type { CadcraftRequest, CadcraftRequestId } from '../src/types.ts'
import { ensureWebBuild, unpack } from '../src/web-build.ts'

const roots: Context[] = []
const dirs: string[] = []
afterEach(async () => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  await Promise.all(roots.splice(0).map(ctx => ctx.fiber.dispose()))
  await Promise.all(dirs.splice(0).map(dir => rm(dir, { recursive: true, force: true })))
})

function fixture(config: { requestTimeoutMs?: number } = {}) {
  const ctx = new Context(); roots.push(ctx)
  const tools = new Map<string, ToolDefinition>()
  ctx.provide('tools', { register: (tool: ToolDefinition) => { tools.set(tool.name, tool); return () => { tools.delete(tool.name) } } } as never)
  const routes: unknown[] = []
  ctx.provide('webServer', { register: (route: unknown) => { routes.push(route); return () => {} } } as never)
  const cwd = resolve('/work')
  ctx.provide('workingDirectory', { ensure: async () => cwd } as never)
  ctx.provide('fs', {
    resolve: async (path: string, opts: { cwd: string }) => ({ targetKey: path, displayPath: path, absolute: resolve(opts.cwd, path) }),
    processPath: (target: { absolute: string }) => target.absolute,
  } as never)
  const bridge = new CadcraftBridge(ctx, CadcraftBridge.Config({ dataRoot: '/unused', requestTimeoutMs: 60_000, maxDrawingBytes: 1024 * 1024, ...config }))
  const agentOf = (id: string) => ({ session: Session.create(brandString<SessionId>(id)), options: {} }) as never
  return { ctx, bridge, tools, routes, agentOf, cwd }
}

/** Take the next request a follower stream yields. */
async function next(stream: AsyncIterator<CadcraftRequest>): Promise<CadcraftRequest> {
  const step = await stream.next()
  if (step.done === true) throw new Error('stream ended')
  return step.value
}

describe('CadcraftBridge', () => {
  it('fails at once when no CadCraft tab follows the Session', async () => {
    const { bridge, agentOf } = fixture()
    await expect(bridge.request(agentOf('s1'), 'drawing.inspect', {}, new AbortController().signal))
      .rejects.toMatchObject({ name: 'ToolContextUnavailableError' })
  })

  it('sends each request to the newest follower only and returns its reply', async () => {
    const { bridge, agentOf } = fixture()
    const agent = agentOf('s1')
    const session = (agent as { session: Session }).session
    const stop = new AbortController()
    const older = bridge.follow(session, stop.signal)[Symbol.asyncIterator]()
    const newer = bridge.follow(session, stop.signal)[Symbol.asyncIterator]()
    const olderNext = older.next()
    const newerNext = next(newer)
    const result = bridge.request(agent, 'engine.execute', { command: 'circle', params: { center: [0, 0], radius: 5 } }, new AbortController().signal)
    const request = await newerNext
    expect(request).toMatchObject({ method: 'engine.execute', params: { command: 'circle' } })
    await bridge.resolve(session, { requestId: request.requestId, ok: true, result: { handle: '2A' } }, new AbortController().signal)
    await expect(result).resolves.toEqual({ handle: '2A' })
    stop.abort()
    await expect(olderNext).resolves.toMatchObject({ done: true })
  })

  it('refuses a reply from another Session and turns a CadCraft error into a tool failure', async () => {
    const { bridge, agentOf } = fixture()
    const agent = agentOf('s1')
    const session = (agent as { session: Session }).session
    const stream = bridge.follow(session, new AbortController().signal)[Symbol.asyncIterator]()
    const pending = next(stream)
    const result = bridge.request(agent, 'engine.execute', { command: 'nope', params: {} }, new AbortController().signal)
    const request = await pending
    const other = Session.create(brandString<SessionId>('s2'))
    await expect(bridge.resolve(other, { requestId: request.requestId, ok: true, result: null }, new AbortController().signal))
      .rejects.toMatchObject({ code: 'cadcraft/unknown-request' })
    await bridge.resolve(session, { requestId: request.requestId, ok: false, error: 'unknown command `nope`' }, new AbortController().signal)
    await expect(result).rejects.toMatchObject({ code: 'CADCRAFT_COMMAND_FAILED', message: 'unknown command `nope`' })
    await expect(bridge.resolve(session, { requestId: brandString<CadcraftRequestId>('late'), ok: true, result: null }, new AbortController().signal))
      .rejects.toMatchObject({ code: 'cadcraft/unknown-request' })
  })

  it('fails a request when its follower disconnects, when it times out, and when it is cancelled', async () => {
    const { bridge, agentOf } = fixture({ requestTimeoutMs: 1000 })
    const agent = agentOf('s1')
    const session = (agent as { session: Session }).session
    const stop = new AbortController()
    const stream = bridge.follow(session, stop.signal)[Symbol.asyncIterator]()
    const first = next(stream)
    const disconnected = bridge.request(agent, 'drawing.inspect', {}, new AbortController().signal)
    await first
    await stream.return?.()
    await expect(disconnected).rejects.toMatchObject({ code: 'CADCRAFT_DISCONNECTED' })

    vi.useFakeTimers()
    const live = bridge.follow(session, new AbortController().signal)[Symbol.asyncIterator]()
    void live.next()
    const timedOut = bridge.request(agent, 'drawing.inspect', {}, new AbortController().signal)
    const timedOutCheck = expect(timedOut).rejects.toMatchObject({ code: 'CADCRAFT_TIMEOUT' })
    await vi.advanceTimersByTimeAsync(1000)
    await timedOutCheck

    const cancel = new AbortController()
    const cancelled = bridge.request(agent, 'drawing.inspect', {}, cancel.signal)
    cancel.abort(new Error('stopped'))
    await expect(cancelled).rejects.toThrow('stopped')
  })
})

describe('CadCraft tools', () => {
  it('registers CadCraft\'s tool set and routes a call to its control method', async () => {
    const { bridge, tools, agentOf, routes } = fixture()
    expect([...tools.keys()]).toEqual(CADCRAFT_TOOL_NAMES)
    expect(tools.size).toBe(15)
    expect(routes).toHaveLength(1)
    const agent = agentOf('s1')
    const session = (agent as { session: Session }).session
    const stream = bridge.follow(session, new AbortController().signal)[Symbol.asyncIterator]()
    const pending = next(stream)
    const run = tools.get('cadcraft_query_entities')!.execute({ layer: 'Holes' }, { agent, signal: new AbortController().signal } as never)
    const request = await pending
    expect(request).toMatchObject({ method: 'engine.execute', params: { command: 'entities', params: { layer: 'Holes' } } })
    await bridge.resolve(session, { requestId: request.requestId, ok: true, result: { count: 0 } }, new AbortController().signal)
    await expect(run).resolves.toEqual({ count: 0 })
  })

  it('filters the command catalog by id, label, or alias', () => {
    expect(commandMatches({ id: 'circle', label: 'Circle', aliases: ['c'] }, 'circ')).toBe(true)
    expect(commandMatches({ id: 'new', label: 'New Drawing...', aliases: ['qnew'] }, 'qnew')).toBe(true)
    expect(commandMatches({ id: 'line', label: 'Line', aliases: ['l'] }, 'arc')).toBe(false)
    expect(commandMatches('line', 'line')).toBe(false)
  })

  it('accepts only .dxf paths inside the working directory', async () => {
    const { ctx, agentOf, cwd } = fixture()
    const signal = new AbortController().signal
    await expect(drawingTarget(ctx, agentOf('s1'), 'plans/plate.dxf', signal)).resolves.toMatchObject({ absolute: join(cwd, 'plans/plate.dxf') })
    await expect(drawingTarget(ctx, agentOf('s1'), 'plate.dwg', signal)).rejects.toMatchObject({ name: 'ToolArgsError' })
    await expect(drawingTarget(ctx, agentOf('s1'), '../outside.dxf', signal)).rejects.toMatchObject({ name: 'ToolArgsError' })
    await expect(drawingTarget(ctx, agentOf('s1'), '/etc/plate.dxf', signal)).rejects.toMatchObject({ name: 'ToolArgsError' })
  })
})

describe('CadCraft web build', () => {
  const archive = zipSync({ 'cadcraft-web-9.9.9/index.html': strToU8('<html>'), 'cadcraft-web-9.9.9/app.wasm': strToU8('wasm') })
  const asset = {
    version: '9.9.9', url: 'https://example.invalid/cadcraft-web-9.9.9.zip', root: 'cadcraft-web-9.9.9',
    bytes: archive.byteLength, sha256: createHash('sha256').update(archive).digest('hex'),
  }

  it('downloads once, verifies the archive, and unpacks its root', async () => {
    const dataRoot = await mkdtemp(join(tmpdir(), 'dsh-cadcraft-')); dirs.push(dataRoot)
    const fetch = vi.fn(async () => new Response(archive))
    vi.stubGlobal('fetch', fetch)
    const directory = await ensureWebBuild(dataRoot, asset, new AbortController().signal)
    expect(await readFile(join(directory, 'index.html'), 'utf8')).toBe('<html>')
    await ensureWebBuild(dataRoot, asset, new AbortController().signal)
    expect(fetch).toHaveBeenCalledOnce()
  })

  it('refuses an archive whose digest differs and an entry that leaves the directory', async () => {
    const dataRoot = await mkdtemp(join(tmpdir(), 'dsh-cadcraft-')); dirs.push(dataRoot)
    vi.stubGlobal('fetch', vi.fn(async () => new Response(archive)))
    await expect(ensureWebBuild(dataRoot, { ...asset, sha256: '0'.repeat(64) }, new AbortController().signal)).rejects.toThrow('SHA-256')
    const escaping = zipSync({ 'cadcraft-web-9.9.9/index.html': strToU8('<html>'), 'cadcraft-web-9.9.9/../../evil.txt': strToU8('x') })
    await expect(unpack(escaping, 'cadcraft-web-9.9.9', join(dataRoot, 'out'))).rejects.toThrow('escapes')
  })
})

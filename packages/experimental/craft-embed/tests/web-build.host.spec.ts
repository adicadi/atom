/** The pinned web build downloads once, verifies, unpacks safely, and gains Brotli copies. */
import { createHash } from 'node:crypto'
import { access, mkdtemp, readFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { brotliDecompressSync } from 'node:zlib'
import { strToU8, zipSync } from 'fflate'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ensureWebBuild, unpack } from '../src/web-build.ts'

const dirs: string[] = []
afterEach(async () => {
  vi.unstubAllGlobals()
  await Promise.all(dirs.splice(0).map(dir => rm(dir, { recursive: true, force: true })))
})

describe('web build', () => {
  const archive = zipSync({ 'cadcraft-web-9.9.9/index.html': strToU8('<html>'), 'cadcraft-web-9.9.9/app.wasm': strToU8('wasm') })
  const asset = {
    version: '9.9.9', url: 'https://example.invalid/cadcraft-web-9.9.9.zip', root: 'cadcraft-web-9.9.9',
    bytes: archive.byteLength, sha256: createHash('sha256').update(archive).digest('hex'),
  }

  it('downloads once, verifies the archive, and unpacks its root with Brotli copies', async () => {
    const dataRoot = await mkdtemp(join(tmpdir(), 'dsh-craft-')); dirs.push(dataRoot)
    const fetch = vi.fn(async () => new Response(archive))
    vi.stubGlobal('fetch', fetch)
    const directory = await ensureWebBuild('Test', dataRoot, asset, new AbortController().signal)
    expect(await readFile(join(directory, 'index.html'), 'utf8')).toBe('<html>')
    expect(brotliDecompressSync(await readFile(join(directory, 'app.wasm.br'))).toString()).toBe('wasm')
    await expect(access(join(directory, 'index.html.br'))).rejects.toThrow()
    await ensureWebBuild('Test', dataRoot, asset, new AbortController().signal)
    expect(fetch).toHaveBeenCalledOnce()
  })

  it('refuses an archive whose digest differs and an entry that leaves the directory', async () => {
    const dataRoot = await mkdtemp(join(tmpdir(), 'dsh-craft-')); dirs.push(dataRoot)
    vi.stubGlobal('fetch', vi.fn(async () => new Response(archive)))
    await expect(ensureWebBuild('Test', dataRoot, { ...asset, sha256: '0'.repeat(64) }, new AbortController().signal)).rejects.toThrow('SHA-256')
    const escaping = zipSync({ 'cadcraft-web-9.9.9/index.html': strToU8('<html>'), 'cadcraft-web-9.9.9/../../evil.txt': strToU8('x') })
    await expect(unpack('Test', escaping, 'cadcraft-web-9.9.9', join(dataRoot, 'out'))).rejects.toThrow('escapes')
  })
})

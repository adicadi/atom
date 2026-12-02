/** Download, verify, and unpack the pinned CadCraft web build on first use. */
import { createHash, randomUUID } from 'node:crypto'
import { mkdir, readFile, rename, rm, writeFile } from 'node:fs/promises'
import { dirname, isAbsolute, join, normalize, sep } from 'node:path'
import { unzipSync } from 'fflate'

/** The pinned release archive, as `runtime/asset.json` records it. */
export interface CadcraftWebAsset {
  /** CadCraft release version; names the unpacked directory. */
  readonly version: string
  /** Release archive URL. */
  readonly url: string
  /** Exact archive size in bytes. */
  readonly bytes: number
  /** Lowercase hex SHA-256 of the archive, from the release's `SHA256SUMS.txt`. */
  readonly sha256: string
  /** Top-level directory inside the archive that holds `index.html`. */
  readonly root: string
}

/** Marker written last; its content is the archive digest the directory was unpacked from. */
const COMPLETE_MARKER = '.cadcraft-complete'

/**
 * Return the unpacked build directory under `dataRoot`, downloading and unpacking the archive
 * when the directory is missing or was unpacked from another archive. The archive must match the
 * pinned size and SHA-256 before anything is unpacked, and every entry must stay inside the
 * archive root; a failure leaves no partial directory behind.
 * @param dataRoot - directory the plugin owns for downloaded data.
 * @param asset - pinned archive description.
 * @param signal - cancels the download.
 * @returns absolute path of the directory holding `index.html`.
 */
export async function ensureWebBuild(dataRoot: string, asset: CadcraftWebAsset, signal: AbortSignal): Promise<string> {
  const directory = join(dataRoot, `web-${asset.version}`)
  if (await readMarker(directory) === asset.sha256) return directory
  await mkdir(dataRoot, { recursive: true })
  const archive = await download(asset, signal)
  const staging = `${directory}.${randomUUID()}.tmp`
  try {
    await unpack(archive, asset.root, staging)
    await writeFile(join(staging, COMPLETE_MARKER), asset.sha256)
    await rm(directory, { recursive: true, force: true })
    await rename(staging, directory)
  } finally {
    await rm(staging, { recursive: true, force: true })
  }
  return directory
}

async function readMarker(directory: string): Promise<string | undefined> {
  try {
    return await readFile(join(directory, COMPLETE_MARKER), 'utf8')
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code === 'ENOENT') return undefined
    throw error
  }
}

async function download(asset: CadcraftWebAsset, signal: AbortSignal): Promise<Uint8Array> {
  const response = await fetch(asset.url, { signal })
  if (!response.ok) {
    await response.body?.cancel()
    throw new Error(`CadCraft web build download failed: HTTP ${response.status} from ${new URL(asset.url).origin}`)
  }
  const archive = new Uint8Array(await response.arrayBuffer())
  if (archive.byteLength !== asset.bytes || createHash('sha256').update(archive).digest('hex') !== asset.sha256) {
    throw new Error(`CadCraft web build ${asset.version} failed its size or SHA-256 check`)
  }
  return archive
}

/**
 * Write the entries under `root/` into `destination`, refusing any entry whose path would leave it.
 * @param archive - verified zip bytes.
 * @param root - archive directory to unpack.
 * @param destination - new directory to create.
 * @returns when every file is written.
 */
export async function unpack(archive: Uint8Array, root: string, destination: string): Promise<void> {
  const prefix = `${root}/`
  const entries = unzipSync(archive, { filter: file => file.name.startsWith(prefix) && !file.name.endsWith('/') })
  if (!Object.hasOwn(entries, `${prefix}index.html`)) throw new Error(`CadCraft web build has no ${prefix}index.html`)
  for (const [name, data] of Object.entries(entries)) {
    const relative = normalize(name.slice(prefix.length))
    if (isAbsolute(relative) || relative.split(sep).includes('..')) {
      throw new Error(`CadCraft web build entry escapes its directory: ${name}`)
    }
    const path = join(destination, relative)
    await mkdir(dirname(path), { recursive: true })
    await writeFile(path, data)
  }
}

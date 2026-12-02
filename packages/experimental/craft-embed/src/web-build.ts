/** Download, verify, and unpack a pinned web build of an embedded app on first use. */
import { createHash, randomUUID } from 'node:crypto'
import { mkdir, readFile, rename, rm, writeFile } from 'node:fs/promises'
import { dirname, isAbsolute, join, normalize, sep } from 'node:path'
import { promisify } from 'node:util'
import { brotliCompress, constants } from 'node:zlib'
import { unzipSync } from 'fflate'

const compress = promisify(brotliCompress)

/** A pinned release archive, as an app package's `runtime/asset.json` records it. */
export interface CraftWebAsset {
  /** Release version; names the unpacked directory. */
  readonly version: string
  /** Release archive URL. */
  readonly url: string
  /** Exact archive size in bytes. */
  readonly bytes: number
  /** Lowercase hex SHA-256 of the archive. */
  readonly sha256: string
  /** Top-level directory inside the archive that holds `index.html`. */
  readonly root: string
}

/** Marker written last; its content is the archive digest the directory was unpacked from. */
const COMPLETE_MARKER = '.craft-complete'

/** Files large enough that the route serves a Brotli copy written at unpack time. */
export const PRECOMPRESSED = /\.(?:wasm|js)$/

/**
 * Return the unpacked build directory under `dataRoot`, downloading and unpacking the archive
 * when the directory is missing or was unpacked from another archive. The archive must match the
 * pinned size and SHA-256 before anything is unpacked, and every entry must stay inside the
 * archive root; a failure leaves no partial directory behind.
 * @param app - app name for diagnostics, such as `CadCraft`.
 * @param dataRoot - directory the plugin owns for downloaded data.
 * @param asset - pinned archive description.
 * @param signal - cancels the download.
 * @returns absolute path of the directory holding `index.html`.
 */
export async function ensureWebBuild(app: string, dataRoot: string, asset: CraftWebAsset, signal: AbortSignal): Promise<string> {
  const directory = join(dataRoot, `web-${asset.version}`)
  if (await readMarker(directory) === asset.sha256) return directory
  await mkdir(dataRoot, { recursive: true })
  const archive = await download(app, asset, signal)
  const staging = `${directory}.${randomUUID()}.tmp`
  try {
    await unpack(app, archive, asset.root, staging)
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

async function download(app: string, asset: CraftWebAsset, signal: AbortSignal): Promise<Uint8Array> {
  const response = await fetch(asset.url, { signal })
  if (!response.ok) {
    await response.body?.cancel()
    throw new Error(`${app} web build download failed: HTTP ${response.status} from ${new URL(asset.url).origin}`)
  }
  const archive = new Uint8Array(await response.arrayBuffer())
  if (archive.byteLength !== asset.bytes || createHash('sha256').update(archive).digest('hex') !== asset.sha256) {
    throw new Error(`${app} web build ${asset.version} failed its size or SHA-256 check`)
  }
  return archive
}

/**
 * Write the entries under `root/` into `destination`, refusing any entry whose path would leave it,
 * and a Brotli copy (`<name>.br`) beside each WASM and JavaScript file.
 * @param app - app name for diagnostics.
 * @param archive - verified zip bytes.
 * @param root - archive directory to unpack.
 * @param destination - new directory to create.
 * @returns when every file is written.
 */
export async function unpack(app: string, archive: Uint8Array, root: string, destination: string): Promise<void> {
  const prefix = `${root}/`
  const entries = unzipSync(archive, { filter: file => file.name.startsWith(prefix) && !file.name.endsWith('/') })
  if (!Object.hasOwn(entries, `${prefix}index.html`)) throw new Error(`${app} web build has no ${prefix}index.html`)
  for (const [name, data] of Object.entries(entries)) {
    const relative = normalize(name.slice(prefix.length))
    if (isAbsolute(relative) || relative.split(sep).includes('..')) {
      throw new Error(`${app} web build entry escapes its directory: ${name}`)
    }
    const path = join(destination, relative)
    await mkdir(dirname(path), { recursive: true })
    await writeFile(path, data)
    if (PRECOMPRESSED.test(path)) {
      await writeFile(`${path}.br`, await compress(data, { params: { [constants.BROTLI_PARAM_QUALITY]: 5 } }))
    }
  }
}

/** Where an app's web build comes from: a configured directory, or the pinned archive under `dataRoot`. */
export interface CraftWebBuildSource {
  /** Directory the plugin owns for downloaded data. */
  readonly dataRoot: string
  /** An already-unpacked build (the directory holding `index.html`); skips the download. */
  readonly webBuildDirectory?: string | undefined
}

/**
 * Make the loader an app's route calls: the configured directory, or the pinned archive downloaded
 * once; a failed download is retried on the next call.
 * @param app - app name for diagnostics.
 * @param source - configured directory and data root.
 * @param asset - URL of the package's `runtime/asset.json`.
 * @returns a function resolving to the build directory.
 */
export function pinnedWebBuild(app: string, source: CraftWebBuildSource, asset: URL): () => Promise<string> {
  let build: Promise<string> | undefined
  return () => {
    if (source.webBuildDirectory !== undefined) return Promise.resolve(source.webBuildDirectory)
    build ??= readFile(asset, 'utf8')
      .then(text => ensureWebBuild(app, source.dataRoot, JSON.parse(text) as CraftWebAsset, AbortSignal.timeout(20 * 60_000)))
      .catch((error: unknown) => { build = undefined; throw error })
    return build
  }
}

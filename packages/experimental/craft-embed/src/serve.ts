/** The owner-only route that serves an embedded app's unpacked web build. */
import { createReadStream } from 'node:fs'
import { stat } from 'node:fs/promises'
import type { IncomingMessage, ServerResponse } from 'node:http'
import { join, normalize, sep } from 'node:path'
import type { Context } from '@deepseek-ai/cordis'
import type {} from '@deepseek-ai/dsh-host-webserver'
import { PRECOMPRESSED } from './web-build.ts'

type Static = (req: IncomingMessage, res: ServerResponse, next: (error?: unknown) => void) => void

/** What one app's route serves. */
export interface CraftRouteOptions {
  /** App name for diagnostics. */
  readonly app: string
  /** Absolute route path without a trailing slash, such as `/cadcraft/app`. */
  readonly path: string
  /** The unpacked build directory; called on the first request, which waits for it. */
  root(): Promise<string>
}

/**
 * Serve the app's build under `options.path` to the owner only, GET and HEAD only. WASM is served
 * as `application/wasm`, hashed assets are cached for a year, `index.html` is revalidated, and a
 * client that accepts Brotli gets the `.br` copy of a WASM or JavaScript file.
 * @param ctx - Host context holding `webServer`.
 * @param options - app name, route path, and build directory.
 * @returns disposer that removes the route.
 */
export function serveWebBuild(ctx: Context, options: CraftRouteOptions): () => void {
  let loading: Promise<{ root: string; serve: Static }> | undefined
  const load = async () => {
    const root = await options.root()
    const { default: serveStatic } = await import('serve-static')
    const serve = serveStatic(root, {
      index: false, redirect: false, fallthrough: true, dotfiles: 'ignore',
      setHeaders: (res, path) => { headers(res, path) },
    })
    return { root, serve }
  }
  return ctx.webServer.register({
    kind: 'prefix', path: options.path, auth: 'required',
    handler: async (req, res, peer) => {
      if (!ownerRead(req, res, peer?.principal.kind)) return
      let build
      try {
        loading ??= load().catch((error: unknown) => { loading = undefined; throw error })
        build = await loading
      } catch (error) {
        ctx.logger.warn(`${options.app}: the web build is unavailable`, error)
        res.writeHead(503, { 'content-type': 'text/plain; charset=utf-8', 'cache-control': 'no-store' })
          .end(`The ${options.app} web build could not be downloaded. Check the network, or set webBuildDirectory to an unpacked build.`)
        return
      }
      const url = new URL(req.url ?? '/', 'http://craft.invalid')
      let relative: string
      try { relative = decodeURIComponent(url.pathname.slice(options.path.length)) || '/' } catch (_malformed) {
        // A percent sequence that is not UTF-8 names no file.
        res.writeHead(400).end()
        return
      }
      if (await sendBrotli(req, res, build.root, relative)) return
      req.url = `${relative}${url.search}`
      build.serve(req, res, (error?: unknown) => {
        if (error !== undefined) {
          ctx.logger.warn(`${options.app}: asset request failed`, error)
          if (res.headersSent) res.destroy()
          else res.writeHead(500).end()
        } else res.writeHead(404).end()
      })
    },
  })
}

/** Answer 403 to anyone but the owner and 405 to anything but GET and HEAD; true lets the request through. */
function ownerRead(req: IncomingMessage, res: ServerResponse, principal: string | undefined): boolean {
  const refusal = principal !== 'owner' ? { status: 403, headers: { 'cache-control': 'no-store' } }
    : req.method === 'GET' || req.method === 'HEAD' ? undefined
      : { status: 405, headers: { allow: 'GET, HEAD' } }
  if (refusal !== undefined) res.writeHead(refusal.status, refusal.headers).end()
  return refusal === undefined
}

function headers(res: ServerResponse, path: string): void {
  res.setHeader('X-Content-Type-Options', 'nosniff')
  if (path.endsWith('.wasm')) res.setHeader('Content-Type', 'application/wasm')
  else if (path.endsWith('.js')) res.setHeader('Content-Type', 'text/javascript; charset=utf-8')
  res.setHeader('Cache-Control', path.endsWith('.html') ? 'no-cache' : 'public, max-age=31536000, immutable')
}

/** Send `<file>.br` when the client accepts Brotli and the copy exists; false lets serve-static answer. */
async function sendBrotli(req: IncomingMessage, res: ServerResponse, root: string, relative: string): Promise<boolean> {
  if (!PRECOMPRESSED.test(relative) || !/\bbr\b/.test(req.headers['accept-encoding'] ?? '')) return false
  const file = normalize(join(root, relative))
  if (!file.startsWith(root + sep)) return false
  const info = await stat(`${file}.br`).catch(() => undefined)
  if (info === undefined || !info.isFile()) return false
  headers(res, file)
  res.writeHead(200, { 'content-encoding': 'br', 'content-length': info.size, vary: 'Accept-Encoding' })
  if (req.method === 'HEAD') res.end()
  else createReadStream(`${file}.br`).pipe(res)
  return true
}

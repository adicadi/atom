#!/usr/bin/env node
/**
 * One-command launcher for AtomLine:
 * 1. Starts the AtomLine factory bridge + dashboard on http://127.0.0.1:8765
 *    (unless Webots or another bridge is already listening on port 8765).
 * 2. Starts the Atom Web UI on http://127.0.0.1:3080.
 */

import { spawn } from 'node:child_process'
import net from 'node:net'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const bridgePort = Number(process.env.ATOMLINE_PORT ?? 8765)

function isPortOpen(port) {
  return new Promise((resolve) => {
    const socket = net.createConnection({ host: '127.0.0.1', port })
    socket.once('connect', () => { socket.destroy(); resolve(true) })
    socket.once('error', () => { socket.destroy(); resolve(false) })
  })
}

const children = []

function shutdown(signal) {
  for (const child of children) {
    if (!child.killed) child.kill(signal)
  }
}

process.on('SIGINT', () => { shutdown('SIGINT'); process.exit(0) })
process.on('SIGTERM', () => { shutdown('SIGTERM'); process.exit(0) })

const bridgeAlreadyRunning = await isPortOpen(bridgePort)
if (bridgeAlreadyRunning) {
  console.log(`[AtomLine] Bridge already active on http://127.0.0.1:${bridgePort} (e.g. Webots ipr_factory.wbt). Reusing it.`)
} else {
  const bridge = spawn(
    'python3',
    ['atomline/webots/controllers/atomline_ipr_controller/atomline_ipr_controller.py', '--standalone', '--port', String(bridgePort)],
    { cwd: root, stdio: 'inherit' },
  )
  children.push(bridge)
}

console.log(`[AtomLine] Dashboard: http://127.0.0.1:${bridgePort}`)
console.log('[AtomLine] Starting Atom Web UI (http://127.0.0.1:3080)...')

const env = {
  ...process.env,
  PATH: `${path.join(root, 'node_modules', '.bin')}${path.delimiter}${process.env.PATH ?? ''}`,
}
const atomWeb = spawn(
  process.execPath,
  ['--heapsnapshot-near-heap-limit=1', '--report-on-fatalerror', '--import', 'tsx/esm', 'apps/cli/src/bin.ts', 'web', ...process.argv.slice(2)],
  { cwd: root, env, stdio: 'inherit' },
)
children.push(atomWeb)

atomWeb.on('exit', (code) => {
  shutdown('SIGTERM')
  process.exit(code ?? 0)
})

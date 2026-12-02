/**
 * Host building blocks for apps embedded in a right-Sidebar tab and operated by agent tools: the
 * request relay to the tab, the pinned web-build download and its route, and workspace file and
 * image helpers. Each app package keeps its own Remote service, tools, and browser plugin.
 * @module @deepseek-ai/dsh-craft-embed
 */
export { CraftError, CraftRelay } from './relay.ts'
export type { CraftRelayOptions, CraftReply, CraftRequest, JsonObject } from './relay.ts'
export { serveWebBuild } from './serve.ts'
export type { CraftRouteOptions } from './serve.ts'
export { ensureWebBuild, pinnedWebBuild, unpack } from './web-build.ts'
export type { CraftWebAsset, CraftWebBuildSource } from './web-build.ts'
export { admitPng, base64Field, readWorkspaceFile, renderImage, requireImageInput, workspaceTarget, writeWorkspaceFile } from './files.ts'
export type { ImageValue } from './files.ts'

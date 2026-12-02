---
description: "Host building blocks for apps embedded in a right-Sidebar tab and operated by agent tools: request relay, pinned web build, route, and workspace file and image helpers."
kind: "package-reference"
---

# @deepseek-ai/dsh-craft-embed

## Summary

`dsh-craft-embed` holds the Host code that [CadCraft](../cadcraft/README.md) and [SolidCraft](../solidcraft/README.md) share. It relays an agent's tool calls to the app tab of the calling Session, downloads and serves the app's pinned web build, and reads and writes workspace files and model images for the tools. Each app package keeps its own Typert Remote service, tools, and browser plugin.

## Table of Contents

- [Use this package](#use-this-package)
- [Understand the implementation](#understand-the-implementation)
- [Model Experience](#model-experience)
- [Known Limitations and Deferred Work](#known-limitations-and-deferred-work)
- [Dev Note](#dev-note)

-----

<a id="use-this-package"></a>
## Use this package

- `CraftRelay` — give it the app name, failure-code prefix, document noun, and timeout. The app's Remote `follow(session)` yields `relay.follow(session.id, signal)`, its `resolve(session, reply)` calls `relay.resolve(session.id, reply)` and throws its own `<app>/unknown-request` RemoteError when that returns false, and its tools call `relay.request(agent, method, params, signal)`. Call `relay.dispose()` from an unload effect.
- `ensureWebBuild(app, dataRoot, asset, signal)` and `serveWebBuild(ctx, { app, path, root })` — download, verify, and unpack the archive a package's `runtime/asset.json` pins, then serve it to the owner.
- `workspaceTarget`, `readWorkspaceFile`, `writeWorkspaceFile` — workspace files limited to the working directory and given extensions, written under the Session's standing sandbox policy.
- `requireImageInput`, `admitPng`, `renderImage` — image tool results for models that read images.

-----

<a id="understand-the-implementation"></a>
## Understand the implementation

<details>
<summary>Maintainer details — click to expand</summary>

The relay keeps an ordered list of follow streams per Session and sends each request only to the newest. A request is never resent: it fails with `<CODE>_DISCONNECTED` when its stream ends, `<CODE>_TIMEOUT` after the timeout, `<CODE>_COMMAND_FAILED` when the app reports an error, or with the caller's abort reason. A reply from another Session or for a request no longer waiting is refused. Without a follow stream the call fails at once with `ToolContextUnavailableError`.

The download checks the archive's size and SHA-256 before unpacking, refuses entries that leave the archive root, writes a Brotli copy beside each `.wasm` and `.js` file, and marks the directory complete only after every file is written. The route answers only the owner, only GET and HEAD, serves a `.br` copy when the request accepts Brotli, and otherwise serves files with `serve-static`.

</details>

-----

<a id="model-experience"></a>
## Model Experience

None, as the app packages that use this library own their tools and their results.

#### KV Cache effect

None. No model request contains data from this package.

## Known Limitations and Deferred Work

<a id="known-limitations-and-deferred-work"></a>

- **Browser relay per app** — each app's browser plugin keeps its own relay loop, because client bundles may not share runtime code across plugins.
- **No Chinese README** — this package follows the repository's English-only documentation policy.

-----

<a id="dev-note"></a>
### Dev Note

<details>
<summary>Working context for maintainers — click to expand</summary>

None.

</details>

---
description: "CadCraft 2D drafting in a right Sidebar tab, operated live by the agent through CadCraft's own tool set."
kind: "package-reference"
---

# @deepseek-ai/dsh-cadcraft

## Summary

Run [CadCraft](https://github.com/storytold/cadcraft), a 2D AutoCAD-style drafting app, in a right Sidebar tab and let the agent draw in it. Each CadCraft tool call runs in the tab of the calling Session, so the user watches every line, layer, and edit appear. Drawings open from and save to DXF files in the workspace.

## Table of Contents

- [Use this package](#use-this-package)
- [Understand the implementation](#understand-the-implementation)
- [Model Experience](#model-experience)
- [Known Limitations and Deferred Work](#known-limitations-and-deferred-work)
- [Dev Note](#dev-note)

-----

<a id="use-this-package"></a>
## Use this package

Enable the [CadCraft bundle](../cadcraft-bundle/README.md) in Plugins. Ask the agent for a drawing, such as "draw a 100×60 plate with a 20 mm hole in the middle on a red layer called Holes, then save it as plate.dxf". The CadCraft tab opens beside the conversation on the first CadCraft call; the guide also lists it. The first open downloads the pinned CadCraft web build (about 18 MB) from the CadCraft GitHub release, checks its SHA-256, and keeps it under `dataRoot`.

Configuration: `dataRoot` (required; the bundle sets the DSH home `cadcraft` directory), `webBuildDirectory` (an unpacked CadCraft web build to serve instead of downloading), `requestTimeoutMs` (default 60000), and `maxDrawingBytes` (default 64 MiB).

-----

<a id="understand-the-implementation"></a>
## Understand the implementation

The Host plugin is one Typert Remote service, `ctx.cadcraft`. It registers the tools, serves the web build under `/cadcraft/app` to the owner only, and relays requests. The drawing exists only in the tab's CadCraft instance; the Host holds no drawing state.

A tool call becomes one request `{ requestId, method, params, timeoutMs }` for a CadCraft control method (`engine.execute`, `drawing.inspect`, `ui.render`, …). The browser plugin follows `cadcraft.follow(session)` for the on-screen Session and every Session with a CadCraft tab open. The newest follower of a Session receives each request; the bridge never resends one. The browser plugin opens the tab when needed, waits for CadCraft's `cadcraft:ready` message from that same-origin iframe, runs the method through the page API `window.cadcraft.request`, and answers with `cadcraft.resolve(session, reply)`. A request fails when its tab disconnects, when the call is cancelled, or after `requestTimeoutMs`; a later reply is refused with `cadcraft/unknown-request`. A call with no follower fails at once, so headless and SDK runs report that the GUI must show the Session.

The tab title, the guide entry, and the bundle's Plugins icon show CadCraft's mark, redrawn as SVG from its MIT-licensed app icon (`assets/app-icon/cadcraft-1024.png` in storytold/cadcraft).

When CadCraft starts in a tab, the plugin hides the palettes, tool sets, and view cube so the canvas fits the column, and starts a drawing because CadCraft's host mode opens on its Start tab. `cadcraft_open` reads the DXF through the Session's filesystem and posts it as `cadcraft:open`; `cadcraft_save` reads CadCraft's `document.bytes` and writes it through `ctx.fs.writeBytes` under the Session's standing sandbox policy. Both accept only `.dxf` paths inside the working directory.

-----

<a id="model-experience"></a>
## Model Experience

### CadCraft tool schemas

#### What the model sees

The [tool catalog](../../../docs/tool-catalog.md#deepseek-aidsh-cadcraft) owns the exact schemas and descriptions of fifteen tools, CadCraft's own MCP tool set with a `cadcraft_` prefix: `cadcraft_command_line`, `cadcraft_script`, `cadcraft_execute`, `cadcraft_list_commands`, `cadcraft_inspect_drawing`, `cadcraft_query_entities`, `cadcraft_render`, `cadcraft_find_text`, `cadcraft_new_drawing`, `cadcraft_open`, `cadcraft_save`, `cadcraft_cancel`, `cadcraft_screenshot`, `cadcraft_ui_inspect`, and `cadcraft_ui_click`. Results are CadCraft's JSON replies; `cadcraft_render` and `cadcraft_screenshot` return the pixel size and the PNG as an image, and fail with `MODEL_DOES_NOT_SUPPORT_IMAGES` for a model without image input.

#### Token effect

The fifteen schemas add a fixed cost to every request while the bundle is enabled. Results are as large as CadCraft's replies; `cadcraft_list_commands` without a filter returns the whole catalog of about 540 commands, and `cadcraft_inspect_drawing` with `entities` grows with the drawing.

#### KV Cache effect

The schemas are fixed, so they keep the tool prefix stable while the bundle stays enabled; enabling or disabling it changes the tool list and invalidates reuse from that point. Results are appended as ordinary tool results.

## Known Limitations and Deferred Work

<a id="known-limitations-and-deferred-work"></a>

- **2D only** — CadCraft has no 3D solids, so requests for extrusions or booleans cannot be drawn.
- **DXF only** — `cadcraft_save` writes DXF; SVG, PNG, and PDF export are not offered.
- **GUI required** — a Session that no GUI shows has no CadCraft tab, so its CadCraft calls fail.
- **Unsaved drawings** — closing the tab or reloading the page loses changes not saved with `cadcraft_save`.
- **Lexical path check** — the working-directory check does not resolve symbolic links; the sandbox policy, when configured, still fences writes.
- **No Chinese README** — this package follows the repository's English-only documentation policy, so the bilingual README pair is absent.

-----

<a id="dev-note"></a>
### Dev Note

<details>
<summary>Working context for maintainers — click to expand</summary>

None.

</details>

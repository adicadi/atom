---
description: "SolidCraft 3D modelling in a right Sidebar tab, operated live by the agent through SolidCraft's own tool set."
kind: "package-reference"
---

# @deepseek-ai/dsh-solidcraft

## Summary

Run [SolidCraft](https://github.com/tangency-labs/solidcraft), a parametric 3D CAD app, in a right Sidebar tab and let the agent build parts in it. Each SolidCraft tool call runs in the tab of the calling Session, so the user watches every sketch, extrusion, and fillet appear. Designs save to `.sc` files in the workspace; with a web build that has the `file.read` and `file.write` control methods, parts also export to STEP, STL, 3MF, OBJ, and GLB, and screenshots reach the model.

## Table of Contents

- [Use this package](#use-this-package)
- [Understand the implementation](#understand-the-implementation)
- [Model Experience](#model-experience)
- [Known Limitations and Deferred Work](#known-limitations-and-deferred-work)
- [Dev Note](#dev-note)

-----

<a id="use-this-package"></a>
## Use this package

Enable the [SolidCraft bundle](../solidcraft-bundle/README.md) in Plugins. Ask the agent for a part, such as "model a 100×60×3 mm plate with four 6 mm corner holes 10 mm in from each edge". With the [CadCraft bundle](../cadcraft-bundle/README.md) also enabled, the agent can turn the CadCraft drawing into a sketch with `solidcraft_insert_cadcraft_drawing` and extrude it. The SolidCraft tab opens beside the conversation on the first SolidCraft call; the guide also lists it.

Without `webBuildDirectory`, the first open downloads SolidCraft's official 0.53.0 web build (about 87 MB) from its GitHub release, checks its SHA-256, and keeps it under `dataRoot`. That build lacks `file.read` and `file.write`, so `solidcraft_screenshot`, `solidcraft_export`, and opening STEP or mesh files fail; modelling, inspection, and `.sc` save and open work. To enable the rest, build SolidCraft with the two control methods and set `webBuildDirectory` to its unpacked web build.

Configuration: `dataRoot` (required; the bundle sets the DSH home `solidcraft` directory), `webBuildDirectory`, `requestTimeoutMs` (default 120000), and `maxModelBytes` (default 256 MiB).

-----

<a id="understand-the-implementation"></a>
## Understand the implementation

The Host plugin is one Typert Remote service, `ctx.solidcraft`, built on [`@deepseek-ai/dsh-craft-embed`](../craft-embed/README.md): the shared relay sends each tool call to the newest SolidCraft tab following the Session, and the shared route serves the web build under `/solidcraft/app` to the owner only, with Brotli copies of its WASM. The design exists only in the tab; the Host holds no design state.

The browser plugin follows `solidcraft.follow(session)` for the on-screen Session and every Session with a SolidCraft tab open, opens the tab when needed, and loads `solidcraft/app/index.html?embed=editor`. SolidCraft posts no ready message, so a tab is ready once its document has `window.solidcraft` and no loading screen; the plugin then makes sure a design is open and runs each request through `window.solidcraft.request`.

File tools move bytes through SolidCraft's in-memory `/dsh/` folder: `solidcraft_export` runs `file.export` there, reads the file with `file.read`, and writes it to the workspace through `ctx.fs.writeBytes` under the Session's standing sandbox policy; `solidcraft_open` reverses that with `file.write` and `doc.open`. `.sc` designs travel as JSON through `document.export` and `document.import`. Paths must stay inside the working directory.

The tab title and the guide entry show an original mark, a solid block with a drilled hole. SolidCraft's own name, logo, and app icon are covered by its brand licence, which requires the maintainers' written permission for use in another product.

-----

<a id="model-experience"></a>
## Model Experience

### SolidCraft tool schemas

#### What the model sees

The [tool catalog](../../../docs/tool-catalog.md#deepseek-aidsh-solidcraft) owns the exact schemas and descriptions of fifteen tools, SolidCraft's MCP core tool set with a `solidcraft_` prefix plus its file and view tools: `solidcraft_find_commands`, `solidcraft_describe_command`, `solidcraft_call_command`, `solidcraft_batch`, `solidcraft_inspect_design`, `solidcraft_measure`, `solidcraft_body_topology`, `solidcraft_set_parameter`, `solidcraft_undo`, `solidcraft_redo`, `solidcraft_new_design`, `solidcraft_screenshot`, `solidcraft_export`, `solidcraft_open`, and `solidcraft_save`. While the CadCraft plugin is loaded, a sixteenth, `solidcraft_insert_cadcraft_drawing`, inserts the CadCraft drawing as a sketch. Results are SolidCraft's JSON replies; `solidcraft_screenshot` returns the pixel size and the PNG as an image and fails with `MODEL_DOES_NOT_SUPPORT_IMAGES` for a model without image input.

#### Token effect

The schemas add a fixed cost to every request while the bundle is enabled, larger than CadCraft's because `solidcraft_call_command` and `solidcraft_batch` carry SolidCraft's command guidance. `solidcraft_inspect_design` grows with the design; `sketches: false`, `timeline: "summary"`, and `bodies: "names"` keep it small.

#### KV Cache effect

The schemas are fixed, so they keep the tool prefix stable while the bundle stays enabled; enabling or disabling it, or the CadCraft bundle, changes the tool list and invalidates reuse from that point. Results are appended as ordinary tool results.

## Known Limitations and Deferred Work

<a id="known-limitations-and-deferred-work"></a>

- **Official build lacks file methods** — the pinned official build has no `file.read` or `file.write`, so screenshots, export, and STEP or mesh import need a build that adds them.
- **GUI required** — a Session that no GUI shows has no SolidCraft tab, so its SolidCraft calls fail.
- **Unsaved designs** — closing the tab or reloading the page loses changes not saved with `solidcraft_save`.
- **Command search** — `solidcraft_find_commands` ranks `engine.commands` by words in ids, labels, and notes; SolidCraft's own search ranks with more of its command specs.
- **Load cost** — the WASM is about 190 MB in memory per open tab and about 68 MB on the wire with Brotli.
- **Lexical path check** — the working-directory check does not resolve symbolic links.
- **No Chinese README** — this package follows the repository's English-only documentation policy.

-----

<a id="dev-note"></a>
### Dev Note

<details>
<summary>Working context for maintainers — click to expand</summary>

None.

</details>

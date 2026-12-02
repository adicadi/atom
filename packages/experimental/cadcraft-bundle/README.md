---
description: "Enable the CadCraft drafting tab that the agent draws in live from the Plugins page."
kind: "package-bundle"
---

# @deepseek-ai/dsh-cadcraft-bundle

## Summary

Add CadCraft, a 2D AutoCAD-style drafting app, to a right Sidebar tab and let the agent draw, edit, render, and save DXF drawings there while you watch. Enable CadCraft drafting on the Web or Desktop Plugins page; shipped profiles leave it disabled.

## Table of Contents

- [Use this package](#use-this-package)
- [Understand the implementation](#understand-the-implementation)
- [Further Exploration](#further-exploration)
- [Model Experience](#model-experience)
- [Known Limitations and Deferred Work](#known-limitations-and-deferred-work)
- [Dev Note](#dev-note)

-----

<a id="use-this-package"></a>
## Use this package

Open Plugins and enable CadCraft drafting. Ask the agent for a drawing; the CadCraft tab opens beside the conversation on its first CadCraft call. The first open downloads the pinned CadCraft web build, about 18 MB, into the DSH home `cadcraft` directory. The [plugin package](../cadcraft/README.md#use-this-package) lists its configuration.

-----

<a id="understand-the-implementation"></a>
## Understand the implementation

<details>
<summary>Maintainer details — click to expand</summary>

The bundle inserts one row, `@deepseek-ai/dsh-cadcraft`, which carries both the Host plugin and its browser plugin, with `dataRoot` set to `dshHomePath('cadcraft')`.

</details>

-----

<a id="further-exploration"></a>
## Further Exploration

[CadCraft plugin](../cadcraft/README.md) · [CadCraft](https://github.com/storytold/cadcraft)

-----

<a id="model-experience"></a>
## Model Experience

Indirectly, through the [CadCraft tools](../cadcraft/README.md#model-experience).

#### KV Cache effect

Enabling or disabling the bundle adds or removes the CadCraft tool schemas, which changes the tool list from that request on.

## Known Limitations and Deferred Work

<a id="known-limitations-and-deferred-work"></a>

- The bundle has no Chinese README; the repository's English-only documentation policy applies.

-----

<a id="dev-note"></a>
### Dev Note

<details>
<summary>Working context for maintainers — click to expand</summary>

None.

</details>

---
description: "Enable the SolidCraft modelling tab that the agent builds parts in live from the Plugins page."
kind: "package-bundle"
---

# @deepseek-ai/dsh-solidcraft-bundle

## Summary

Add SolidCraft, a parametric 3D CAD app, to a right Sidebar tab and let the agent sketch, extrude, fillet, and drill parts there while you watch. Enable SolidCraft modelling on the Web or Desktop Plugins page; shipped profiles leave it disabled.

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

Open Plugins and enable SolidCraft modelling. Ask the agent for a part; the SolidCraft tab opens beside the conversation on its first SolidCraft call. The first open downloads the pinned SolidCraft web build, about 87 MB, into the DSH home `solidcraft` directory. The [plugin package](../solidcraft/README.md#use-this-package) lists its configuration.

-----

<a id="understand-the-implementation"></a>
## Understand the implementation

<details>
<summary>Maintainer details — click to expand</summary>

The bundle inserts one row, `@deepseek-ai/dsh-solidcraft`, which carries both the Host plugin and its browser plugin, with `dataRoot` set to `dshHomePath('solidcraft')`.

</details>

-----

<a id="further-exploration"></a>
## Further Exploration

[SolidCraft plugin](../solidcraft/README.md) · [SolidCraft](https://github.com/tangency-labs/solidcraft)

-----

<a id="model-experience"></a>
## Model Experience

Indirectly, through the [SolidCraft tools](../solidcraft/README.md#model-experience).

#### KV Cache effect

Enabling or disabling the bundle adds or removes the SolidCraft tool schemas, which changes the tool list from that request on.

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

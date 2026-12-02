---
description: "Tool rows for the flange design agent's MCP server that open its live test-loop dashboard and final report in the right Sidebar Browser tab."
kind: "package-reference"
---

# @deepseek-ai/dsh-flange-dashboard

## Summary

Show the flange design agent's work beside the conversation. The agent is the stdio MCP server `flange`, whose tools reach the model as `mcp__flange__*`. When `mcp__flange__start_flange_run` settles, its row opens the live design-test loop dashboard from the result's `dashboard_url` in a right Sidebar Browser tab of the calling Session. When `mcp__flange__finalize_flange_run` settles, its row opens the final report from `report_url` the same way. Each row also offers a button to reopen the link and shows the raw result.

## Table of Contents

- [Use this package](#use-this-package)
- [Understand the implementation](#understand-the-implementation)
- [Model Experience](#model-experience)
- [Known Limitations and Deferred Work](#known-limitations-and-deferred-work)
- [Dev Note](#dev-note)

-----

<a id="use-this-package"></a>
## Use this package

Add the plugin and the Sidebar Browser to a Web profile patch, together with the `flange` MCP server entry:

```yaml
- insert:
    - id: flange-dashboard
      name: '@deepseek-ai/dsh-flange-dashboard'
- id: ui-sidebar-browser
  disabled: false
```

The plugin has no configuration. Without `ui-sidebar-browser` the `browser` tab kind is not registered and opening has no effect.

-----

<a id="understand-the-implementation"></a>
## Understand the implementation

The Host face is an empty `apply`; all behavior is in the Client face. Each registration injects the row's link specification and an opener bound to the row's Session, which calls `ctx.sidebarRight.openTabIn(sessionId, 'browser', { params: { url } })`. The row reads the URL from the settled result text, as JSON (top level or under `result`) or by field pattern, and accepts only `http://127.0.0.1:<port>/` and `http://localhost:<port>/` URLs. A row opens its link automatically at most once, and only when it mounted before the call settled; a row that mounts already settled, as when a Session reloads or a collapsed Turn expands, only shows the button. A failed call shows the first line of its result and opens nothing.

-----

<a id="model-experience"></a>
## Model Experience

None, as the plugin only changes how two existing tool calls render for the user and registers no tools, prompts or Session events.

#### KV Cache effect

None; opening Sidebar tabs does not change model requests.

## Known Limitations and Deferred Work

- **Fixed server name** - the rows are keyed to `mcp__flange__start_flange_run` and `mcp__flange__finalize_flange_run`; registering the MCP server under another `serverName` falls back to the generic tool card.
- **Web only** - the plugin declares `platform: web`.
- **No Chinese README** - this package follows the repository's English-only documentation policy, so the bilingual README pair is absent.

-----

<a id="dev-note"></a>
### Dev Note

<details>
<summary>Working context for maintainers - click to expand</summary>

None.

</details>

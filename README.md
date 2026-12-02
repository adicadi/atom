# Atom

Atom (`atom`) is an open-source, plugin-based agent harness adapted from [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness).

It is built on an **everything-is-a-plugin** architecture and powered by [Cordis](https://github.com/cordiverse/cordis), whose design is described in [_A Programming Paradigm for Spatiotemporal Composability_](https://arxiv.org/abs/2608.25512).

## Status

Atom is under active development and iterating rapidly. **Breaking changes may occur between versions.**

Review the [safety notice](SAFETY.md) before running the project.

## Run from source

Clone the repository and build locally (requires Node.js `^24.22.3 || >=26.13.1` and `pnpm`):

```sh
git clone https://github.com/adicadi/atom.git
cd atom
pnpm install
pnpm run build
pnpm atom web
```

`pnpm run build` prepares the repository artifacts. `pnpm atom web` starts the Web UI at `http://127.0.0.1:3080` using those built artifacts without rebuilding and opens it in your default browser for a local launch. Pass `--no-open` to run the server without opening a browser. See the [Web UI guide](docs/user/guide/index.md).

You can also run one-off headless tasks from source (requires `DEEPSEEK_API_KEY` or a configured model provider):

```sh
pnpm atom --profile headless "your task"
```

## Branding and package naming

- **User-facing product & CLI:** Branded as **Atom** with the `atom` CLI command (`pnpm atom …` / `atom …`). The `dsh` command remains available as a compatibility alias.
- **Internal packages:** Workspace packages currently keep their internal `@deepseek-ai/dsh-*` scopes and the DeepSeek LLM API provider intact to preserve monorepo, native addon, and build stability.

## Development

Start with the [development guide](docs/development.md) and [architecture documentation](docs/architecture.md).

`pnpm run dev:web` builds, serves, and rebuilds client bundles on source edits in one terminal, and `make help` lists the matching Make targets for Web and Desktop.

## AI agent policy

This repository is maintained in **English only** for AI agents and documentation workflows. Any agent or AI tool working in this codebase must follow [AGENTS.md](AGENTS.md):

- Do not read Chinese files or Chinese documentation (`README.zh.md`, `*.zh.md`).
- Do not create, edit, or maintain Chinese READMEs or Chinese documentation.

## License and attribution

[MIT](LICENSE) — based on [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) by DeepSeek AI.

Third-party dependencies and their licenses are disclosed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

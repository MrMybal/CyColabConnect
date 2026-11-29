# Documentation toolchain

Authoring sources for the CyColabConnect manual. The public entry is
[`../Documentation/Documentation.html`](../Documentation/Documentation.html).
This file is a maintainer guide and is not included in the human reader.

Use Node.js 22+ (the application frontend requires 22.12+ on the Node 22 line):

```sh
cd .CyDocBuild
npm ci
npm run build
npm run check
npm run verify
npm run verify:help
```

`build` and `check` both write the export. They also generate the compatibility
Markdown guides under `docs/`, the separate DocAI sidecar and license notices.
The package script runs the documentation check before copying the full export.
No server, Studio, account or GitHub Actions is required to read the output.

CyDoc is consumed as `vendor/cydoc-0.2.0.tgz`, built with `npm ci`, `npm run build`
and `npm pack` from the official main commit
`9837f815cdaa67e3206f68e15d04f4700f040dbf`. The archive SHA-256 is
`51ed2a5df1290a50ac8ec21db454637ebdea8c2225cb90376d19431580431628`.
It is also verified by `export.mjs`; the npm lockfile pins its integrity.
The archive includes the upstream license and `ai/` guides.

Only `graph` is enabled. Flow diagrams compile to SVG without a media engine.
No mesh/Three.js runtime is distributed. Source assets stay in `assets/` and
compiled assets in `Documentation/DocData/`.

`verify` opens the real export through `file://` in headless Chromium using an
installed Edge/Chrome or Playwright Chromium. To install a separate test browser,
run `npx playwright install chromium`. It never controls the user's desktop.
Verification artifacts belong under ignored `artifacts/`.

`verify:help` checks the built application's Help links and F1 with isolated
account/runtime fixtures. Run `npm run build` in `frontend/` first. Its temporary
local HTTP fixture serves the web application; the separate offline-reader
checks always use `file://` with network access disabled.

Read [DocAI.md](DocAI.md) for authoring contracts. Keep unrelated application
changes intact. The original Markdown guides and README anchors are public links.

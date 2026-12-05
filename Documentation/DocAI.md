# Documentation integration notes for coding assistants

This file is for assistants working on the application's documentation. The human manual opens through Documentation.html. Do not import this file into its content, navigation or search index.

```json
{
  "application": "CyColabConnect",
  "version": "0.4.1",
  "entry": "Documentation.html",
  "manifest": "DocData/manifest.json",
  "defaultLocale": "en",
  "publishedLocales": [
    "en",
    "fr"
  ],
  "modules": [
    "graph"
  ]
}
```

## Human reader first

Write the manual for people using the application: clear tasks, useful examples, readable media captions and accessible controls. Preserve the application's own terminology and logo. Show complete labels in tooltips when space requires truncation.

Keep documentation build instructions, AI instructions, migration inventories, audit results and verification history outside the human manual. Store assistant guidance in this DocAI.md sidecar, and keep private working records in the source repository. Mark existing internal Markdown with audience: internal or audience: ai to exclude it from an export.

## Languages

English is the source/default language; a complete French translation is mandatory. Keep the same page IDs and explicit anchors across translations. Translate prose, titles, descriptions, captions, annotations and media explanations; code and API identifiers retain their proper spelling. Do not copy original-language prose into another locale, use placeholders, or declare a partially translated manual complete.

The build fails before publishing when English or French has missing/empty pages or explicitly outdated sourceRevision values. Additional incomplete locales are withheld. This structural check cannot judge translation quality: read the translations before publishing. Do not restore a mixed-language fallback banner or expose incomplete languages in the selector.

## Files and integration

Ship Documentation.html, this DocAI.md, and the complete DocData directory together. The HTML is the reader itself; all runtime scripts, media, styles, notices, manifests and optional version exports are inside DocData. Open the HTML through file:// with no web server, runtime CDN or remote font.

Source Markdown, asset inputs, tooling and the build configuration belong in App/.CyDocBuild/. The CLI looks for .CyDocBuild/cydoc.config.json by default; its output is the sibling App/Documentation/. Edit those inputs and rebuild. Do not edit generated data.js or manifest.json by hand. Authored media and logos use logical assets/ paths; do not prepend DocData in the source content. Custom readers use context.assetUrl for display and retain logical paths for binary providers and annotation identities.

Review documentation against the application's current UI, behavior and public APIs, then correct obsolete descriptions. Organize topics and subpages as a tree. Public function APIs, signatures, includes, imports and modules may be documented; never publish raw source listings or implementation bodies. apiIndex creates API-only references; the legacy sourceIndex option does not restore source browsing. Keep source trees outside the manual's assets.

Select only useful optional modules. A gallery also needs each item's reader; only mesh requires Three.js. Keep image enlargement inside the documentation window and preserve keyboard, touch and Escape controls.

Use Documentation.html#/LOCALE/PAGE/ANCHOR for contextual help, with correctly encoded stable IDs. Preserve existing deep links or add validated aliases. Legacy index.html files may remain solely as compatibility redirects. Test the exported manual and the application's help entry on the target platform; report only checks actually performed.

## CyColabConnect-specific guidance

The host is CyColabConnect 0.4.1, not CyDoc 0.2.0. Read the application README
and current source before changing claims. The application license is
GPL-3.0-or-later; retain the separate CyDoc MIT notice.

In a source checkout, documentation inputs live in `.CyDocBuild/manual/en` and
`.CyDocBuild/manual/fr`. Build with Node.js 22+:

```sh
cd .CyDocBuild
npm ci
npm run build
npm run check
npm run verify
npm run verify:help
```

The locally built CyDoc archive is pinned to main commit
`9837f815cdaa67e3206f68e15d04f4700f040dbf`. Read the bundled `node_modules/cydoc/ai/`
guides: README.md, UPDATE.md, INTEGRATION.md, AUTHORING.md and API.md.
Do not substitute an npm registry package. Only the graph media module is enabled.

Keep the IDs in `cydoc.config.json`, page frontmatter, explicit headings and
graph nodes/ports stable. Both languages share IDs, anchors, parent relationships
and reading paths. Increment English `revision` and synchronize French
`sourceRevision` when meanings change. Keep every page translated.

`docs/CYEIP.{en,fr}.md` and `docs/CYINSTALLER.{en,fr}.md` are compatibility
exports generated from these authored pages. Edit the source and regenerate.
Retain their historical paths and French heading anchors. README.md also keeps
the former French anchors when its visible headings are English.

The web application serves the complete reader on its existing local server at
`/Documentation/Documentation.html`. Vite proxies `/Documentation` during
development. Help and F1 use encoded fragment routes, including before Google
sign-in. The same exported files open independently through `file://` without
launching ColabConnect. Native/file integrations must use `Path.as_uri()` or the
platform equivalent to encode the absolute path before adding a CyDoc route.

The local packaging script builds and copies the entire Documentation directory
alongside the executable; `.CyDocBuild` must not enter the payload. No desktop
takeover or GitHub Actions is needed. This guidance does not authorize publishing.

Inspect `backend/src/colabconnect/mcp_server.py` for live MCP schemas and
`integrations/cyeip/ColabConnect.h` for public C++ contracts. Document usage and
examples, not full implementation listings. Keep verification reports outside
the human manual and search index.

Release packaging uses the explicit GitHub verification policy in
`.cyinstaller/cyinstaller.json` and the hash-pinned engine in `engine-lock.json`.
Do not pass a publisher signing key. Native Debian E2E tests use
`scripts/verify_debian.py --https-fixture /path/to/CyInstaller/tests/e2e_linux/github_fixture.py`
with the official CyInstaller HTTPS test fixture. That test re-executes in private
mount/network namespaces; its temporary TLS certificate is test transport data,
never a publisher signing key or a release asset. Keep all test data and reports
under ignored `build/` directories or the operating system's temporary test
directory. It must not change the host trust store,
network configuration, publisher APT sources, or an existing installation.

The optional CyMCPSDK integration is in `integrations/cymcp` and
`backend/src/colabconnect/mcp_gateway.py`. Read its README for build/runtime
options. Keep the SDK and QuickJS commits pinned, native callbacks in process,
schemas validated in both gateways, session-owned resource handles and
cooperative cancellation. The documentation index is metadata only; register
the two trusted application resources explicitly and load bodies on first read.
Keep CyInsight sessions application-owned and trace labels static.

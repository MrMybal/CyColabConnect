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
